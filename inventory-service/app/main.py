from fastapi.middleware.cors import CORSMiddleware

from fastapi import FastAPI

from app.routers.allocations import router as allocations_router
from app.routers.inventory import router as inventory_router
from app.routers.products import router as products_router
from app.routers.warehouses import router as warehouses_router


# Tables are created and updated by Alembic migrations
# (alembic upgrade head runs when the container starts).

app = FastAPI(
    title="Inventory Management API",
    description="Warehouses, products, stock and order allocation",
    version="2.0.0"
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
    return {
        "message": "Inventory Management API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


app.include_router(warehouses_router)
app.include_router(products_router)
app.include_router(inventory_router)
app.include_router(allocations_router)
