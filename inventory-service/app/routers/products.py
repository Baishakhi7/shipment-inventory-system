from typing import List

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app import cache
from app.auth import CurrentUser
from app.dependencies import ANY_USER, get_db
from app.schemas.inventory import ProductResponse
from app.services.inventory_service import product_catalogue


router = APIRouter(prefix="/products", tags=["Products"])


# The catalogue every logged-in user (customers too) picks from when ordering.
# Shows TOTAL free stock, but not which warehouse holds it.
@router.get("/", response_model=List[ProductResponse])
def get_products(
    response: Response,
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ANY_USER),
):
    catalogue, was_cached = cache.get_catalogue(lambda: product_catalogue(db))
    # So you can SEE the cache working in the browser's Network tab / Swagger
    response.headers["X-Cache"] = "HIT" if was_cached else "MISS"
    return catalogue
