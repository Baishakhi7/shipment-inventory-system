"""Sending email over SMTP. Locally the SMTP server is Mailpit (a fake inbox)."""
import os
import smtplib
from email.message import EmailMessage

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
MAIL_FROM = os.getenv("MAIL_FROM", "ShipTrack <no-reply@shiptrack.local>")


def send_email(to: str, subject: str, text: str, html: str) -> None:
    message = EmailMessage()
    message["From"] = MAIL_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)                      # plain-text version
    message.add_alternative(html, subtype="html")  # pretty version

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
        smtp.send_message(message)
