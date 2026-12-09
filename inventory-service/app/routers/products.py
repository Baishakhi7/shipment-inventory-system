from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.dependencies import ANY_USER, get_db
from app.schemas.inventory import ProductResponse
from app.services.inventory_service import product_catalogue


router = APIRouter(prefix="/products", tags=["Products"])


# The catalogue every logged-in user (customers too) picks from when ordering.
# Shows TOTAL free stock, but not which warehouse holds it.
@router.get("/", response_model=List[ProductResponse])
def get_products(
    db: Session = Depends(get_db),
    _user: CurrentUser = Depends(ANY_USER),
):
    return product_catalogue(db)
