from datetime import date
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException

from app.api.v1.endpoints.commissions import read_commission_pdf, router
from app.services.invoice_pdf import PdfUnavailable

START = date(2026, 12, 1)
END = date(2026, 12, 31)
ENDPOINT = "app.api.v1.endpoints.commissions"


class CommissionPdfApiTests(TestCase):
    def test_openapi(self):
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        operation = app.openapi()["paths"]["/api/v1/commissions/report/pdf"]["get"]
        self.assertIn("application/pdf", operation["responses"]["200"]["content"])
        self.assertEqual(
            {p["name"] for p in operation["parameters"]},
            {"date_from", "date_to", "salesman_id"},
        )

    def test_pdf_returns_complete_read_only_report(self):
        db, report, company, salesman = Mock(), Mock(), {"name": "PTBiz"}, uuid4()

        def render(actual_report, actual_company):
            db.rollback.assert_called_once_with()
            self.assertIs(actual_report, report)
            self.assertEqual(actual_company, company)
            return b"%PDF-test"

        with (
            patch(f"{ENDPOINT}.get_commission_report", return_value=report) as read,
            patch(f"{ENDPOINT}.get_company_snapshot", return_value=company),
            patch(f"{ENDPOINT}.render_commission_pdf", side_effect=render),
        ):
            response = read_commission_pdf(db, START, END, salesman)
        read.assert_called_once_with(
            db,
            date_from=START,
            date_to=END,
            salesman_id=salesman,
            skip=0,
            limit=500,
        )
        self.assertEqual(response.body, b"%PDF-test")
        self.assertEqual(response.media_type, "application/pdf")
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")
        self.assertIn(str(salesman), response.headers["Content-Disposition"])
        db.commit.assert_not_called()

    def test_validation_failure(self):
        db = Mock()
        with (
            patch(f"{ENDPOINT}.get_commission_report", side_effect=ValueError()),
            patch(f"{ENDPOINT}.render_commission_pdf") as render,
            self.assertRaises(HTTPException) as error,
        ):
            read_commission_pdf(db, END, START)
        self.assertEqual(error.exception.status_code, 422)
        db.rollback.assert_called_once_with()
        render.assert_not_called()

    def test_pdf_unavailable(self):
        db = Mock()
        with (
            patch(f"{ENDPOINT}.get_commission_report"),
            patch(f"{ENDPOINT}.get_company_snapshot"),
            patch(f"{ENDPOINT}.render_commission_pdf", side_effect=PdfUnavailable()),
            self.assertRaises(HTTPException) as error,
        ):
            read_commission_pdf(db, START, END)
        self.assertEqual(error.exception.status_code, 503)
        db.rollback.assert_called_once_with()
