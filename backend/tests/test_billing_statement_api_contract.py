"""OpenAPI contract checks; no database requests are made."""

from unittest import TestCase

from fastapi import FastAPI

from app.api.v1.endpoints.billing_statements import router


class BillingStatementApiContractTests(TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        self.paths = app.openapi()["paths"]

    def test_all_operations_registered(self):
        base = "/api/v1/billing-statements"
        expected = {
            "": {"get", "post"},
            "/eligible-invoices": {"get"},
            "/preview": {"post"},
            "/{statement_id}": {"get", "put"},
            "/{statement_id}/preview": {"get"},
            "/{statement_id}/pdf": {"get"},
            "/{statement_id}/issue": {"post"},
            "/{statement_id}/cancel": {"post"},
            "/{statement_id}/payments": {"get", "post"},
            "/{statement_id}/payments/preview": {"post"},
        }
        for path, methods in expected.items():
            with self.subTest(path=path):
                self.assertEqual(set(self.paths[base + path]), methods)

    def test_eligible_invoice_query_contract(self):
        path = self.paths["/api/v1/billing-statements/eligible-invoices"]["get"]
        required = {p["name"] for p in path["parameters"] if p["required"]}
        self.assertEqual(
            required,
            {
                "customer_id",
                "period_start",
                "period_end",
                "billing_date",
            },
        )

    def test_statement_list_filters(self):
        path = self.paths["/api/v1/billing-statements"]["get"]
        names = {p["name"] for p in path["parameters"]}
        self.assertTrue(
            {
                "customer_id",
                "search",
                "date_from",
                "date_to",
                "status",
                "overdue_only",
                "skip",
                "limit",
            }.issubset(names)
        )

    def test_pdf_response_content_type(self):
        path = self.paths["/api/v1/billing-statements/{statement_id}/pdf"]
        content = path["get"]["responses"]["200"]["content"]
        self.assertIn("application/pdf", content)
