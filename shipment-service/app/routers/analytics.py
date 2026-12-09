"""
ANALYTICS for the staff dashboard.

Everything is calculated by the DATABASE with aggregate SQL (COUNT, SUM,
GROUP BY) instead of downloading every shipment into Python and counting
there. That matters once there are millions of rows: the database sends
back a handful of numbers, not the whole table.
"""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import CurrentUser, require_roles
from app.database import SessionLocal
from app.models.shipment import Shipment, ShipmentItem, ShipmentStatusHistory


router = APIRouter(prefix="/analytics", tags=["Analytics"])

STAFF = require_roles("admin", "staff")
DAYS = 14


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _as_utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@router.get("/summary")
def summary(
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(STAFF),
):
    # 1. How many shipments in each status
    #    SELECT status, COUNT(*) FROM shipments GROUP BY status
    by_status = dict(
        db.query(Shipment.status, func.count(Shipment.id))
        .group_by(Shipment.status)
        .all()
    )
    total = sum(by_status.values())
    delivered = by_status.get("DELIVERED", 0)
    cancelled = by_status.get("CANCELLED", 0)
    in_progress = total - delivered - cancelled

    # 2. Orders per day for the last 14 days (days with no orders = 0)
    #    SELECT DATE(created_at), COUNT(*) ... GROUP BY DATE(created_at)
    since = datetime.now(timezone.utc) - timedelta(days=DAYS - 1)
    day = func.date(Shipment.created_at)
    counts = {
        str(d): n
        for d, n in db.query(day, func.count(Shipment.id))
        .filter(Shipment.created_at >= since.replace(hour=0, minute=0, second=0, microsecond=0))
        .group_by(day)
        .all()
    }
    today = date.today()
    per_day = [
        {"date": str(today - timedelta(days=offset)), "count": counts.get(str(today - timedelta(days=offset)), 0)}
        for offset in range(DAYS - 1, -1, -1)
    ]

    # 3. Average time from order to delivery (last 500 deliveries)
    #    JOIN each shipment with its "-> DELIVERED" history row
    delivered_rows = (
        db.query(Shipment.created_at, ShipmentStatusHistory.changed_at)
        .join(ShipmentStatusHistory, ShipmentStatusHistory.shipment_id == Shipment.id)
        .filter(ShipmentStatusHistory.to_status == "DELIVERED")
        .order_by(ShipmentStatusHistory.changed_at.desc())
        .limit(500)
        .all()
    )
    durations = [
        (_as_utc(done) - _as_utc(created)).total_seconds() / 3600
        for created, done in delivered_rows
        if created and done
    ]
    avg_delivery_hours = round(sum(durations) / len(durations), 1) if durations else None

    # 4. Best-selling products (ignoring cancelled orders)
    #    SELECT sku, name, SUM(quantity) ... GROUP BY sku ORDER BY 3 DESC LIMIT 5
    units = func.sum(ShipmentItem.quantity)
    top_products = [
        {"sku": sku, "name": name or sku, "units": int(n)}
        for sku, name, n in db.query(ShipmentItem.sku, func.max(ShipmentItem.product_name), units)
        .join(Shipment, Shipment.id == ShipmentItem.shipment_id)
        .filter(Shipment.status != "CANCELLED")
        .group_by(ShipmentItem.sku)
        .order_by(units.desc())
        .limit(5)
        .all()
    ]

    # 5. Where orders go
    top_destinations = [
        {"destination": dest, "count": n}
        for dest, n in db.query(Shipment.destination, func.count(Shipment.id))
        .group_by(Shipment.destination)
        .order_by(func.count(Shipment.id).desc())
        .limit(5)
        .all()
    ]

    return {
        "total_shipments": total,
        "delivered": delivered,
        "cancelled": cancelled,
        "in_progress": in_progress,
        "cancellation_rate": round(cancelled / total * 100, 1) if total else 0.0,
        "avg_delivery_hours": avg_delivery_hours,
        "by_status": by_status,
        "per_day": per_day,
        "top_products": top_products,
        "top_destinations": top_destinations,
    }
