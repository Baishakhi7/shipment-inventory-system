from email import message_from_bytes
from uuid import uuid4

import pytest

from app import mailer
from app.database import SessionLocal
from app.email_builder import build_email
from app.event_handlers import handle_shipment_event
from app.models import Notification


def event(event_type="shipment.status_changed", to_status="OUT_FOR_DELIVERY", email="riya@mail.com"):
    return {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "to_status": to_status,
        "shipment": {
            "tracking_number": "SHP-ABC12345",
            "customer_name": "Riya Sharma",
            "customer_email": email,
            "origin": "Hyderabad",
            "destination": "Pune",
            "items": [{"sku": "PHN-CASE", "product_name": "Phone Case", "quantity": 2}],
        },
    }


def apply(evt):
    db = SessionLocal()
    try:
        return handle_shipment_event(db, evt)
    finally:
        db.close()


def sent_count():
    db = SessionLocal()
    try:
        return db.query(Notification).count()
    finally:
        db.close()


# ---------------- email content ----------------

def test_email_text_and_link():
    subject, text, html = build_email(event())
    assert subject == "SHP-ABC12345 is out for delivery"
    assert "Hi Riya Sharma" in text
    assert "2 x Phone Case" in text
    assert "http://localhost:5173/track/SHP-ABC12345" in text
    assert 'href="http://localhost:5173/track/SHP-ABC12345"' in html


def test_order_confirmation_email():
    subject, text, _ = build_email(event("shipment.created", to_status=None))
    assert subject == "Order confirmed: SHP-ABC12345"
    assert "ship from our Hyderabad warehouse to Pune" in text


def test_html_is_escaped():
    evt = event()
    evt["shipment"]["customer_name"] = "<script>x</script>"
    _, _, html = build_email(evt)
    assert "<script>" not in html


def test_events_without_email_are_skipped():
    assert build_email(event("shipment.deleted", to_status=None)) is None
    assert build_email(event(to_status="CREATED")) is None


# ---------------- sending ----------------

def test_sends_real_smtp_email(inbox):
    assert apply(event()) == "sent"
    assert len(inbox.messages) == 1
    envelope = inbox.messages[0]
    assert envelope.rcpt_tos == ["riya@mail.com"]
    msg = message_from_bytes(envelope.content)
    assert msg["Subject"] == "SHP-ABC12345 is out for delivery"
    assert msg.is_multipart()           # plain text + HTML
    assert sent_count() == 1


def test_duplicate_event_sends_one_email(inbox):
    evt = event()
    assert apply(evt) == "sent"
    assert apply(evt) == "duplicate"
    assert len(inbox.messages) == 1


def test_no_customer_email_skips(inbox):
    assert apply(event(email=None)) == "skipped"
    assert inbox.messages == []


def test_mail_server_down_is_retried_later(monkeypatch):
    monkeypatch.setattr(mailer, "SMTP_PORT", 1)        # nothing listens there
    with pytest.raises(OSError):
        apply(event())
    assert sent_count() == 0           # not recorded -> the retry will send it
