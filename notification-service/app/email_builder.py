"""Turns a shipment event into an email (subject + plain text + HTML)."""
import html
import os

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")

# What to tell the customer for each status
STATUS_MESSAGES = {
    "PICKED_UP": ("has been picked up", "Your parcel has left our {origin} warehouse."),
    "IN_TRANSIT": ("is on its way", "Your parcel is travelling from {origin} to {destination}."),
    "OUT_FOR_DELIVERY": ("is out for delivery", "Our delivery partner will reach {destination} today."),
    "DELIVERED": ("has been delivered", "Your parcel was delivered in {destination}. Thank you for shopping with us!"),
    "CANCELLED": ("has been cancelled", "Your order was cancelled. Any reserved items have been released."),
}


def build_email(event: dict):
    """Returns (subject, text, html) - or None if this event needs no email."""
    shipment = event.get("shipment") or {}
    event_type = event.get("event_type")
    tracking = shipment.get("tracking_number", "")
    name = shipment.get("customer_name") or "there"
    link = f"{FRONTEND_URL}/track/{tracking}"
    places = {"origin": shipment.get("origin", ""), "destination": shipment.get("destination", "")}

    if event_type == "shipment.created":
        headline = "Order placed"
        subject = f"Order confirmed: {tracking}"
        message = "Thanks for your order! It will ship from our {origin} warehouse to {destination}.".format(**places)
    elif event_type == "shipment.status_changed" and event.get("to_status") in STATUS_MESSAGES:
        action, template = STATUS_MESSAGES[event["to_status"]]
        headline = f"Your order {action}"
        subject = f"{tracking} {action}"
        message = template.format(**places)
    else:
        return None

    items = shipment.get("items") or []
    item_lines = [f"{i['quantity']} x {i.get('product_name') or i['sku']}" for i in items]

    text = "\n".join([
        f"Hi {name},",
        "",
        message,
        "",
        "Items:",
        *[f"  - {line}" for line in item_lines],
        "",
        f"Track your parcel: {link}",
        "",
        "- ShipTrack",
    ])

    e = html.escape
    html_body = f"""\
<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#1f2937">
  <h2 style="color:#4338ca;margin-bottom:4px">{e(headline)}</h2>
  <p style="color:#6b7280;margin-top:0">Tracking number <b>{e(tracking)}</b></p>
  <p>Hi {e(name)},</p>
  <p>{e(message)}</p>
  <ul>{"".join(f"<li>{e(line)}</li>" for line in item_lines)}</ul>
  <p><a href="{e(link)}" style="background:#4338ca;color:white;padding:10px 18px;border-radius:8px;text-decoration:none">Track your parcel</a></p>
  <p style="color:#9ca3af;font-size:12px">ShipTrack</p>
</div>"""

    return subject, text, html_body
