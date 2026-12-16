"""The small model that turns words into meaning (docs/03_design/part-10-authority-sources.md, section 2). Both of the library's indexes were made
with it. It runs on this computer, and nothing leaves.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from nm.authority_sources.nearest import card
from nm.shared.failures import Failure

MODEL = "BAAI/bge-large-en-v1.5"
#: Its maker's own words before a question, as the library's indexes were tried with (reuse.md, section 3.10).
_BEFORE_A_QUESTION = "Represent this sentence for searching relevant passages: "
_MOST_PIECES = 512


class Meaning:
    def __init__(self, folder: Path):
        self._folder, self._turn, self._ready = folder, threading.Lock(), None

    def of(self, question: str) -> Any:
        """The question's meaning, as one row of numbers of length one."""
        with self._turn:
            if self._ready is None:
                self._ready = _open(self._folder)
            torch, cut, model = self._ready
            pieces = cut(_BEFORE_A_QUESTION + question, return_tensors="pt").to(model.device)
            if pieces["input_ids"].shape[1] > _MOST_PIECES:
                raise Failure("handover.refused", handover="H19 search", field="looking_for", problem="it is too long to be searched for at once",
                              remedy="Ask for one thing at a time, in a sentence or two.")
            with torch.inference_mode():
                return torch.nn.functional.normalize(model(**pieces).last_hidden_state[:, 0], dim=1).cpu().numpy()


def _open(folder: Path) -> tuple[Any, Any, Any]:
    # It reads the files in the folder, and never asks its maker's website for anything.
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    try:
        import torch
        import transformers
        transformers.utils.logging.disable_progress_bar()
        given = {"pretrained_model_name_or_path": str(folder), "local_files_only": True}
        return torch, transformers.AutoTokenizer.from_pretrained(**given), transformers.AutoModel.from_pretrained(**given).eval().to(card() or "cpu")
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        raise Failure("library.unavailable", kind="NoModel") from error
