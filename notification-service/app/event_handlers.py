"""
What the Notification Worker does with each shipment event.

1. Build the email (skip events that don't need one, or shipments
   without a customer email - e.g. staff-created orders).
2. INSERT a Notification row with the event_id (UNIQUE) - if it already
   exists, this is a duplicate: skip it.
3. Send the email.
4. COMMIT.

If sending fails, the rollback removes the row from step 2, and the
event is retried later. (Rare edge case: email sent but the commit then
fails -> the customer could get the same email twice. "At-least-once"
delivery means we accept a rare duplicate email rather than a lost one.)
"""
import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import mailer
from app.email_builder import build_email
from app.models import Notification


logger = logging.getLogger("notification-worker")


def handle_shipment_event(db: Session, event: dict) -> str:
    """Returns 'sent', 'duplicate' or 'skipped'."""
    email = build_email(event)
    shipment = event.get("shipment") or {}
    recipient = shipment.get("customer_email")

    if email is None or not recipient:
        return "skipped"

    subject, text, html = email

    db.add(Notification(
        event_id=event["event_id"],
        tracking_number=shipment.get("tracking_number", ""),
        recipient=recipient,
        subject=subject,
    ))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        logger.info("Already emailed for event %s", event["event_id"])
        return "duplicate"

    try:
        mailer.send_email(recipient, subject, text, html)
    except Exception:
        db.rollback()      # not recorded -> will be retried
        raise

    db.commit()
    logger.info("Emailed %s: %s", recipient, subject)
    return "sent"
