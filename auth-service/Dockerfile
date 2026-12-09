FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# 1. Create auth_db if it doesn't exist yet
# 2. Bring the tables up to date (migrations)
# 3. Create the first admin (if missing)
# 4. Start the API
CMD ["sh", "-c", "python -m app.create_database && alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8002"]
