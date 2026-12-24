from fastapi import APIRouter

from app.api.v1.endpoints import (
    billing_batches,
    billing_statements,
    catalog_items,
    categories,
    commissions,
    customers,
    health,
    invoices,
    payments,
    receivables,
    sales_orders,
    sales_returns,
    salesmen,
    units,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(categories.router)
api_router.include_router(units.router)
api_router.include_router(catalog_items.router)
api_router.include_router(customers.router)
api_router.include_router(salesmen.router)
api_router.include_router(sales_orders.router)
api_router.include_router(invoices.router)
api_router.include_router(sales_returns.router)
api_router.include_router(payments.router)
api_router.include_router(receivables.router)
api_router.include_router(billing_statements.router)
api_router.include_router(commissions.router)
api_router.include_router(billing_batches.router)
