"""
Tests for reports API endpoints (quarterly and monthly-trends).
"""
import pytest

FILTER_CASES = [
    "warehouse=Tokyo",
    "category=Sensors",
    "status=Delivered",
    "month=2025-03",
    "month=Q2-2025",
    "warehouse=London&category=Circuit Boards&status=Shipped",
]


class TestReportsEndpoints:
    """Test suite for /api/reports endpoints."""

    def test_get_quarterly_reports(self, client):
        """Test quarterly report structure and quarter keys."""
        response = client.get("/api/reports/quarterly")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0
        for q in data:
            assert q["quarter"] in {"Q1-2025", "Q2-2025", "Q3-2025", "Q4-2025"}
            assert isinstance(q["total_orders"], int)
            assert isinstance(q["total_revenue"], (int, float))
            assert 0 <= q["fulfillment_rate"] <= 100

    def test_get_monthly_trends(self, client):
        """Test monthly trends structure and ordering."""
        response = client.get("/api/reports/monthly-trends")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        months = [m["month"] for m in data]
        assert months == sorted(months)
        for m in data:
            assert len(m["month"]) == 7  # YYYY-MM
            assert isinstance(m["order_count"], int)

    @pytest.mark.parametrize("query", FILTER_CASES)
    def test_reports_filters_match_orders(self, client, query):
        """Both report endpoints must aggregate exactly the orders /api/orders returns for the same filters."""
        orders = client.get(f"/api/orders?{query}").json()
        expected_count = len(orders)
        expected_revenue = sum(o["total_value"] for o in orders)

        quarterly = client.get(f"/api/reports/quarterly?{query}").json()
        monthly = client.get(f"/api/reports/monthly-trends?{query}").json()

        assert sum(q["total_orders"] for q in quarterly) == expected_count
        assert sum(m["order_count"] for m in monthly) == expected_count
        assert abs(sum(q["total_revenue"] for q in quarterly) - expected_revenue) < 0.01
        assert abs(sum(m["revenue"] for m in monthly) - expected_revenue) < 0.01

    def test_reports_month_filter_limits_to_month(self, client):
        """A month filter yields one month and its quarter only."""
        monthly = client.get("/api/reports/monthly-trends?month=2025-03").json()
        assert [m["month"] for m in monthly] == ["2025-03"]

        quarterly = client.get("/api/reports/quarterly?month=2025-03").json()
        assert [q["quarter"] for q in quarterly] == ["Q1-2025"]

    def test_reports_all_filter_equals_unfiltered(self, client):
        """'all' values must behave like no filter."""
        query = "warehouse=all&category=all&status=all&month=all"
        for path in ("/api/reports/quarterly", "/api/reports/monthly-trends"):
            assert client.get(f"{path}?{query}").json() == client.get(path).json()

    def test_reports_unknown_warehouse_returns_empty(self, client):
        """A filter with no matches returns an empty list, not an error."""
        for path in ("/api/reports/quarterly", "/api/reports/monthly-trends"):
            response = client.get(f"{path}?warehouse=Nowhere")
            assert response.status_code == 200
            assert response.json() == []
