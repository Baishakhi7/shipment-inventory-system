from fastapi import FastAPI

from app.database import Base, engine
from app.models.shipment import Shipment
from app.routers.shipments import router as shipment_router


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Shipment Tracking API",
    description="REST API for shipment tracking and management",
    version="1.0.0"
)


@app.get("/")
def root():
    return {"message": "Shipment Tracking API is running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}


app.include_router(shipment_router)