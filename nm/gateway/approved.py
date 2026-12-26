"""Maximum permitted material categories, subject to current route and instruction approval (3I P11, FR-35/36)."""
from __future__ import annotations

from nm.shared.failures import Failure

MATTER_TEXT, PAGE_IMAGES, RECORDING = "matter text", "page images", "a recording"

#: Each service outside NM that may be sent matter material, by its short name, and the kinds it may be sent.
MAY_RECEIVE = {"openai": frozenset({MATTER_TEXT, PAGE_IMAGES, RECORDING})}

#: The versions of instructions that the owner has approved, by fingerprint, with what each is and when. Until the owner's console holds
#: them (S5), the owner approves in conversation, and the words go into the code with their fingerprint here.
APPROVED = {"efbfd0df9edca88d435ddb6e0f710abc836da450430caffba9a711bd9141fd00": "The lead's first instructions, 16 December 2026",
            "b43f0ca66d5f5b79e4e2b9e11555a088619d7c8d81bfb98545f21e317defd136":
                "The lead's current instructions (lead.md), Luna at medium effort: approved by the owner, 21 December 2026",
            "eed25e93f101efe9ac7878058d5cd3420df7d4ae6f4fa90e7a0491a8034ec7a4": "The lead's instructions with last days counted again by code (DR-045), Luna at low effort: approved by the owner to run, 21 December 2026",
    "75d947accc8dbf800c770cb160352531d92f764adfc1e6600daccad2f4b3e3dc": "The lead's instructions with last days counted again by code (DR-045), Luna at medium effort: approved by the owner to run, 21 December 2026",
    "05f8eadd4d3a02330f2d9c258c1400533c34df19f74a8341a4b0aa287e0ab65b": "The lead's instructions with last days counted again by code (DR-045), Luna at high effort: approved by the owner to run, 21 December 2026",
    "14cd65400310c1c868a3d99ed64a924ac7b1752efa5fa68c1ebf21815b1446da": "The reviewer's instructions, Luna at extra high effort, reading all work but drafts (DR-045): approved by the owner, 21 December 2026",
    "11c2fab27a05428a324cdfe1e2bb630d24c5180f4a81e0a5ec3a7a626af0904f":
                "The lead's instructions with the last days that hold (DR-018), Luna at medium effort: approved by the owner, 21 December 2026",
            "16a3f7214652cf41c82027120a347280b72403a9af84f871112f6da6da615ad3":
                "The independent reviewer's current instructions (reviewer.md), Terra at medium effort: approved by the owner, 21 December 2026",
            "786be29361b34b37a25cd214503c2912e1856833e915fc749e7bb25b2bd47d96":
                "The page reader's instructions (page_reader.md), Luna at low effort (DR-046): approved by the owner, 22 December 2026",
            "d3053f87a11ef1b77b7b27ac89e9433aac71f0c4b25659d199936be438d844c7":
                "The transcriber's words of context (transcriber.md), gpt-transcribe (DR-046): approved by the owner, 22 December 2026",
            "5084fbe86c09fbab6b65e22ae4a08416657324b100b299dca49f920be9e6309c":
                "The lead's instructions with CR-01 to CR-05 (lead.md), Luna at low effort: approved by the owner, 23 December 2026",
            "ade57e1a375ab19ce9ff2b9d3cb381a54679e65f73f8b942f759025b8335caf6":
                "The lead's instructions with CR-01 to CR-05 (lead.md), Luna at medium effort: approved by the owner, 23 December 2026",
            "7d8df238489db30b53f764ae7fd1499ee371482bdc00ddbbb29bac1ae910ff64":
                "The lead's instructions with CR-01 to CR-05 (lead.md), Luna at high effort: approved by the owner, 23 December 2026",
            "a95e3b8f45eb232914d22d39ef41a1153f80888672fd50ae925a20642e65ebaf":
                "The independent reader's instructions with DR-047 and CR-01 to CR-05 (reviewer.md), Luna at extra high effort, reading all work but drafts: approved by the owner, 23 December 2026",
            "a538467bd13a582b27476806580b5e89ec8a51e6638440747a5542d416da6d78":
                "The independent reader's instructions with DR-047 and CR-01 to CR-05 (reviewer.md), Terra at medium effort, reading drafts: approved by the owner, 23 December 2026",
            "0b23415838e79fcb55002e5f9fdb0c88e544d0f7f90101ace5f604f3729a71a5":
                "The instructions for looking at a page again (page_look.md), Luna at medium effort (CR-05): approved by the owner, 23 December 2026"}
#: TRIAL ENTRIES, scratch copy only (CR-07 to CR-12 and CR-18, 24 December 2026). The owner has NOT approved these for live use.
APPROVED |= {
    "a53d85447cf14dee738d7dc22f8fa9cfa363add985d7030dad92d145f38301d7": "TRIAL, scratch copy only: lead, Luna low",
    "4777b31b4a85a9a06b7f12fda9d9158df96f7b584f4c8ae6a8548ef1e04e70fd": "TRIAL, scratch copy only: lead, Luna medium",
    "90f2eae073759970902ce10c9c3382b59238a19eaca92efaa226e5baf7016930": "TRIAL, scratch copy only: lead, Luna high",
    "cf1f290c1f74fe2d11e914e337408d48e0636013eb7b06bf3a02c897197971ce": "TRIAL, scratch copy only: reviewer, Luna extra high",
    "da3613d4ed544f785ee40cfc5849062151351dd252e10f23b1d73d0b4f1a67d2": "TRIAL, scratch copy only: reviewer of drafts, Terra medium",
    "0b23415838e79fcb55002e5f9fdb0c88e544d0f7f90101ace5f604f3729a71a5": "TRIAL, scratch copy only: second look at a page, Luna medium",
    "c9ff060198aca44124c91e2b75bb765054b283a69109f3793c4a0a9706a5d23a": "TRIAL, step 3 (CR-16), not approved by the owner: lead, Luna low",
    "9597f718a9bbc4469376a81ed8296d6ca99273511fc8462c4c04284460add1e2": "TRIAL, step 3 (CR-16), not approved by the owner: lead, Luna medium",
    "b289636a1b1e4b8f3f574bed3e7791c5479c9b7713740b10242d7763c9d8450c": "TRIAL, step 3 (CR-16), not approved by the owner: lead, Luna high",
    "239c6a5784b2e29ae5fb1240b465de9eb0fbcd3671471020abd23c0514f582f4": "TRIAL, step 3 (CR-19), not approved by the owner: reviewer, Luna extra high",
    "2aec84f95bf4429c0d7f573256edfd00bad00586303321c6ae518c743935bec4": "TRIAL, step 3 (CR-19), not approved by the owner: reviewer of drafts, Terra medium",
    "63434902891dfd9f341ec2a64f201edb76100fd8d4683afce293b0b7857bff9c": "TRIAL, step 4 (CR-20, how to ask), not approved by the owner: lead, Luna low",
    "bfb324afa8e9408dc5de1e5ce43abaff75ab560de8aadf1e2106d927551f2fbe": "TRIAL, step 4 (CR-20, how to ask), not approved by the owner: lead, Luna medium",
    "76120badb33863397eb7502c6c1e9c3cde8572152dd19386b3b11b6fc88d424b": "TRIAL, step 4 (CR-20, how to ask), not approved by the owner: lead, Luna high",
    "11a6eb3ae12b00f843c21da0d56b1bef0375ab1cd4fc695f246bf878144c544e": "TRIAL, step 4 (CR-22), not approved by the owner: reviewer, Luna extra high",
    "df4cfc5c87b134cb02d9fd95ea14347ad8163fb5676bd92c9f147ee2fb693741": "TRIAL, step 4 (CR-22), not approved by the owner: reviewer of drafts, Terra medium",
}
#: END OF TRIAL ENTRIES


def check_processor(processor: str, material: str) -> None:
    if material not in MAY_RECEIVE.get(processor, ()):
        raise Failure("gateway.not_allowed")


def check_version(named: str, worked_out: str) -> None:
    """`worked_out` is the gateway's own, from the words it is about to send, so that words changed under an approved fingerprint are found."""
    if worked_out != named or worked_out not in APPROVED:
        raise Failure("gateway.instructions_not_approved")
