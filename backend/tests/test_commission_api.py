"""Commission API contract and read transaction tests, without database I/O."""

from datetime import UTC, date, datetime
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response

from app.api.v1.endpoints.commissions import read_commission_report, router
from app.schemas.commission import CommissionReport, CommissionTotals

START = date(2026, 12, 1)
END = date(2026, 12, 31)
SERVICE = "app.api.v1.endpoints.commissions.get_commission_report"


class CommissionApiTests(TestCase):
    def test_openapi_read_only_report(self):
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        schema = app.openapi()
        path = schema["paths"]["/api/v1/commissions/report"]
        self.assertEqual(set(path), {"get"})
        operation = path["get"]
        required = {p["name"] for p in operation["parameters"] if p["required"]}
        self.assertEqual(required, {"date_from", "date_to"})
        names = {p["name"] for p in operation["parameters"]}
        self.assertEqual(
            names, {"date_from", "date_to", "salesman_id", "skip", "limit"}
        )
        self.assertEqual(
            operation["responses"]["200"]["content"]["application/json"]["schema"][
                "$ref"
            ],
            "#/components/schemas/CommissionReport",
        )

    def test_filters_and_read_only_transaction(self):
        db, response, salesman_id = Mock(), Response(), uuid4()
        expected = CommissionReport(
            date_from=START,
            date_to=END,
            salesman_id=salesman_id,
            calculated_at=datetime.now(UTC),
            totals=CommissionTotals(),
            salesmen=[],
            lines=[],
            skip=20,
            limit=10,
            has_more=False,
        )
        with patch(SERVICE, return_value=expected) as service:
            report = read_commission_report(
                db, response, START, END, salesman_id, 20, 10
            )
        self.assertEqual(report, expected)
        service.assert_called_once_with(
            db,
            date_from=START,
            date_to=END,
            salesman_id=salesman_id,
            skip=20,
            limit=10,
        )
        db.rollback.assert_called_once_with()
        db.commit.assert_not_called()
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")

    def test_invalid_date_range(self):
        db = Mock()
        with patch(SERVICE) as service, self.assertRaises(HTTPException) as error:
            read_commission_report(db, Response(), END, START, None, 0, 100)
        self.assertEqual(error.exception.status_code, 422)
        service.assert_not_called()
        db.rollback.assert_called_once_with()

    def test_invalid_pagination(self):
        db = Mock()
        with patch(SERVICE) as service, self.assertRaises(HTTPException) as error:
            read_commission_report(db, Response(), START, END, None, 0, 501)
        self.assertEqual(error.exception.status_code, 422)
        service.assert_not_called()
        db.rollback.assert_called_once_with()

    def test_rollback_on_service_failure(self):
        db = Mock()
        with (
            patch(SERVICE, side_effect=RuntimeError("test failure")),
            self.assertRaisesRegex(RuntimeError, "test failure"),
        ):
            read_commission_report(db, Response(), START, END, None, 0, 100)
        db.rollback.assert_called_once_with()
        db.commit.assert_not_called()
