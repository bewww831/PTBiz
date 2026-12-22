from decimal import Decimal
from uuid import uuid4

import pytest

BASE_URL = "/api/v1"


@pytest.fixture
def unit_ids(api_client):
    response = api_client.get(f"{BASE_URL}/units")

    assert response.status_code == 200

    return {unit["code"]: unit["id"] for unit in response.json()}


def make_code(prefix="TEST"):
    return f"{prefix}-{uuid4().hex[:12].upper()}"


def make_product(unit_ids):
    return {
        "code": make_code("PRD"),
        "name": "ถาดพลาสติกทดสอบ",
        "item_type": "product",
        "description": "Automated integration test",
        "units": [
            {
                "unit_id": unit_ids["PCS"],
                "packaging_code": "PCS",
                "quantity_per_parent": 1,
                "selling_price": "10.00",
                "is_sellable": True,
            },
            {
                "unit_id": unit_ids["DOZEN"],
                "packaging_code": "DOZEN",
                "parent_packaging_code": "PCS",
                "quantity_per_parent": 12,
                "selling_price": "100.00",
                "is_sellable": True,
            },
            {
                "unit_id": unit_ids["BOX"],
                "packaging_code": "BOX-6",
                "parent_packaging_code": "DOZEN",
                "quantity_per_parent": 6,
                "selling_price": "550.00",
                "is_sellable": True,
            },
            {
                "unit_id": unit_ids["BUNDLE"],
                "packaging_code": "BUNDLE-4",
                "parent_packaging_code": "BOX-6",
                "quantity_per_parent": 4,
                "selling_price": "2000.00",
                "is_sellable": True,
            },
        ],
    }


@pytest.fixture
def created_product(api_client, unit_ids):
    response = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=make_product(unit_ids),
    )

    assert response.status_code == 201, response.text

    return response.json()


def test_list_seeded_units(api_client):
    response = api_client.get(f"{BASE_URL}/units")

    assert response.status_code == 200

    codes = {unit["code"] for unit in response.json()}

    assert {"PCS", "DOZEN", "BOX", "BUNDLE"} <= codes


def test_create_category(api_client):
    name = make_code("CATEGORY")

    response = api_client.post(
        f"{BASE_URL}/categories",
        json={"name": name},
    )

    assert response.status_code == 201
    assert response.json()["name"] == name


def test_duplicate_category_rejected(api_client):
    payload = {"name": make_code("CATEGORY")}

    first = api_client.post(
        f"{BASE_URL}/categories",
        json=payload,
    )

    second = api_client.post(
        f"{BASE_URL}/categories",
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_create_custom_unit(api_client):
    payload = {
        "code": make_code("UNIT"),
        "name_th": "แพ็ค",
        "name_en": "Pack",
    }

    response = api_client.post(
        f"{BASE_URL}/units",
        json=payload,
    )

    assert response.status_code == 201
    assert response.json()["name_th"] == "แพ็ค"


def test_create_complete_product(created_product):
    assert created_product["item_type"] == "product"
    assert len(created_product["units"]) == 4


def test_thai_product_name(created_product):
    assert created_product["name"] == "ถาดพลาสติกทดสอบ"


def test_packaging_base_quantities(created_product):
    quantities = {
        unit["packaging_code"]: unit["base_quantity"]
        for unit in created_product["units"]
    }

    assert quantities == {
        "PCS": 1,
        "DOZEN": 12,
        "BOX-6": 72,
        "BUNDLE-4": 288,
    }


def test_independent_packaging_prices(created_product):
    prices = {
        unit["packaging_code"]: Decimal(str(unit["selling_price"]))
        for unit in created_product["units"]
    }

    assert prices["PCS"] == Decimal("10.00")
    assert prices["DOZEN"] == Decimal("100.00")
    assert prices["PCS"] * 12 == Decimal("120.00")


def test_create_product_out_of_order(api_client, unit_ids):
    payload = make_product(unit_ids)

    payload["units"].reverse()

    response = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=payload,
    )

    assert response.status_code == 201

    quantities = {
        unit["packaging_code"]: unit["base_quantity"]
        for unit in response.json()["units"]
    }

    assert quantities["BUNDLE-4"] == 288


def test_get_product(api_client, created_product):
    item_id = created_product["id"]

    response = api_client.get(f"{BASE_URL}/catalog-items/{item_id}")

    assert response.status_code == 200
    assert response.json()["id"] == item_id
    assert len(response.json()["units"]) == 4


def test_search_product(api_client, created_product):
    response = api_client.get(
        f"{BASE_URL}/catalog-items",
        params={"search": created_product["code"]},
    )

    assert response.status_code == 200

    items = response.json()

    assert len(items) == 1
    assert items[0]["id"] == created_product["id"]


def test_update_product(api_client, created_product):
    item_id = created_product["id"]

    response = api_client.patch(
        f"{BASE_URL}/catalog-items/{item_id}",
        json={"name": "Updated Plastic Tray"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Plastic Tray"


def test_duplicate_product_code_rejected(
    api_client,
    unit_ids,
):
    payload = make_product(unit_ids)

    first = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=payload,
    )

    second = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_packaging_recalculation(
    api_client,
    created_product,
):
    item_id = created_product["id"]

    box = next(
        unit for unit in created_product["units"] if unit["packaging_code"] == "BOX-6"
    )

    box_id = box["id"]

    response = api_client.patch(
        f"{BASE_URL}/catalog-items/{item_id}/units/{box_id}",
        json={
            "packaging_code": "BOX-9",
            "quantity_per_parent": 9,
        },
    )

    assert response.status_code == 200
    assert response.json()["base_quantity"] == 108

    response = api_client.get(f"{BASE_URL}/catalog-items/{item_id}")

    units = {unit["packaging_code"]: unit for unit in response.json()["units"]}

    assert units["BOX-9"]["base_quantity"] == 108
    assert units["BUNDLE-4"]["base_quantity"] == 432

    assert Decimal(str(units["BOX-9"]["selling_price"])) == Decimal("550.00")

    assert Decimal(str(units["BUNDLE-4"]["selling_price"])) == Decimal("2000.00")


def test_create_service_without_price(
    api_client,
    unit_ids,
):
    payload = {
        "code": make_code("SVC"),
        "name": "บริการชุบสีทอง",
        "item_type": "service",
        "units": [
            {
                "unit_id": unit_ids["PCS"],
                "packaging_code": "PCS",
                "selling_price": None,
                "is_sellable": True,
            }
        ],
    }

    response = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=payload,
    )

    assert response.status_code == 201
    assert response.json()["item_type"] == "service"
    assert response.json()["units"][0]["selling_price"] is None


def test_product_filter(api_client, created_product):
    response = api_client.get(
        f"{BASE_URL}/catalog-items",
        params={"item_type": "product"},
    )

    assert response.status_code == 200

    items = response.json()

    assert any(item["id"] == created_product["id"] for item in items)

    assert all(item["item_type"] == "product" for item in items)


def test_deactivate_product(api_client, created_product):
    item_id = created_product["id"]

    response = api_client.patch(
        f"{BASE_URL}/catalog-items/{item_id}",
        json={"is_active": False},
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    response = api_client.get(
        f"{BASE_URL}/catalog-items",
        params={"search": created_product["code"]},
    )

    assert response.json() == []

    response = api_client.get(
        f"{BASE_URL}/catalog-items",
        params={
            "search": created_product["code"],
            "include_inactive": True,
        },
    )

    assert len(response.json()) == 1


def test_nonexistent_product(api_client):
    response = api_client.get(f"{BASE_URL}/catalog-items/{uuid4()}")

    assert response.status_code == 404


def test_atomic_creation_rollback(
    api_client,
    unit_ids,
):
    payload = make_product(unit_ids)

    # Invalid database unit after valid packaging.
    payload["units"][3]["unit_id"] = str(uuid4())

    response = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=payload,
    )

    assert response.status_code == 422

    response = api_client.get(
        f"{BASE_URL}/catalog-items",
        params={
            "search": payload["code"],
            "include_inactive": True,
        },
    )

    assert response.status_code == 200
    assert response.json() == []


def test_circular_packaging_rollback(
    api_client,
    unit_ids,
):
    payload = make_product(unit_ids)

    payload["units"][2]["parent_packaging_code"] = "BUNDLE-4"

    response = api_client.post(
        f"{BASE_URL}/catalog-items",
        json=payload,
    )

    assert response.status_code == 422

    response = api_client.get(
        f"{BASE_URL}/catalog-items",
        params={"search": payload["code"]},
    )

    assert response.json() == []
