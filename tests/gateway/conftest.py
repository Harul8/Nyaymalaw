"""A pretend AI provider, on this computer, reached through a real locked connection. It shows a certificate that a pretend authority vouches
for, as a real service does.

Norton opens locked connections even from this computer to itself, and puts its own certificate in the place of the one shown (seen on
16 December 2026). What these tests find must not depend on which antivirus program is here, so each of their connections begins with one
word in the clear, which Norton does not take for a locked connection.
"""
import datetime
import json
import socket
import ssl
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from nm import records
from nm.gateway import Gateway, approved, keys
from nm.gateway.cards import version_fingerprint
from nm.gateway.connection import Service
from nm.gateway.tries import Tries
from nm.installation import make_store
from nm.shared import clock, identifiers

KEY = "sk-a-made-up-key-0123456789"
INSTRUCTIONS = "Answer the advocate."
FIRST_WORD = b"pretend\n"
ADDRESS = "https://nm.example.com"


class Authority:
    """Someone who vouches for services: their certificate, in a file, and one they give out for this computer."""

    def __init__(self, folder, name):
        self.name, self._key = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]), ec.generate_private_key(ec.SECP256R1())
        self._certificate = self._made(self.name, self._key.public_key(), x509.BasicConstraints(ca=True, path_length=None))
        self.der = self._certificate.public_bytes(serialization.Encoding.DER)
        self.list = folder / f"{name.replace('/', '-')}.pem"
        self.list.write_bytes(self._certificate.public_bytes(serialization.Encoding.PEM))
        theirs = ec.generate_private_key(ec.SECP256R1())
        shown = self._made(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]), theirs.public_key(),
                           x509.SubjectAlternativeName([x509.DNSName("localhost")]))
        self.shown = folder / f"{name.replace('/', '-')}-service.pem"
        self.shown.write_bytes(shown.public_bytes(serialization.Encoding.PEM) + theirs.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))

    def _made(self, subject, key, extension):
        now = clock.now()
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(self.name).public_key(key).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=1))
                .add_extension(extension, critical=False).sign(self._key, hashes.SHA256()))


def answered(words="{}", *, asks=(), tokens=(1000, 100), ready=0, **over):
    """What OpenAI answers, in its own form."""
    output = [{"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "bG9ja2Vk"}]
    output += [{"type": "function_call", "call_id": call, "name": tool, "arguments": given, "status": "completed"} for call, tool, given in asks]
    output += [] if asks else [{"type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": words}]}]
    return 200, {"x-request-id": "req_abc123"}, {
        "status": "completed", "model": "gpt-6-luna", "output": output, "usage": {
            "input_tokens": tokens[0], "input_tokens_details": {"cached_tokens": ready, "cache_write_tokens": 0}, "output_tokens": tokens[1]}} | over


class Provider:
    """It gives its answers in turn: each a status, headers and a body; or None, to hang up without an answer."""

    def __init__(self, shown):
        self.answers, self.asked, self.headers = [], [], []
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                provider.asked.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
                provider.headers.append(dict(self.headers))
                answer = provider.answers.pop(0)
                if answer is None:
                    self.close_connection = True
                    return
                status, headers, body = answer
                body = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                for name, value in (headers | {"Content-Length": str(len(body))}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        class Server(ThreadingHTTPServer):
            def get_request(self):
                line, whose = self.socket.accept()
                assert line.recv(len(FIRST_WORD)) == FIRST_WORD
                return locked.wrap_socket(line, server_side=True, do_handshake_on_connect=False), whose

            def handle_error(self, *_):
                pass  # whoever asked did not accept the certificate, and went away

        locked = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        locked.load_cert_chain(shown)
        self._server = Server(("127.0.0.1", 0), Handler)
        self.at = Service("localhost", self._server.server_address[1])
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def sent(self, number=-1):
        return json.loads(self.asked[number][1])

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture(scope="session")
def authorities(tmp_path_factory):
    folder = tmp_path_factory.mktemp("authorities")
    return {name: Authority(folder, name) for name in ("public", "Norton Web/Mail Shield Root", "somebody else")}


def _begun_with_a_word(connect, there, *given, **named):
    # "localhost" is first tried as ::1, where nothing listens, and Windows takes two seconds to say so.
    line = connect(("127.0.0.1", there[1]), *given, **named)
    line.sendall(FIRST_WORD)
    return line


class Outside:
    """NM's data folder, its gateway, and the pretend provider. The waits between tries are counted and not waited."""

    def __init__(self, folder, authorities, monkeypatch, pg_stores):
        make_store(folder)
        self.database = pg_stores.new("records", None)
        monkeypatch.setattr(records, "_book", records.Book("worker", self.database, folder / "records-emergency-worker.jsonl"))
        keys.keep(folder, "openai", KEY)
        self.folder, self.authorities, self.waited, self._providers = folder, authorities, [], []
        self.version = version_fingerprint(job="lead", model="luna", effort="medium", instructions=INSTRUCTIONS)
        monkeypatch.setitem(approved.APPROVED, self.version, "approved for a test")
        monkeypatch.setattr(socket, "create_connection", partial(_begun_with_a_word, socket.create_connection))
        self.shows("public")

    def shows(self, authority):
        """From now on the provider shows a certificate that this authority vouches for. NM's public list holds only the one called public."""
        self.provider = Provider(self.authorities[authority].shown)
        self._providers.append(self.provider)
        self.gateway = Gateway(self.folder, openai_at=self.provider.at, public_list=str(self.authorities["public"].list),
                               tries=partial(Tries, sleep=self.waited.append), address=ADDRESS, google_at=self.provider.at)

    def call(self, *answers, **over):
        self.provider.answers += answers
        turn = over.pop("turn", identifiers.new("turn"))
        return self.gateway.call_model(**{
            "version": self.version, "job": "lead", "model": "luna", "effort": "medium", "instructions": INSTRUCTIONS,
            "material": ["The advocate [M1]:\nthe violet heron clause", "Today is Monday."], "turn": turn, "step": f"{turn}/lead/1",
            "account": identifiers.new("user"), "matter": identifiers.new("matter")} | over)

    def rows(self, asked):
        with self.database.reading() as db:
            return [dict(row) for row in db.execute(asked)]

    def close(self):
        records.close()
        for one in self._providers:
            one.close()


@pytest.fixture
def outside(tmp_path, authorities, monkeypatch, pg_stores):
    one = Outside(tmp_path / "data", authorities, monkeypatch, pg_stores)
    yield one
    one.close()
