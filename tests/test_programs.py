"""The two programs start and stop in an orderly way (docs/02_architecture.md, AD-7; section 7)."""
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

import pytest

from nm import installation
from nm.gateway import keys

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def folder(tmp_path):
    installation.make_store(tmp_path / "data")
    return tmp_path / "data"


def runs(folder):
    """What each program recorded of its own run: whether it has an end."""
    with closing(sqlite3.connect(folder / "records.db")) as db:
        return {part: [edge for edge, in db.execute("SELECT edge FROM event WHERE part = ? AND step = 'run' ORDER BY rowid", (part,))]
                for part in ("start", "worker", "web server")}


def a_free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


def started(module, folder, *given):
    return subprocess.Popen([sys.executable, "-m", module, "--data", str(folder), *given], cwd=ROOT, stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def answers(port, within=20.0) -> bool:
    until = time.monotonic() + within
    while time.monotonic() < until:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/are-you-there", timeout=2) as answer:
                return answer.read() == b'{"working":true}'
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            time.sleep(0.05)
    return False


def gone(port) -> bool:
    with socket.socket() as one:
        one.settimeout(1)
        return one.connect_ex(("127.0.0.1", port)) != 0


def test_both_start_together_and_stop_together(folder):
    port = a_free_port()
    nm = started("nm.start", folder, "--stop-when-input-closes", "--port", str(port))
    assert answers(port)
    _, said = nm.communicate(timeout=30)  # closes its input, which asks it to stop
    assert nm.returncode == 0 and gone(port)
    assert "worker: stopped" in said and "worker: ended" in said and "web server: ended" in said
    assert "FAILED" not in said
    assert runs(folder) == {"start": ["start", "end"], "worker": ["start", "end"], "web server": ["start", "end"]}


WATCHED = """
import sys, threading, time
from nm.shared.input_watch import watch_input
stopped = threading.Event()
threading.Thread(target=watch_input, args=(stopped.set,), daemon=True).start()
time.sleep(1)
loading = threading.Thread(target=lambda: __import__("numpy"), daemon=True)
loading.start()
loading.join(60)
print("loaded" if not loading.is_alive() else "held", flush=True)
print("stopped" if stopped.wait(30) else "running", flush=True)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="a read left waiting on a pipe holds up its other uses only on Windows")
def test_a_program_watching_its_input_pipe_can_load_a_library_with_its_own_runtime_and_still_stops_when_the_pipe_closes():
    """The live site, 21 December 2026: the worker's first library search loaded numpy and waited for ever, as a read was left waiting
    on its input pipe. Its input is now looked at, not left waiting; it stops as soon as the pipe closes. The child loads nothing of
    NM's but the watcher: NM's other modules, loaded first, change the conditions and can hide the hold."""
    child = subprocess.Popen([sys.executable, "-c", WATCHED], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                             cwd=Path(__file__).parents[1])
    assert child.stdout.readline().strip() == "loaded"
    child.stdin.write("anything written is read and passed over\n")
    child.stdin.flush()
    time.sleep(1.5)
    child.stdin.close()
    assert child.stdout.readline().strip() == "stopped"
    assert child.wait(30) == 0


def test_when_the_one_that_started_them_is_killed_neither_stays_behind(folder):
    port = a_free_port()
    nm = started("nm.start", folder, "--port", str(port))
    assert answers(port)
    nm.kill()
    nm.wait(10)
    until = time.monotonic() + 15
    while not gone(port) and time.monotonic() < until:
        time.sleep(0.1)
    assert gone(port)
    nm.stdin.close()
    nm.stderr.close()


@pytest.mark.parametrize("module", ["nm.worker", "nm.web_server"])
def test_each_stops_in_order_when_it_is_asked(module, folder):
    port = a_free_port()
    one = started(module, folder, *(["--port", str(port)] if module == "nm.web_server" else []))
    if module == "nm.web_server":
        assert answers(port)
    else:
        assert "started" in one.stderr.readline()
    one.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
    _, said = one.communicate(timeout=20)
    assert one.returncode == 0 and "ended" in said and "FAILED" not in said


def test_a_program_that_cannot_start_says_so(folder):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        one = started("nm.web_server", folder, "--port", str(taken.getsockname()[1]))
        _, said = one.communicate(timeout=20)
    assert one.returncode != 0 and "FAILED unclassified" in said


def test_with_no_store_nothing_is_made_and_the_worker_says_why(tmp_path):
    one = started("nm.worker", tmp_path / "nothing")
    _, said = one.communicate(timeout=20)
    assert one.returncode == 1 and "FAILED store.file_missing" in said and "nm.installation" in said
    assert not (tmp_path / "nothing").exists()


@pytest.mark.parametrize("lost", ["the whole folder", "matters.db", "accounts.db", "records.db", "store.key"])
def test_with_part_of_its_store_lost_the_web_server_says_that_nm_is_unavailable(lost, folder):
    if lost == "the whole folder":
        folder = folder.parent / "nothing"
    else:
        (folder / lost).unlink()
    port = a_free_port()
    one = started("nm.web_server", folder, "--stop-when-input-closes", "--port", str(port))
    until = time.monotonic() + 20
    while gone(port) and time.monotonic() < until:
        time.sleep(0.05)
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5)
    assert caught.value.code == 503 and b"NM is unavailable" in caught.value.read()
    _, said = one.communicate(timeout=20)
    assert one.returncode == 0 and "FAILED store." in said
    assert not (folder / lost).exists(), "nothing is made in its place"


def test_at_its_public_address_a_change_comes_only_from_there_and_the_browser_is_told_to_stay_on_https(folder):
    port = a_free_port()
    one = started("nm.web_server", folder, "--port", str(port), "--address", "https://nm.example.com", "--stop-when-input-closes")
    assert answers(port)
    # As the tunnel brings it: the browser came by HTTPS, and the last step is inside this computer.
    asked = urllib.request.Request(f"http://127.0.0.1:{port}/api/me", headers={"Host": "nm.example.com", "X-Forwarded-Proto": "https"})
    with urllib.request.urlopen(asked, timeout=5) as answer:
        assert answer.headers["strict-transport-security"]
        state = json.loads(answer.read())
        assert state["signed_in"] is False and state["ways_in"] == [] and state["email_sign_in"]
        assert not state["joining_open"] and not state["email_codes"]
    keys.keep(folder, "google", '{"client": "1234.apps.example.com", "secret": "made-up-secret"}')
    with urllib.request.urlopen(asked, timeout=5) as answer:
        state = json.loads(answer.read())
        assert state["signed_in"] is False and state["ways_in"] == ["google"] and state["email_sign_in"]
        assert not state["joining_open"] and not state["email_codes"]
    one.communicate(timeout=20)
    wrong = started("nm.web_server", folder, "--port", str(port), "--address", "nm.example.com/page")
    _, said = wrong.communicate(timeout=20)
    assert wrong.returncode == 1 and "FAILED" in said
