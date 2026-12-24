from datetime import date
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI, Response
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints.billing_batches import preview_billing_batches, router
from app.models.billing_batch import BillingBatch, BillingBatchItem, BillingRun
from app.schemas.billing_batch import BatchFilters
from app.services.billing_batch_service import batch_query


def filters():
    return BatchFilters(
        scope="salesman",
        salesman_id=uuid4(),
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 31),
        billing_date=date(2026, 12, 31),
    )


class BatchApiTests(TestCase):
    def test_models(self):
        self.assertEqual(BillingRun.__tablename__, "billing_runs")
        self.assertEqual(BillingBatch.__tablename__, "billing_batches")
        self.assertEqual(BillingBatchItem.__tablename__, "billing_batch_items")

    def test_query(self):
        sql = str(batch_query(filters()).compile(dialect=postgresql.dialect())).lower()
        for field in (
            "invoices.salesman_id =",
            "invoices.invoice_date >=",
            "left outer join billing_statement_reservations",
            "group by sales_returns.invoice_id",
            "group by payment_allocations.invoice_id",
        ):
            self.assertIn(field, sql)

    def test_route_and_rollback(self):
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        route = app.openapi()["paths"]["/api/v1/billing-batches/preview"]
        self.assertEqual(set(route), {"post"})
        response, db = Response(), Mock()
        with patch("app.api.v1.endpoints.billing_batches.preview_batch") as service:
            result = preview_billing_batches(filters(), db, response)
        self.assertIs(result, service.return_value)
        db.rollback.assert_called_once_with()
        db.commit.assert_not_called()
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")
