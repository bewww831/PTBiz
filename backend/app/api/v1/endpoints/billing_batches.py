from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import DBSession
from app.schemas.billing_batch import (
    BatchConfirm,
    BatchDetail,
    BatchFilters,
    BatchPreview,
    BatchSummary,
    RunRead,
)
from app.services.billing_batch_confirmation import (
    confirm_batch,
    get_batch,
    get_run,
    list_batches,
)
from app.services.billing_batch_service import preview_batch

router = APIRouter(prefix="/billing-batches", tags=["billing-batches"])


@router.post("/preview", response_model=BatchPreview)
def preview_billing_batches(
    data: BatchFilters, db: DBSession, response: Response
) -> BatchPreview:
    """Preview current balances by salesman and customer without issuing documents.

    Omit selected_invoice_ids for all eligible invoices. Supply an explicit
    list to recalculate a reviewed selection. An empty list selects none.
    """
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return preview_batch(db, data)
    finally:
        db.rollback()


@router.post("/confirm", response_model=RunRead, status_code=201)
def confirm_billing_batches(data: BatchConfirm, db: DBSession, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return confirm_batch(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("", response_model=list[BatchSummary])
def read_billing_batches(
    db: DBSession,
    response: Response,
    salesman_id: UUID | None = None,
    direct_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(None, max_length=100),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=500),
):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        if salesman_id is not None and direct_only:
            raise HTTPException(status_code=422, detail="Choose one owner filter")
        return list_batches(
            db,
            salesman_id=salesman_id,
            direct_only=direct_only,
            date_from=date_from,
            date_to=date_to,
            search=search,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        db.rollback()


@router.get("/runs/{run_id}", response_model=RunRead)
def read_billing_run(run_id: UUID, db: DBSession, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return get_run(db, run_id)
    finally:
        db.rollback()


@router.get("/{batch_id}", response_model=BatchDetail)
def read_billing_batch(batch_id: UUID, db: DBSession, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return get_batch(db, batch_id)
    finally:
        db.rollback()


@router.get(
    "/{batch_id}/collection-pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def read_batch_collection_pdf(batch_id: UUID, db: DBSession):
    from app.services.batch_collection_pdf import (
        prepare_collection_package,
        render_collection_package,
    )
    from app.services.invoice_pdf import PdfUnavailable

    try:
        try:
            batch = get_batch(db, batch_id)
            documents = prepare_collection_package(db, batch)
        finally:
            db.rollback()
        pdf = render_collection_package(documents)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (PdfUnavailable, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Collection PDF unavailable. Check fonts, pypdf and Chromium.",
        ) from exc
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'inline; filename="collection-{batch_id}.pdf"',
        },
    )
