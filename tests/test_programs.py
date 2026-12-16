"""The two programs start and stop in an orderly way (docs/02_architecture.md, AD-7; section 7)."""
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def a_free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


def started(module, *given, stdin=subprocess.PIPE):
    return subprocess.Popen([sys.executable, "-m", module, *given], cwd=ROOT, stdin=stdin, stderr=subprocess.PIPE, text=True,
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


def test_both_start_together_and_stop_together():
    port = a_free_port()
    nm = started("nm.start", "--stop-when-input-closes", "--port", str(port))
    assert answers(port)
    _, said = nm.communicate(timeout=30)  # closes its input, which asks it to stop
    assert nm.returncode == 0 and gone(port)
    assert "worker: stopped" in said and "worker: ended" in said and "web server: ended" in said
    assert "FAILED" not in said


def test_when_the_one_that_started_them_is_killed_neither_stays_behind():
    port = a_free_port()
    nm = started("nm.start", "--port", str(port))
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
def test_each_stops_in_order_when_it_is_asked(module):
    port = a_free_port()
    one = started(module, *(["--port", str(port)] if module == "nm.web_server" else []))
    if module == "nm.web_server":
        assert answers(port)
    else:
        assert "started" in one.stderr.readline()
    one.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
    _, said = one.communicate(timeout=20)
    assert one.returncode == 0 and "ended" in said and "FAILED" not in said


def test_a_program_that_cannot_start_says_so():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        one = started("nm.web_server", "--port", str(taken.getsockname()[1]))
        _, said = one.communicate(timeout=20)
    assert one.returncode != 0 and "FAILED unclassified" in said
