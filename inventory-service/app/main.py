from fastapi import FastAPI

from app.database import Base, engine
from app.models.inventory import Inventory
from app.routers.inventory import router as inventory_router


Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="Inventory Management API",
    description="REST API for inventory management",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Inventory Management API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


app.include_router(inventory_router)