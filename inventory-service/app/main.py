from fastapi.middleware.cors import CORSMiddleware

from fastapi import FastAPI

from app.routers.inventory import router as inventory_router


# Tables are created and updated by Alembic migrations
# (alembic upgrade head runs when the container starts).


app = FastAPI(
    title="Inventory Management API",
    description="REST API for inventory management",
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
    return {
        "message": "Inventory Management API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


app.include_router(inventory_router)