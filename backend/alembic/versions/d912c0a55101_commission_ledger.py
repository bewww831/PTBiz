"""Create immutable sales commission ledger and explicit legacy baselines."""

import sqlalchemy as sa

from alembic import op

revision = "d912c0a55101"
down_revision = "b97d41a0c352"
branch_labels = None
depends_on = None

# Invoice and return creation are already transactional. Database triggers put
# commission events in those exact transactions, including future writers.
EVENT_FUNCTION = """
CREATE FUNCTION ptbiz_commission_event(
    p_invoice uuid, p_key text, p_type text, p_date date, p_delta numeric
) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    inv invoices%ROWTYPE;
    prior numeric;
    prior_commission numeric;
    target numeric;
    original_rate numeric;
BEGIN
    SELECT * INTO STRICT inv FROM invoices WHERE id = p_invoice FOR UPDATE;
    IF inv.salesman_id IS NULL THEN RETURN; END IF;
    IF EXISTS (SELECT 1 FROM commission_entries WHERE event_key = p_key) THEN
        RAISE EXCEPTION 'Duplicate commission event: %', p_key;
    END IF;
    SELECT COALESCE(sum(net_delta),0), COALESCE(sum(commission_delta),0),
      COALESCE(min(rate), inv.commission_rate)
      INTO prior, prior_commission, original_rate FROM commission_entries
      WHERE invoice_id = p_invoice;
    target := prior + p_delta;
    IF target < 0 OR target > inv.total_amount - inv.tax_amount
        OR original_rate IS NULL OR original_rate < 0 OR original_rate > 100 THEN
        RAISE EXCEPTION 'Invalid commission balance for invoice %', p_invoice;
    END IF;
    INSERT INTO commission_entries(event_key, invoice_id, event_type, event_date,
        net_delta, commission_delta, rate)
    VALUES (p_key, p_invoice, p_type, p_date, p_delta,
        round(target * original_rate / 100, 2) - prior_commission,
        original_rate);
END;
$$
"""

INVOICE_FUNCTION = """
CREATE FUNCTION ptbiz_commission_invoice_trigger()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE prior numeric;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status = 'issued' THEN
            PERFORM ptbiz_commission_event(NEW.id, 'sale:' || NEW.id, 'sale',
                NEW.invoice_date, NEW.total_amount - NEW.tax_amount);
        END IF;
    ELSIF OLD.status IS DISTINCT FROM NEW.status THEN
        IF OLD.status = 'issued' AND NEW.status = 'cancelled' THEN
            SELECT COALESCE(sum(net_delta),0) INTO prior
              FROM commission_entries WHERE invoice_id = NEW.id;
            PERFORM ptbiz_commission_event(NEW.id, 'cancel:' || NEW.id,
                'invoice_cancel',
                (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Bangkok')::date, -prior);
        ELSE
            RAISE EXCEPTION 'Unsupported invoice state transition for commission';
        END IF;
    END IF;
    RETURN NEW;
END;
$$
"""

RETURN_FUNCTION = """
CREATE FUNCTION ptbiz_commission_return_trigger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status = 'issued' THEN
            PERFORM ptbiz_commission_event(NEW.invoice_id, 'return:' || NEW.id,
                'return', NEW.return_date, -(NEW.total_amount - NEW.tax_amount));
        END IF;
    ELSIF OLD.status IS DISTINCT FROM NEW.status THEN
        IF OLD.status = 'issued' AND NEW.status = 'cancelled' THEN
            PERFORM ptbiz_commission_event(NEW.invoice_id, 'return_cancel:' || NEW.id,
                'return_cancel', (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Bangkok')::date,
                NEW.total_amount - NEW.tax_amount);
        ELSE
            RAISE EXCEPTION 'Unsupported return state transition for commission';
        END IF;
    END IF;
    RETURN NEW;
END;
$$
"""


def upgrade():
    # Hold both source tables while recording the opening position; no writer
    # can slip between the baseline snapshot and trigger installation.
    op.execute("LOCK TABLE invoices, sales_returns IN SHARE ROW EXCLUSIVE MODE")
    op.create_table(
        "commission_entries",
        sa.Column("event_key", sa.String(100), primary_key=True),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("invoices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(24), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("net_delta", sa.Numeric(20, 2), nullable=False),
        sa.Column("commission_delta", sa.Numeric(20, 2), nullable=False),
        sa.Column("rate", sa.Numeric(7, 4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "event_type IN ('sale','legacy','return','return_cancel','invoice_cancel')",
            name="ck_commission_event_type",
        ),
        sa.CheckConstraint("rate >= 0 AND rate <= 100", name="ck_commission_rate"),
    )
    op.create_index(
        "ix_commission_entries_invoice_id", "commission_entries", ["invoice_id"]
    )
    op.create_index(
        "ix_commission_entries_event_date", "commission_entries", ["event_date"]
    )
    op.create_table(
        "commission_baselines",
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("invoices.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("decision", sa.String(20), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(decision IS NULL AND reviewed_at IS NULL) OR "
            "(decision IS NOT NULL AND decision IN ('include','already_accounted') "
            "AND reviewed_at IS NOT NULL)",
            name="ck_commission_baseline_review",
        ),
    )
    op.execute("""
        CREATE FUNCTION ptbiz_commission_immutable()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Commission entries are permanent';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER ptbiz_commission_immutable
        BEFORE UPDATE OR DELETE ON commission_entries
        FOR EACH ROW EXECUTE FUNCTION ptbiz_commission_immutable()
    """)
    op.execute(EVENT_FUNCTION)
    op.execute(INVOICE_FUNCTION)
    op.execute(RETURN_FUNCTION)
    op.execute("""
        INSERT INTO commission_baselines(invoice_id)
        SELECT id FROM invoices WHERE status = 'issued' AND salesman_id IS NOT NULL
    """)
    op.execute("""
        SELECT ptbiz_commission_event(i.id, 'legacy:' || i.id, 'legacy',
            (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Bangkok')::date,
            i.total_amount - i.tax_amount - COALESCE(r.net, 0))
        FROM invoices i JOIN commission_baselines b ON b.invoice_id = i.id
        LEFT JOIN (
            SELECT invoice_id, sum(total_amount - tax_amount) AS net
            FROM sales_returns WHERE status = 'issued' GROUP BY invoice_id
        ) r ON r.invoice_id = i.id
    """)
    op.execute("""
        CREATE TRIGGER ptbiz_commission_invoice AFTER INSERT OR UPDATE OF status
        ON invoices FOR EACH ROW EXECUTE FUNCTION ptbiz_commission_invoice_trigger()
    """)
    op.execute("""
        CREATE TRIGGER ptbiz_commission_return AFTER INSERT OR UPDATE OF status
        ON sales_returns FOR EACH ROW EXECUTE FUNCTION ptbiz_commission_return_trigger()
    """)


def downgrade():
    raise RuntimeError(
        "Refusing to destroy permanent commission history. "
        "Restore a verified pre-upgrade backup instead."
    )
