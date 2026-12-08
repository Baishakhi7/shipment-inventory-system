from fastapi.middleware.cors import CORSMiddleware

from fastapi import FastAPI

from app.database import Base, engine
from app.models.shipment import Shipment, ShipmentStatusHistory  # noqa: F401 (registers tables)
from app.routers.shipments import router as shipment_router


Base.metadata.create_all(bind=engine)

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