"""The website's own copy of NM (tools/website.py)."""
import shutil
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from tests.test_programs import a_free_port, answers, gone
from tools import website


def test_the_website_runs_saved_code_alone_and_changes_version_in_an_orderly_way(tmp_path):
    place, folder, port, stopping = tmp_path / "website", tmp_path / "data", a_free_port(), threading.Event()
    first, data = website.copy(place), ("--data", str(folder))
    assert [one.name for one in (place / first).iterdir()] == ["nm"], "no stand-in, no test, and nothing that is not saved"
    make = "import sys, pathlib; from nm.installation import make_store; make_store(pathlib.Path(sys.argv[1]))"
    subprocess.run([sys.executable, "-c", make, str(folder)], cwd=place / first, check=True, capture_output=True)
    assert website.put(place, data=data) == first
    running = threading.Thread(target=website.run, args=(place, ("--port", str(port), *data), stopping))
    running.start()
    try:
        assert answers(port)
        shutil.copytree(place / first, place / "another")  # the same code under another name stands for a new version
        (place / "now").write_text("another", encoding="ascii")
        until, log = time.monotonic() + 30, place / "website.log"
        while log.read_text("utf-8", "replace").count("web server: started") < 2 and time.monotonic() < until:
            time.sleep(0.2)
        assert answers(port)
    finally:
        stopping.set()
        running.join(30)
    said = log.read_text("utf-8", "replace")
    assert gone(port) and said.count("start: ended") == 2 and "FAILED" not in said
    with sqlite3.connect(folder / "accounts.db") as db:
        db.execute("UPDATE about SET version = version + 1")  # as if this code laid the store out in another way
    db.close()
    (place / "now").write_text("the one that works", encoding="ascii")
    with pytest.raises(subprocess.CalledProcessError):
        website.put(place, data=data)
    assert (place / "now").read_text("ascii") == "the one that works", "what visitors reach is left as it was"


def test_the_website_is_asked_to_stop_when_the_task_that_started_it_ends():
    task, stopping = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE), threading.Event()
    website.stop_when_it_ends(task.pid, stopping)
    assert not stopping.wait(1)
    task.kill()
    task.wait()
    assert stopping.wait(5)
