"""NM on its public address, until it is installed as S17 of docs/04_build_plan.md says (DR-028).

    python tools/website.py put      puts the code of the last commit on the website
    python tools/website.py run      runs what was put there, and goes on doing so; Windows starts this at sign-in (operations/pilot.ps1)
    python tools/website.py run --as-long-as NUMBER      the same, and stops in an orderly way when the program with that number ends

What visitors reach runs from a copy of its own, so that work in this folder never changes what they are shown. Only `nm/` is copied: the
stand-ins, with their pretend sign-in, are never on the website. A version that cannot open the website's store is not put there. When another version is put there, the one that runs stops in an orderly way
and the new one starts; a turn that was under way goes on from its last save.
"""
from __future__ import annotations

import ctypes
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
#: Windows' own numbers, for OpenProcess and WaitForSingleObject.
MAY_WAIT_FOR_IT, FOREVER = 0x00100000, 0xFFFFFFFF


def put(place: Path = PLACE, commit: str = "HEAD", data: tuple[str, ...] = ()) -> str:
    """Sees that the commit's code can open the store, and only then names it as the one to run."""
    version = copy(place, commit)
    subprocess.run([sys.executable, "-m", "nm.installation", "--fits", *data], cwd=place / version, check=True)
    beside = place / "now.new"
    beside.write_text(version, encoding="ascii")
    beside.replace(place / "now")
    return version


def copy(place: Path, commit: str = "HEAD") -> str:
    """The commit's code, in a folder of its own."""
    place.mkdir(exist_ok=True)
    version = _git("rev-parse", "--short=12", commit).decode().strip()
    if not (place / version).exists():
        half = place / f"{version}.half"
        with tarfile.open(fileobj=io.BytesIO(_git("archive", commit, "nm"))) as packed:
            packed.extractall(half, filter="data")
        half.rename(place / version)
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


def stop_when_it_ends(number: int, stopping: threading.Event) -> None:
    """Windows ends only the program that its task started, and leaves running whatever that one started. So this one watches for it."""
    windows = ctypes.WinDLL("kernel32", use_last_error=True)
    windows.OpenProcess.restype = ctypes.c_void_p
    other = windows.OpenProcess(MAY_WAIT_FOR_IT, False, number)
    if not other:
        raise ctypes.WinError(ctypes.get_last_error())
    threading.Thread(target=lambda: (windows.WaitForSingleObject(ctypes.c_void_p(other), FOREVER), stopping.set()), daemon=True).start()


def _now(place: Path) -> str:
    return (place / "now").read_text(encoding="ascii")


def _git(*asked: str) -> bytes:
    return subprocess.run(["git", "-C", str(HERE), *asked], capture_output=True, check=True).stdout


if __name__ == "__main__":
    if sys.argv[1:] == ["put"]:
        print(f"On the website now: {put()}")
    elif sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:3] == ["run", "--as-long-as"] and len(sys.argv) == 4:
        asked_to_stop = threading.Event()
        stop_when_it_ends(int(sys.argv[3]), asked_to_stop)
        run(stopping=asked_to_stop)
    else:
        raise SystemExit(__doc__)
