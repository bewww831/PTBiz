from fastapi import APIRouter

from app.api.v1.endpoints import (
    catalog_items,
    categories,
    health,
    units,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(categories.router)
api_router.include_router(units.router)
api_router.include_router(catalog_items.router)
