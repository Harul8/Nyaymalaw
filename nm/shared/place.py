"""Where NM keeps its data on the computer (docs/03_design/data.md, section 2)."""
from __future__ import annotations

import os
from pathlib import Path

USUAL = Path.home() / "NM-data"


class WrongPlace(Exception):
    """The store cannot be kept there, or there is one already."""


def folder_given(words: list[str]) -> Path:
    """The data folder a program was given with `--data`, or the usual one."""
    return Path(words[words.index("--data") + 1]) if "--data" in words else USUAL


def check_place(folder: Path) -> None:
    """OneDrive and the like copy files while they are being written. What is put in AppData was once seen only by one program, and the
    pilot went down."""
    place = folder.resolve()
    if any(part.lower().startswith("onedrive") for part in place.parts):
        raise WrongPlace("the data folder must be outside OneDrive")
    for name in ("APPDATA", "LOCALAPPDATA"):
        if os.environ.get(name) and place.is_relative_to(Path(os.environ[name]).resolve()):
            raise WrongPlace("the data folder must be outside AppData")
