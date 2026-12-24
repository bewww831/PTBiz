from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.billing_batch import BillingBatch, BillingRun
from app.services.billing_batch_confirmation import list_batches


def test_history_filters_and_pagination():
    engine = create_engine("sqlite://")
    BillingRun.__table__.create(engine)
    BillingBatch.__table__.create(engine)
    rep = uuid4()
    try:
        with Session(engine) as db:
            for index in range(25):
                day = date(2026, 12 if index >= 3 else 11, index + 1)
                run = BillingRun(
                    request_id=uuid4(),
                    preview_token="a" * 64,
                    scope="company",
                    period_start=day,
                    period_end=day,
                    billing_date=day,
                    include_older=True,
                    confirmed_at=datetime(2026, 12, 27, tzinfo=UTC),
                )
                db.add(run)
                db.flush()
                db.add(
                    BillingBatch(
                        run_id=run.id,
                        batch_number=f"BATCH-{index:02}",
                        salesman_id=rep if index % 2 else None,
                        salesman_snapshot={"name": "Rep"} if index % 2 else None,
                        total_amount=100,
                        customer_count=1,
                        invoice_count=1,
                    )
                )
            db.commit()
            page = list_batches(db)
            assert len(page) == 20
            assert page[0].batch_number == "BATCH-24"
            second = list_batches(db, skip=20)
            assert len(second) == 5
            assert not {r.id for r in page} & {r.id for r in second}
            result = list_batches(
                db,
                date_from=date(2026, 11, 1),
                date_to=date(2026, 11, 3),
                direct_only=True,
            )
            assert [r.batch_number for r in result] == ["BATCH-02", "BATCH-00"]
            assert [
                r.batch_number
                for r in list_batches(
                    db,
                    salesman_id=rep,
                    search="batch-01",
                )
            ] == ["BATCH-01"]
            assert not list_batches(db, search="%")
            with pytest.raises(ValueError):
                list_batches(db, salesman_id=rep, direct_only=True)
            with pytest.raises(ValueError):
                list_batches(db, date_from=date(2026, 12, 1), date_to=date(2026, 11, 1))
    finally:
        engine.dispose()


def test_endpoint_forwards_history_filters():
    from unittest.mock import Mock, patch

    from fastapi import HTTPException, Response

    from app.api.v1.endpoints.billing_batches import read_billing_batches

    db, response = Mock(), Response()
    day = date(2026, 12, 1)
    with patch(
        "app.api.v1.endpoints.billing_batches.list_batches", return_value=[]
    ) as service:
        assert (
            read_billing_batches(
                db,
                response,
                date_from=day,
                date_to=day,
                search="BATCH",
                skip=20,
                limit=20,
                direct_only=True,
            )
            == []
        )
        service.assert_called_once_with(
            db,
            salesman_id=None,
            direct_only=True,
            date_from=day,
            date_to=day,
            search="BATCH",
            skip=20,
            limit=20,
        )
    assert response.headers["Cache-Control"] == "private, no-store"
    db.rollback.assert_called_once()
    with (
        patch(
            "app.api.v1.endpoints.billing_batches.list_batches",
            side_effect=ValueError("bad range"),
        ),
        pytest.raises(HTTPException) as error,
    ):
        read_billing_batches(db, Response(), search=None, skip=0, limit=20)
    assert error.value.status_code == 422
