"""Fictional PTBiz demo fixtures. No real customer identification data."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal


@dataclass(frozen=True)
class Product:
    name: str
    piece: int
    dozen: int
    box: int
    dozens_per_box: int
    boxes_per_bundle: int


PRODUCTS = (
    Product("ถาดพลาสติกเบอร์ 1", 10, 100, 1150, 12, 2),
    Product("ถาดพลาสติกเบอร์ 2", 15, 160, 1850, 12, 4),
    Product("ถาดพลาสติกเบอร์ 3", 20, 220, 1250, 6, 2),
    Product("ถาดสีทอง", 25, 280, 2400, 9, 4),
    Product("ถาดสีเงิน", 25, 280, 2400, 9, 2),
    Product("กล่องพลาสติกเล็ก", 8, 85, 950, 12, 4),
    Product("กล่องพลาสติกใหญ่", 18, 190, 2150, 12, 2),
    Product("ถาดขนมสี่เหลี่ยม", 12, 130, 1450, 12, 4),
    Product("ถาดขนมทรงกลม", 14, 150, 1300, 9, 2),
    Product("ถาดพลาสติกใส", 6, 65, 720, 12, 4),
)
SERVICES = (
    ("บริการชุบสีทอง", Decimal("8.50")),
    ("บริการชุบสีเงิน", Decimal("7.25")),
    ("บริการเคลือบสีตามสั่ง", Decimal("12.00")),
)
CUSTOMERS = (
    ("เชียงใหม่พลาสติก", "เชียงใหม่", 30),
    ("ล้านนาบรรจุภัณฑ์", "ลำปาง", 30),
    ("หาดใหญ่แพ็คเกจจิ้ง", "สงขลา", 45),
    ("ภูเก็ตพลาสติก", "ภูเก็ต", 30),
    ("รุ่งเรืองการค้า", "นครปฐม", 15),
    ("สมบูรณ์พลาสติก", "สมุทรสาคร", 30),
    ("โคราชบรรจุภัณฑ์", "นครราชสีมา", 45),
    ("อุดรการค้า", "อุดรธานี", 30),
    ("กรุงเทพแพ็ค", "กรุงเทพมหานคร", 0),
    ("เจริญทรัพย์พลาสติก", "กรุงเทพมหานคร", 15),
    ("บางบอนบรรจุภัณฑ์", "กรุงเทพมหานคร", 30),
    ("สยามพลาสติก", "สมุทรปราการ", 0),
)
SALESMEN = (
    ("สมชาย", "ภาคเหนือ", Decimal(3)),
    ("วิชัย", "ภาคใต้", Decimal(3)),
    ("ธนากร", "ภาคกลาง", Decimal("2.5")),
    ("สุรชัย", "ภาคอีสาน", Decimal("3.5")),
)
# Assigned evenly across the two months. None means company direct.
OWNERS = (
    0,
    1,
    2,
    3,
    None,
    0,
    1,
    2,
    3,
    None,
    0,
    1,
    None,
    2,
    None,
    3,
    0,
    1,
    2,
    3,
    None,
    0,
    1,
    None,
    2,
    3,
    0,
    1,
    None,
    None,
)


DRAFT_INDICES = frozenset({10, 14, 25, 29})
RETURN_INDICES = frozenset({1, 7, 16, 22})
FULL_PAYMENT_INDICES = frozenset({0, 4, 15, 19})
PART_PAYMENT_INDICES = frozenset({2, 8, 17, 23, 27})


def bangkok_today() -> date:
    return datetime.now(timezone(timedelta(hours=7))).date()


def month_end(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def order_specs(as_of: date):
    """Two months, without future orders, even on the first day of a month."""
    current = as_of.replace(day=1)
    previous = current - timedelta(days=1)
    for i, owner in enumerate(OWNERS):
        period = previous if i < 15 else as_of
        day = 1 + ((i % 15) * (period.day - 1) // 14)
        order_date = period.replace(day=day)
        # Every customer has orders; direct and cross-owner cases are intentional.
        customer = (2 * owner + i % 2) if owner is not None else (8 + i % 4)
        if i in (4, 14):
            customer = 0  # same customer has direct and northern sales
        if i == 28:
            customer = 10
        if i == 21:
            customer = 2  # northern salesman sells to southern customer
        first = i % 10
        second = (i + 3) % 10
        lines = [
            (first, ("PCS", "DOZEN", "BOX", "BUNDLE")[i % 4], 2 + i % 6),
            (second, "DOZEN" if i % 2 else "PCS", 3 + i % 7),
        ]
        if i % 3 == 0:
            lines.append((10 + i % 3, "PCS", 20 + i))
        if i % 5 == 0:
            lines.append((10 + (i + 1) % 3, "PCS", 40))
        discount = (
            ("percentage", Decimal(5))
            if i % 4 == 0
            else (("amount", Decimal(25)) if i % 4 == 1 else ("none", Decimal(0)))
        )
        yield {
            "owner": owner,
            "customer": customer,
            "index": i,
            "order_date": order_date,
            "due_date": month_end(order_date),
            "lines": lines,
            "discount_type": discount[0],
            "discount_value": discount[1],
            "vat_enabled": i % 3 == 1,
            "vat_rate": Decimal(7) if i % 3 == 1 else Decimal(0),
        }
