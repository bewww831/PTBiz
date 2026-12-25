from collections import Counter
from datetime import date

import pytest
from sqlalchemy.engine import make_url

from scripts.demo_full_data import (
    DRAFT_INDICES,
    FULL_PAYMENT_INDICES,
    PART_PAYMENT_INDICES,
    RETURN_INDICES,
    month_end,
    order_specs,
)
from scripts.demo_full_seed import HEAD, KEEP_TABLES, RESET_TABLES, guard_url


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 11, 1), date(2026, 11, 30)),
        (date(2026, 12, 15), date(2026, 12, 31)),
        (date(2027, 2, 2), date(2027, 2, 28)),
        (date(2028, 2, 1), date(2028, 2, 29)),
        (date(2026, 12, 31), date(2026, 12, 31)),
    ],
)
def test_month_end(day, expected):
    assert month_end(day) == expected


@pytest.mark.parametrize(
    "today", [date(2026, 12, 24), date(2027, 1, 1), date(2028, 2, 29)]
)
def test_fixture_coverage_and_dates(today):
    rows = list(order_specs(today))
    assert len(rows) == 30
    assert Counter(row["owner"] for row in rows) == {0: 6, 1: 6, 2: 5, 3: 5, None: 8}
    assert len({row["customer"] for row in rows}) == 12
    assert len({row["order_date"].replace(day=1) for row in rows}) == 2
    assert all(row["order_date"] <= today for row in rows)
    assert all(row["due_date"] == month_end(row["order_date"]) for row in rows)
    assert len(DRAFT_INDICES) == 4
    activity = RETURN_INDICES | FULL_PAYMENT_INDICES | PART_PAYMENT_INDICES
    assert activity.isdisjoint(DRAFT_INDICES)
    assert len(RETURN_INDICES) == 4
    assert len(FULL_PAYMENT_INDICES | PART_PAYMENT_INDICES) == 9
    assert FULL_PAYMENT_INDICES.isdisjoint(PART_PAYMENT_INDICES)


def test_schema_policy():
    assert HEAD == "d912c0a55101"
    assert {"commission_entries", "commission_baselines"}.issubset(RESET_TABLES)
    assert not set(RESET_TABLES) & KEEP_TABLES
    assert {"units", "categories", "alembic_version"} == KEEP_TABLES


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://ptbiz@remote.example/ptbiz",
        "postgresql://ptbiz@localhost/production",
        "postgresql://ptbiz@localhost:15432/ptbiz",
        "sqlite:///ptbiz",
        "postgresql://ptbiz@localhost/ptbiz?host=remote.example",
    ],
)
def test_reject_unsafe_url(url):
    with pytest.raises(RuntimeError):
        guard_url(make_url(url))


def test_reject_production_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError):
        guard_url(make_url("postgresql://ptbiz@localhost/ptbiz"))
