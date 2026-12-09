FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# 1. Create notification_db if missing  2. Migrations  3. Start the worker
CMD ["sh", "-c", "python -m app.create_database && alembic upgrade head && python -m app.worker"]
