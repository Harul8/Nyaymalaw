"""Render the current checked projection, then ask the independent checks part to inspect actual bytes."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import stat
import shutil
import time
import subprocess
import threading
from pathlib import Path

from nm.checks import H76_FOLDER, RenditionCheck
from nm.export.word import word_bytes
from nm.matter_store.cards import H44, H47
from nm.shared.cards import Card, Task, either, fingerprint, identifier, label, one_of, optional, required, words
from nm.shared.failures import Failure
from nm.shared import identifiers

H9 = Card("H9", "Render a checked file", "export", "front door",
          "Render locally against the exact currently permitted work and declaration.",
          {"render": Task("Inspect and seal the exact rendition, without granting a delivery.",
            {"account": required(identifier("user"), "recipient"),
             "matter": required(identifier("matter"), "owned matter"),
             "entry": required(either(label("M"),identifier("turn")), "saved work"),
             "format": required(one_of("word", "pdf"), "requested format"),
             "caution": required(words(), "effective disclosure or explicit absence")},
            {"rendition": required(identifier("file"), "sealed record"),
             "projection": required(fingerprint(), "exact originating work"),
             "digest": required(fingerprint(), "file byte digest"),
             "data": required(words(), "actual file bytes in base64"),
             "format": required(one_of("word","pdf"), "file format"),
             "omission_notice": optional(words(), "private incomplete draft notice beside the file")})},
          failures=("export.failed","export.pdf_failed","handover.refused","access.not_yours","store.busy","store.write_failed"),
          side_effects="A private inspected rendition only", bound=60)

_CONVERSION = threading.Lock()
_LIMIT = 8 * 1024 * 1024


def _remove_workspace(folder, root):
    if folder.parent != root or not folder.name.startswith("nm-r-") or folder.is_symlink() or folder.is_junction():
        raise Failure("export.pdf_failed", kind="TemporaryFiles")
    removal = Path("\\\\?\\" + str(folder)) if os.name == "nt" else folder
    def readonly_file(function, name, error):
        path = Path(name)
        if (not isinstance(error, PermissionError) or function != os.unlink
                or not path.is_relative_to(removal) or path.is_symlink() or path.is_junction()
                or not path.is_file() or path.stat().st_mode & stat.S_IWRITE):
            raise error
        # The local converter may leave its own read-only lock file.
        path.chmod(path.stat().st_mode | stat.S_IWRITE)
        function(name)
    # soffice.com's child may close its profile a little later on Windows.
    # Do not retry conversion or remove another process's directory.
    for attempt in range(20):
        if not folder.exists():
            return
        try:
            if not (folder / "profile/.lock").exists():
                shutil.rmtree(removal, onexc=readonly_file)
                return
        except OSError:
            if attempt == 19:
                raise Failure("export.pdf_failed", kind="TemporaryFiles") from None
        time.sleep(0.2)
    raise Failure("export.pdf_failed", kind="TemporaryFiles")


def local_pdf(data, converter, temporary_root=None):
    if not converter or not temporary_root:
        raise Failure("export.pdf_failed")
    converter = Path(converter)
    root = Path(temporary_root)
    if not converter.is_absolute() or not converter.is_file() or converter.name.lower() != "soffice.com":
        raise Failure("export.pdf_failed")
    if not root.is_absolute() or not root.is_dir() or root.is_symlink() or root.is_junction():
        raise Failure("export.pdf_failed")
    root = root.resolve(strict=True)
    if not _CONVERSION.acquire(timeout=5):
        raise Failure("export.pdf_failed")
    folder = None
    try:
        candidate = root / ("nm-r-" + identifiers.new("file").removeprefix("file-"))
        candidate.mkdir(exist_ok=False)
        folder = candidate.resolve(strict=True)
        profile = "-env:UserInstallation=" + (folder / "profile").as_uri()
        flags = dict(cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        version = subprocess.run([str(converter),profile,"--version"],timeout=10,**flags)
        if version.returncode or not version.stdout.startswith(b"LibreOffice 26.8.3.1"):
            raise Failure("export.pdf_failed")
        word = folder / "work.docx"
        word.write_bytes(data)
        deadline = time.monotonic() + 60
        completed = subprocess.run([str(converter),profile,"--headless","--nologo","--nodefault","--nofirststartwizard",
                                    "--norestore","--convert-to","pdf","--outdir",str(folder),str(word)],
                                   timeout=60,**flags)
        result = folder / "work.pdf"
        if completed.returncode != 0:
            raise Failure("export.pdf_failed")
        # On Windows the console launcher can finish while its own profile
        # process still closes output. Wait only its original bounded window.
        while (folder / "profile/.lock").exists() and time.monotonic() < deadline:
            time.sleep(0.2)
        if (folder / "profile/.lock").exists() or not result.is_file() or result.stat().st_size > _LIMIT:
            raise Failure("export.pdf_failed")
        return result.read_bytes()
    except (OSError, subprocess.TimeoutExpired):
        raise Failure("export.pdf_failed") from None
    finally:
        try:
            if folder is not None:
                _remove_workspace(folder, root)
        finally:
            _CONVERSION.release()


class Export:
    def __init__(self, store, *, converter=None, temporary_root=None):
        self.source = H44.uses("export_source", store.export_source)
        self.seal = H47.uses("seal", store.seal_rendition)
        self.inspect = H76_FOLDER.uses("inspect_rendition", RenditionCheck().inspect_rendition)
        self.converter = converter
        self.temporary_root = temporary_root
        self.render = H9.provides("render", self._render)

    def _render(self, *, account, matter, entry, format, caution):
        source = self.source(account=account,matter=matter,entry=entry)
        text, styles = source["text"], source.get("styles",[])
        protection = json.dumps(source["protection"],sort_keys=True,ensure_ascii=False,separators=(",",":")) if source.get("protection") else None
        try:
            word = word_bytes(text, caution, styles)
        except (OSError, ValueError, TypeError):
            raise Failure("export.failed") from None
        def checked(data, kind, **around):
            if not data or len(data) > _LIMIT:
                raise Failure("export.failed" if kind=="word" else "export.pdf_failed")
            encoded = base64.b64encode(data).decode("ascii")
            return encoded, self.inspect(text=text,caution=caution,format=kind,data=encoded,review=source["review"],
                                         style=json.dumps(styles,sort_keys=True,ensure_ascii=False,separators=(",",":")),
                                         protection=protection, **around)
        encoded, found = checked(word,"word")
        renderer = "python-docx 1.2.0 / H76 readback 2"
        if format == "pdf":
            encoded, found = checked(local_pdf(word,self.converter,self.temporary_root),"pdf",around=found["around"])
            renderer += " / LibreOffice 26.8.3.1"
        digest = hashlib.sha256(base64.b64decode(encoded)).hexdigest()
        rendition = self.seal(account=account,matter=matter,entry=entry,projection=source["key"],format=format,
                              caution=caution,digest=digest,inspection=found["inspection"],renderer=renderer,data=encoded)
        return rendition | {"projection":source["key"],"digest":digest,"data":encoded,"format":format,
                            **({"omission_notice": source["omission_notice"]} if source.get("omission_notice") else {})}
