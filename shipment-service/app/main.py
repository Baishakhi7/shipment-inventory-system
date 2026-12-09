from fastapi.middleware.cors import CORSMiddleware

from fastapi import FastAPI

from app.routers.analytics import router as analytics_router
from app.routers.shipments import router as shipment_router


# Tables are created and updated by Alembic migrations
# (alembic upgrade head runs when the container starts).

app = FastAPI(
    title="Shipment Tracking API",
    description="REST API for shipment tracking and management",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message": "Shipment Tracking API is running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}


app.include_router(shipment_router)
app.include_router(analytics_router)