import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.auth import router as auth_router


# Tables are created and updated by Alembic migrations.
# The first admin is created by app/seed.py.
# (Both run when the container starts - see Dockerfile.)

app = FastAPI(
    title="Auth API",
    description="Users, login and JWT tokens for ShipTrack",
    version="1.0.0",
)

# Browser pages allowed to call this API: the frontend, and the
# Swagger pages of the other two services (for their Authorize button)
ALLOWED_ORIGINS = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://localhost:8000,http://localhost:8001",
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "healthy"}


app.include_router(auth_router)
