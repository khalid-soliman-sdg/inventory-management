"""
Tests for restocking API endpoints.
"""
from datetime import datetime, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def reset_submitted_orders():
    """Submitted orders are module-level state, so clear them to keep tests independent."""
    main.submitted_orders.clear()
    yield
    main.submitted_orders.clear()


class TestRestockingEndpoints:
    """Test suite for restocking-related endpoints."""

    def test_demand_forecasts_include_cost_and_lead_time(self, client):
        """Test that forecasts carry the fields restocking needs."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        for forecast in response.json():
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0

    def test_get_restocking_orders_empty(self, client):
        """Test that no orders exist before any are submitted."""
        response = client.get("/api/restocking/orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restocking_order(self, client):
        """Test submitting a valid order: totals and lead time come from server data."""
        # WDG-001: 12.50 x 10, lead 7 days. MTR-304: 420.00 x 2, lead 21 days.
        payload = {
            "budget": 1000,
            "items": [
                {"item_sku": "WDG-001", "quantity": 10},
                {"item_sku": "MTR-304", "quantity": 2},
            ],
        }
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["id"] == "RST-0001"
        assert order["status"] == "Submitted"
        assert abs(order["total_value"] - 965.00) < 0.01
        assert order["budget"] == 1000
        assert order["lead_time_days"] == 21
        assert len(order["items"]) == 2

        wdg = next(i for i in order["items"] if i["item_sku"] == "WDG-001")
        assert wdg["item_name"] == "Industrial Widget Type A"
        assert abs(wdg["line_total"] - 125.00) < 0.01

        submitted = datetime.fromisoformat(order["submitted_date"])
        expected = datetime.fromisoformat(order["expected_delivery"])
        assert expected - submitted == timedelta(days=21)

    def test_submitted_orders_listed_newest_first(self, client):
        """Test that submitted orders appear in the list, newest first."""
        for qty in (1, 2):
            client.post("/api/restocking/orders", json={"budget": 100, "items": [{"item_sku": "GSK-203", "quantity": qty}]})

        response = client.get("/api/restocking/orders")
        assert response.status_code == 200

        data = response.json()
        assert [o["id"] for o in data] == ["RST-0002", "RST-0001"]

    def test_create_order_unknown_sku(self, client):
        """Test that an unknown SKU returns 404 and stores nothing."""
        payload = {"budget": 1000, "items": [{"item_sku": "NOPE-999", "quantity": 1}]}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
        assert client.get("/api/restocking/orders").json() == []

    def test_create_order_over_budget(self, client):
        """Test that an order costing more than the budget is rejected."""
        payload = {"budget": 100, "items": [{"item_sku": "MTR-304", "quantity": 1}]}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 400
        assert "exceeds budget" in response.json()["detail"]
        assert client.get("/api/restocking/orders").json() == []

    @pytest.mark.parametrize("payload", [
        {"budget": 1000, "items": []},
        {"budget": 1000, "items": [{"item_sku": "WDG-001", "quantity": 0}]},
        {"budget": 1000, "items": [{"item_sku": "WDG-001", "quantity": -5}]},
        {"budget": -1, "items": [{"item_sku": "WDG-001", "quantity": 1}]},
    ])
    def test_create_order_invalid_input(self, client, payload):
        """Test that invalid payloads fail validation."""
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 422
