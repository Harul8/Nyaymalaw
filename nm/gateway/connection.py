"""The connection to a service outside NM (docs/03_design/part-11-gateway.md, section 4).

A service is sent something only if the certificate it shows is vouched for by the public list that NM carries with its own code. The
computer's own list is not used, because any program installed here can add itself to it.

There is one exception, and it is the owner's (DR-026): the certificate that Norton made for itself on this computer, kept in a file in NM's
data folder. Without that file there is no exception.
"""
from __future__ import annotations

import http.client
import socket
import ssl
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from pathlib import Path

import certifi

from nm.gateway.tries import Passing
from nm.shared.failures import Failure

ALLOWED = "norton-allowed-until-launch.pem"
NORTON = "Norton Web/Mail Shield Root"
CONNECT_SECONDS = 10.0
FIRST_WRITE_SECONDS = 1.0
#: After 30 seconds of silence the other end is asked every 10 whether it is still there, and after 3 asks with no answer the connection has
#: failed. One whose answer is still being worked on answers the asks. The numbers are the earlier engine's (reuse.md, section 5).
_STILL_THERE = ((socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1), (socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 30),
                (socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10), (socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3))


@dataclass(frozen=True)
class Service:
    host: str
    port: int = 443


@dataclass(frozen=True)
class Answer:
    status: int
    headers: Mapping[str, str]
    body: bytes


class Connection:
    def __init__(self, folder: Path, public_list: str | None = None):
        # Made bare, and not as Python's usual one, which takes in the computer's list, and writes down each connection's keys for any
        # program that has set SSLKEYLOGFILE. Norton has set it on this computer (seen on 16 December 2026).
        self._who_vouches = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self._who_vouches.minimum_version = ssl.TLSVersion.TLSv1_2
        self._who_vouches.load_verify_locations(public_list or certifi.where())
        allowed = folder / ALLOWED
        self.exception = allowed.exists()
        if self.exception:
            self._who_vouches.load_verify_locations(allowed)

    def ask(self, service: Service, path: str, body: bytes, headers: Mapping[str, str], *, seconds: float,
            request_right: Callable[[], AbstractContextManager] | None = None) -> Answer:
        """Sends one request, and waits for its whole answer. It follows no redirection, and uses no go-between."""
        line = http.client.HTTPSConnection(service.host, service.port, timeout=min(CONNECT_SECONDS, seconds), context=self._who_vouches)
        sent = False
        try:
            line.connect()
            for option in _STILL_THERE:
                line.sock.setsockopt(*option)
            line.sock.settimeout(min(seconds, FIRST_WRITE_SECONDS) if request_right else seconds)
            with request_right() if request_right else nullcontext():
                sent = True
                line.request("POST", path, body, dict(headers))
            if request_right:
                line.sock.settimeout(seconds)
            answer = line.getresponse()
            return Answer(answer.status, {name.lower(): value for name, value in answer.getheaders()}, answer.read())
        except ssl.SSLCertVerificationError as error:
            raise Failure("gateway.connection_opened") from error
        except (OSError, http.client.HTTPException) as error:
            # If the request had gone, the service may have done the work and charged for it, and NM cannot know.
            raise Passing("CostNotKnown" if sent else "NotReached") from error
        finally:
            line.close()

    @property
    def tls(self) -> ssl.SSLContext:
        """The same certificate policy for the gateway's mail connection."""
        return self._who_vouches


def allow_norton(folder: Path) -> None:
    """Puts Norton's own certificate, as this computer holds it, in the file that makes the exception (DR-026)."""
    for certificate, form, _ in ssl.enum_certificates("ROOT"):
        if form == "x509_asn" and NORTON in _names(certificate):
            (folder / ALLOWED).write_text(ssl.DER_cert_to_PEM_cert(certificate), encoding="ascii")
            return
    raise LookupError("this computer holds no certificate of Norton's")


def _names(certificate: bytes) -> set[str]:
    """The name of the certificate, beside those of any that this computer's Python puts in by itself."""
    one = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    one.load_verify_locations(cadata=certificate)
    return {value for held in one.get_ca_certs() for part in held["subject"] for name, value in part if name == "commonName"}
