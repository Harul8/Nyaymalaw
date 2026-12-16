"""NM on its public address, until it is installed as S17 of docs/04_build_plan.md says (DR-028).

    python tools/website.py put      puts the code of the last commit on the website
    python tools/website.py run      runs what was put there, and goes on doing so; Windows starts this at sign-in (operations/pilot.ps1)

What visitors reach runs from a copy of its own, so that work in this folder never changes what they are shown. Only `nm/` is copied: the
stand-ins, with their pretend sign-in, are never on the website. When another version is put there, the one that runs stops in an orderly way
and the new one starts; a turn that was under way goes on from its last save.
"""
from __future__ import annotations

import io
import subprocess
import sys
import tarfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PLACE = Path.home() / "NM-website"
#: The port the tunnel brings visitors to, and the address they come by.
GIVEN = ("--port", "8000", "--address", "https://nyaymalaw.in", "--library", str(HERE))
LOOK_AGAIN_SECONDS, AFTER_A_FALL_SECONDS = 2, 10


def put(place: Path = PLACE, commit: str = "HEAD") -> str:
    """Copies the commit's code to a folder of its own, and only then names it as the one to run."""
    place.mkdir(exist_ok=True)
    version = _git("rev-parse", "--short=12", commit).decode().strip()
    if not (place / version).exists():
        half = place / f"{version}.half"
        with tarfile.open(fileobj=io.BytesIO(_git("archive", commit, "nm"))) as packed:
            packed.extractall(half, filter="data")
        half.rename(place / version)
    beside = place / "now.new"
    beside.write_text(version, encoding="ascii")
    beside.replace(place / "now")
    return version


def run(place: Path = PLACE, given: tuple[str, ...] = GIVEN, stopping: threading.Event | None = None) -> None:
    stopping = stopping or threading.Event()
    while not stopping.is_set():
        version = _now(place)
        with (place / "website.log").open("ab") as log:
            nm = subprocess.Popen([sys.executable, "-m", "nm.start", "--stop-when-input-closes", *given], cwd=place / version, stdin=subprocess.PIPE,
                                  stdout=log, stderr=log)
            while nm.poll() is None and _now(place) == version and not stopping.wait(LOOK_AGAIN_SECONDS):
                pass
            fell = nm.poll() is not None
            nm.stdin.close()  # asks it to stop; so does anything that ends this program
            nm.wait()
        if fell:
            stopping.wait(AFTER_A_FALL_SECONDS)


def _now(place: Path) -> str:
    return (place / "now").read_text(encoding="ascii")


def _git(*asked: str) -> bytes:
    return subprocess.run(["git", "-C", str(HERE), *asked], capture_output=True, check=True).stdout


if __name__ == "__main__":
    if sys.argv[1:] == ["put"]:
        print(f"On the website now: {put()}")
    elif sys.argv[1:] == ["run"]:
        run()
    else:
        raise SystemExit(__doc__)
