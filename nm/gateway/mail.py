"""Fixed account mail through Gmail, using the gateway's certificate checks (H55)."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from nm.shared.failures import Failure

_ACTIONS = {"join": "confirm your email address", "device": "sign in on a new device", "reset": "reset your password"}
_WAYS = {"email": "your email address and password", "google": "Google", "microsoft": "Microsoft"}


def message(sender: str, recipient: str, purpose: str, code: str, ways: list[str]) -> EmailMessage:
    mail = EmailMessage()
    mail["From"], mail["To"] = sender, recipient
    if purpose == "changed":
        mail["Subject"] = "Your Nyaymalaw password was changed"
        words = "Your password was changed and your previous sessions ended. If you did not do this, reset your password from Nyaymalaw."
    elif purpose == "existing":
        mail["Subject"] = "Sign in to your Nyaymalaw account"
        how = " or ".join(_WAYS[way] for way in ways)
        method = f" with {how}" if how else ""
        words = f"This email address already has a Nyaymalaw account. Open Nyaymalaw and sign in{method}."
    else:
        mail["Subject"] = "Your Nyaymalaw code"
        words = f"Use {code} to {_ACTIONS[purpose]} in Nyaymalaw. This code expires in 15 minutes. Enter it only on Nyaymalaw."
        if purpose == "device":
            words += " If you did not try to sign in, reset your password from Nyaymalaw."
        else:
            words += " If you did not ask for it, you can ignore this message."
    mail.set_content(words)
    return mail


def send(mail: EmailMessage, sender: str, password: str, tls: ssl.SSLContext) -> None:
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10, context=tls) as line:
            line.login(sender, password)
            line.send_message(mail)
    except ssl.SSLCertVerificationError:
        raise Failure("gateway.connection_opened") from None
    except smtplib.SMTPAuthenticationError:
        raise Failure("gateway.key_missing", kind="MailSignIn") from None
    except (OSError, smtplib.SMTPException):
        raise Failure("gateway.mail_failed", kind="AccountMail") from None
