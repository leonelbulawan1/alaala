"""Outgoing email (beneficiary invitations).

Configured only through environment variables, so no secret is ever in the code:

  ALAALA_EMAIL_PROVIDER = ""        off — the owner copies the invitation link instead
                          "console" development: the message is written to the server log
                          "brevo"   Brevo transactional email over HTTPS (free tier; works on hosts
                                    that block SMTP ports, such as Render's free plan)
                          "smtp"    any SMTP server with STARTTLS (e.g. Gmail with an app password)
  ALAALA_EMAIL_FROM, ALAALA_EMAIL_FROM_NAME
  ALAALA_BREVO_API_KEY                               (brevo)
  ALAALA_SMTP_HOST, _PORT, _USERNAME, _PASSWORD      (smtp)

``send`` never raises: it returns "sent", "failed" or "not_configured", and the caller
always has the invitation link to fall back on.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

log = logging.getLogger("alaala.email")


def provider() -> str:
    s = get_settings()
    p = (s.email_provider or "").strip().lower()
    if p == "brevo" and not (s.brevo_api_key and s.email_from):
        return ""
    if p == "smtp" and not (s.smtp_host and s.email_from):
        return ""
    return p if p in ("console", "brevo", "smtp") else ""


def is_configured() -> bool:
    return provider() != ""


def send(to: str, subject: str, text: str, html: str) -> str:
    s = get_settings()
    p = provider()
    if not p:
        return "not_configured"
    try:
        if p == "console":
            log.info("EMAIL (console) to=%s subject=%s\n%s", to, subject, text)
        elif p == "brevo":
            r = httpx.post("https://api.brevo.com/v3/smtp/email", timeout=15, headers={
                "api-key": s.brevo_api_key, "accept": "application/json", "content-type": "application/json"},
                json={"sender": {"name": s.email_from_name, "email": s.email_from}, "to": [{"email": to}],
                      "subject": subject, "htmlContent": html, "textContent": text})
            r.raise_for_status()
        else:
            msg = EmailMessage()
            msg["From"] = f"{s.email_from_name} <{s.email_from}>"
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(text)
            msg.add_alternative(html, subtype="html")
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                if s.smtp_username:
                    smtp.login(s.smtp_username, s.smtp_password)
                smtp.send_message(msg)
        return "sent"
    except Exception as exc:  # never break the owner's request because email failed
        log.warning("email to %s failed via %s: %s", to.split("@")[-1], p, type(exc).__name__)
        return "failed"
