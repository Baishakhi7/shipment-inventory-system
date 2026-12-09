# ShipTrack — Shipment & Inventory Platform

![CI](https://github.com/Baishakhi7/shipment-inventory-system/actions/workflows/ci.yml/badge.svg)

An event-driven logistics backend built as **four Python microservices**, a **React + TypeScript** frontend, **PostgreSQL** (one database per service) and **Redis** (event streams, caching, rate limiting), all running with one `docker compose up`.

Customers place multi-item orders; the system picks a warehouse that can fulfil the whole order, reserves stock without overselling, tracks the shipment through a strict state machine, updates stock and emails the customer through asynchronous events.

---

## Architecture

```mermaid
flowchart LR
    UI["React frontend<br/>:5173"]

    subgraph APIS["APIs"]
        AUTH["auth-service<br/>:8002"]
        SHIP["shipment-service<br/>:8000"]
        INV["inventory-service<br/>:8001"]
    end

    subgraph WORKERS["Background workers"]
        RELAY["shipment-outbox<br/>relay"]
        IW["inventory-worker"]
        NW["notification-worker"]
    end

    subgraph DATA["Data"]
        PG[("PostgreSQL<br/>auth_db · shipment_db<br/>inventory_db · notification_db")]
        R[("Redis<br/>streams · cache · rate limits")]
        MAIL["Mailpit<br/>:8025"]
    end

    UI -->|"login, JWT"| AUTH
    UI -->|"orders, tracking"| SHIP
    UI -->|"stock, catalogue"| INV
    SHIP -->|"reserve stock (sync, service token)"| INV
    SHIP -->|"status + event in ONE transaction"| PG
    RELAY -->|"outbox rows"| R
    R -->|"group: inventory"| IW
    R -->|"group: notifications"| NW
    IW -->|"fulfil / release"| PG
    NW -->|"SMTP"| MAIL
```

| Service | Responsibility |
|---|---|
| **auth-service** | Sign-up, login, PBKDF2 password hashing, JWT issuing, admin user management |
| **shipment-service** | Orders, state machine, status history, public tracking, analytics, transactional outbox |
| **inventory-service** | Warehouses, products, stock, warehouse allocation, catalogue cache |
| **notification-service** | Emails customers on every status change |
| **shipment-outbox** | Relays outbox rows to the Redis stream |
| **inventory-worker** | Applies delivered / cancelled events to stock |

---

## Features

- **Multi-item orders** across **multiple warehouses**: the order ships from one warehouse that holds every item, preferring the destination city.
- **No overselling:** stock is reserved with a single conditional `UPDATE … WHERE available >= qty`, verified by a test that sends 20 parallel orders against 10 units.
- **All-or-nothing reservations** with a **fixed lock order** (sorted by product id). Without it, PostgreSQL raises `DeadlockDetected`. This is proven by a test.
- **Shipment state machine:** `CREATED → PICKED_UP → IN_TRANSIT → OUT_FOR_DELIVERY → DELIVERED`, with `CANCELLED` allowed only before transit. Every change is recorded in a timeline.
- **Saga compensation:** if saving an order fails after stock was reserved, the reservation is released.
- **Transactional outbox + Redis Streams:** status changes and their events are committed together, and consumers process them with retries, a dead-letter stream and **idempotent** handlers.
- **Role-based access** (admin / staff / customer) with JWT. Customers only ever see their own orders (404, not 403, for anyone else's).
- **Public tracking page** with a masked customer name, linked from every email.
- **Email notifications** for each step (Mailpit inbox in development).
- **Redis caching** of the product catalogue (cache-aside with invalidation on every stock change).
- **Rate limiting:** 5 failed logins → 15-minute lock, sign-up and order limits, returning `429` with `Retry-After`.
- **Analytics dashboard:** orders per day, status mix, average delivery time, best sellers and low-stock alerts, all computed with SQL aggregations.
- **Alembic migrations**, including data migrations that preserve existing stock and shipments.

---

## Running it

**Requirements:** Docker Desktop.

```bash
cp .env.example .env          # then set JWT_SECRET, POSTGRES_PASSWORD, ADMIN_PASSWORD
docker compose up --build -d
```

| URL | What |
|---|---|
| http://localhost:5173 | Web app (log in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `.env`) |
| http://localhost:8025 | Mailpit, every email the system sends |
| http://localhost:8000/docs | Shipment API (Swagger; use **Authorize** to log in) |
| http://localhost:8001/docs | Inventory API |
| http://localhost:8002/docs | Auth API |

Migrations run automatically when each container starts; no manual database setup is needed.

### Try the resilience demo

```bash
docker compose stop inventory-worker     # inventory processing is down
# deliver an order in the web app: it still succeeds, emails still arrive
docker compose start inventory-worker    # stock catches up within seconds
```

---

## Engineering decisions

| Problem | Decision | Trade-off |
|---|---|---|
| Two customers buy the last item at once | Check and update in **one atomic SQL statement**, plus `CHECK` constraints in the database | Slightly more complex queries; correctness guaranteed by PostgreSQL |
| Multi-item orders could deadlock | Lock rows in a **consistent order** (sorted product ids) | None in practice; demonstrated by a failing test when removed |
| Order creation spans two services | **Synchronous reserve + saga compensation** (release if the save fails) | Needs inventory up to *place* an order; a later step is resilient |
| Status change + notifying other services ("dual write") | **Transactional outbox** + relay | Events arrive a moment later (eventual consistency) |
| Messages can be delivered twice | **Idempotent consumers**: `event_id` stored in the same transaction as the side effect | Small extra table per consumer |
| Message broker | **Redis Streams** (consumer groups, ack, reclaim, dead-letter stream) | Fewer routing features than RabbitMQ/Kafka; reuses Redis already needed for caching |
| Service independence | **Database per service**; services talk only through APIs/events | Cross-service reporting needs events or API calls |
| Auth between services | **JWT (HS256)** verified locally by each service; short-lived service token for service-to-service calls | Shared secret: RS256 (private key only in auth) would be the next step |
| Read-heavy catalogue | **Cache-aside** with TTL and explicit invalidation | Briefly stale in a rare race; bounded by the TTL |
| Rate limiter when Redis is down | **Fail open** (allow requests) | Availability over strictness; a bank might choose fail-closed |

---

## Tests

~130 automated tests across the four services, run on every push by **GitHub Actions** against real PostgreSQL and Redis (see `.github/workflows/ci.yml`). Highlights:

- 20 concurrent orders for 10 units → exactly 10 succeed
- multi-item orders in opposite order → no deadlocks
- same event delivered twice → stock changes once, one email
- consumer failure → retried; after 5 attempts → dead-letter stream
- forged / expired JWT → 401; customer accessing another's order → 404
- every migration upgrades, matches the models (`alembic check`), downgrades and upgrades again

Run locally (SQLite, no Docker needed):

```bash
cd inventory-service
pip install -r requirements-dev.txt
pytest
```

Concurrency, Redis and migration tests run when `DATABASE_URL` (PostgreSQL) and `REDIS_URL` are set.

---

## Project structure

```
auth-service/          users, login, JWT
inventory-service/     warehouses, products, stock, allocation, cache, inventory worker
shipment-service/      orders, state machine, tracking, analytics, outbox + relay
notification-service/  email worker
frontend/              React + TypeScript (Vite)
postgres/init/         creates one database per service on first start
.github/workflows/     CI pipeline
docker-compose.yml     the whole system
```

Each Python service follows the same layout: `routers/` (HTTP) → `services/` (business rules) → `models/` (SQLAlchemy), with `schemas/` (Pydantic validation) and `migrations/` (Alembic).

---

## Possible next steps

- Split shipments when no single warehouse can fulfil an order
- RS256 tokens and refresh tokens; httpOnly cookies instead of localStorage
- Distance-based warehouse choice instead of same-city preference
- Metrics and tracing (Prometheus / OpenTelemetry)
- Cloud deployment
