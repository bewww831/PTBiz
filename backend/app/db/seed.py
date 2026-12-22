from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.unit import Unit

DEFAULT_UNITS = [
    {
        "code": "PCS",
        "name_th": "ชิ้น",
        "name_en": "Piece",
    },
    {
        "code": "DOZEN",
        "name_th": "โหล",
        "name_en": "Dozen",
    },
    {
        "code": "BOX",
        "name_th": "กล่อง",
        "name_en": "Box",
    },
    {
        "code": "BUNDLE",
        "name_th": "มัด",
        "name_en": "Bundle",
    },
]


def seed_units(db: Session) -> None:
    for unit_data in DEFAULT_UNITS:
        statement = (
            insert(Unit)
            .values(**unit_data)
            .on_conflict_do_nothing(index_elements=["code"])
            .returning(Unit.code)
        )

        result = db.execute(statement).scalar_one_or_none()

        if result is None:
            print(f"Skipped existing unit: {unit_data['code']}")
        else:
            print(f"Created unit: {result}")


def main() -> None:
    print("Starting PTBiz database seeding...")

    with SessionLocal.begin() as db:
        seed_units(db)

    print("Database seeding completed successfully.")


if __name__ == "__main__":
    main()
