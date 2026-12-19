"""What the advocate is told of a failure, in plain words (docs/03_design/shared.md, section 5, says what each must tell them).

A code whose words are not here yet belongs to a slice that is not built. Until then it gets the general words, which are true of any.
"""
from nm.shared.failures import UNCLASSIFIED

_SAVED = "Everything you wrote is saved."
TOLD = {
    "upload.unchecked": "Safety scan unavailable. The paper remains on hold. Retry after clearance is restored.",
    "upload.malware": "The safety scan refused this file. Cancel it and choose a safe source.",
    "paper.kind_not_read": "Only approved exercise papers can be read here. Cancel this upload.",
    "paper.unreadable_now": "The visible pages could not be confirmed. Keep the original and check the file.",
    "export.failed": "The selected file could not be inspected or is no longer current. Return to the matter and retry.",
    "export.pdf_failed": "The PDF could not be checked. You can request Word separately if the work is still eligible.",
    "access.not_signed_in": "Please sign in.",
    "access.not_yours": "This could not be found.",
    "access.other_site": "Please reload this page, and try again.",
    "access.joining_full": "NM is not taking new accounts at present.",
    "access.terms_changed": "Finish registering, or accept the changed notice, before giving NM anything new. Anything already saved stays open to read.",
    "access.suspended": "This account is suspended. Sign in again to see your restricted profile. Work cannot continue until the owner lifts the suspension.",
    "access.allowance_used": "There is not enough allowance for new work. Ask the owner for more. Your saved work and original covered work are kept.",
    "access.keeping_failed": "NM cannot confirm this account's protected balance or permission. Wait for recovery and try again.",
    "access.signin_failed": "Signing in did not finish. Please try again.",
    "access.code_refused": "The code did not match or has expired. You can ask for a new one.",
    "access.codes_limit": "Too many codes were requested. Try again in a minute. If the daily limit was reached, try tomorrow.",
    "access.password_weak": "Choose a less common password that differs from your name and email address.",
    "access.too_many_tries": "Too many sign-in attempts. Please try again in 15 minutes.",
    "gateway.connection_opened": f"NM has stopped sending, to keep the matter private. {_SAVED}",
    "gateway.instructions_not_approved": "NM is being updated, and will carry on once that is done.",
    "gateway.not_allowed": "The current model setting or route is unavailable. Ask the owner to check approval before continuing.",
    "gateway.key_missing": f"NM cannot reach the AI service just now. {_SAVED}",
    "gateway.provider_refused": f"This step could not be completed. {_SAVED}",
    "gateway.provider_temporary": f"The AI service is busy. {_SAVED}",
    "model.output_did_not_fit": f"This step could not be completed. {_SAVED}",
    "turn.safety_stop": f"This has taken more work than usual, so it has stopped to ask you first. {_SAVED}",
    "library.unavailable": f"NM cannot read its law library just now. {_SAVED}",
    "store.busy": "NM is busy. Please try again in a moment.",
    "records.unwritable": "NM cannot confirm this operation. Wait for recovery and check its status before trying again.",
    "handover.refused": "NM could not accept this request. Refresh and check the details.",
    "store.write_failed": "NM could not save this, and has paused until it can.",
    # Once alerts are built (S19), this also says that the owner has been told.
    UNCLASSIFIED: "Something went wrong, and it has been recorded.",
}


def told(code: str) -> str:
    return TOLD.get(code, TOLD[UNCLASSIFIED])
