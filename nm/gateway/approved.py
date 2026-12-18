"""Maximum permitted material categories, subject to current route and instruction approval (3I P11, FR-35/36)."""
from __future__ import annotations

from nm.shared.failures import Failure

MATTER_TEXT, PAGE_IMAGES, RECORDING = "matter text", "page images", "a recording"

#: Each service outside NM that may be sent matter material, by its short name, and the kinds it may be sent.
MAY_RECEIVE = {"openai": frozenset({MATTER_TEXT, PAGE_IMAGES, RECORDING})}

#: The versions of instructions that the owner has approved, by fingerprint, with what each is and when. Until the owner's console holds
#: them (S5), the owner approves in conversation, and the words go into the code with their fingerprint here.
APPROVED = {"efbfd0df9edca88d435ddb6e0f710abc836da450430caffba9a711bd9141fd00": "The lead's first instructions, 16 December 2026"}


def check_processor(processor: str, material: str) -> None:
    if material not in MAY_RECEIVE.get(processor, ()):
        raise Failure("gateway.not_allowed")


def check_version(named: str, worked_out: str) -> None:
    """`worked_out` is the gateway's own, from the words it is about to send, so that words changed under an approved fingerprint are found."""
    if worked_out != named or worked_out not in APPROVED:
        raise Failure("gateway.instructions_not_approved")
