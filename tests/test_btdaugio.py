import copy
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import btdaugio
from btdaugio import BaseResponse, CreateFlight, app, create_response


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_db():
    """Restore the in-memory database before and after each test.

    ``flights_db`` is module-level mutable state shared across requests,
    so it must be reset to keep tests isolated and deterministic.
    """
    original = copy.deepcopy(btdaugio.flights_db)
    btdaugio.flights_db[:] = copy.deepcopy(original)
    yield
    btdaugio.flights_db[:] = original


class DummyURL:
    def __init__(self, path):
        self.path = path


class DummyRequest:
    def __init__(self, path):
        self.url = DummyURL(path)


class TestCreateResponse:
    def test_builds_full_response(self):
        req = DummyRequest("/flights")
        resp = create_response(req, 200, "ok", data={"a": 1}, error=None)

        assert isinstance(resp, BaseResponse)
        assert resp.statusCode == 200
        assert resp.message == "ok"
        assert resp.data == {"a": 1}
        assert resp.error is None
        assert resp.path == "/flights"
        # timestamp must be a valid ISO-8601 string
        datetime.fromisoformat(resp.timestamp)

    def test_defaults_data_and_error_to_none(self):
        req = DummyRequest("/x")
        resp = create_response(req, 500, "err")
        assert resp.data is None
        assert resp.error is None
        assert resp.path == "/x"


class TestGetFlights:
    def test_returns_all_flights(self, client):
        res = client.get("/flights")
        assert res.status_code == 200
        body = res.json()
        assert body["statusCode"] == 200
        assert body["message"] == "Lấy danh sách chuyến bay thành công!"
        assert body["path"] == "/flights"
        assert len(body["data"]) == len(btdaugio.flights_db)
        assert body["error"] is None

    def test_filter_by_status_matches(self, client):
        res = client.get("/flights", params={"status_filter": "scheduled"})
        assert res.status_code == 200
        data = res.json()["data"]
        assert len(data) == 2
        assert all(f["status"] == "scheduled" for f in data)

    def test_filter_by_status_no_match(self, client):
        res = client.get("/flights", params={"status_filter": "cancelled"})
        assert res.status_code == 200
        assert res.json()["data"] == []

    def test_empty_filter_returns_all(self, client):
        res = client.get("/flights", params={"status_filter": ""})
        assert res.status_code == 200
        assert len(res.json()["data"]) == len(btdaugio.flights_db)


class TestCreateFlight:
    def test_creates_flight_successfully(self, client):
        payload = {
            "flight_number": "VN-999",
            "destination": "Hanoi",
            "available_seats": 100,
        }
        before = len(btdaugio.flights_db)
        res = client.post("/flights", json=payload)

        assert res.status_code == 201
        body = res.json()
        assert body["statusCode"] == 201
        assert body["message"] == "Khởi tạo chuyến bay mới thành công!"
        created = body["data"]
        assert created["flight_number"] == "VN-999"
        assert created["destination"] == "Hanoi"
        assert created["available_seats"] == 100
        assert created["status"] == "scheduled"
        assert created["id"] == before + 1
        datetime.fromisoformat(created["created_at"])
        assert len(btdaugio.flights_db) == before + 1

    def test_duplicate_flight_number_conflict(self, client):
        payload = {
            "flight_number": "VN-213",
            "destination": "Da Nang",
            "available_seats": 10,
        }
        res = client.post("/flights", json=payload)
        assert res.status_code == 400
        detail = res.json()["detail"]
        assert detail["statusCode"] == 400
        assert detail["error"].startswith("ERR-AIR-01")

    @pytest.mark.parametrize(
        "payload",
        [
            {"flight_number": "VN1", "destination": "X", "available_seats": 5},  # too short
            {"flight_number": "VN-1234567890", "destination": "X", "available_seats": 5},  # too long
            {"flight_number": "VN-500", "destination": "", "available_seats": 5},  # empty dest
            {"flight_number": "VN-500", "destination": "X", "available_seats": 0},  # seats < 1
            {"destination": "X", "available_seats": 5},  # missing flight_number
        ],
    )
    def test_validation_errors(self, client, payload):
        res = client.post("/flights", json=payload)
        assert res.status_code == 422

    def test_created_flight_is_retrievable(self, client):
        payload = {
            "flight_number": "QH-777",
            "destination": "Hue",
            "available_seats": 30,
        }
        client.post("/flights", json=payload)
        res = client.get("/flights")
        numbers = [f["flight_number"] for f in res.json()["data"]]
        assert "QH-777" in numbers


class TestModels:
    def test_create_flight_model_valid(self):
        model = CreateFlight(flight_number="VN-213", destination="X", available_seats=1)
        assert model.available_seats == 1

    def test_create_flight_model_invalid_seats(self):
        with pytest.raises(Exception):
            CreateFlight(flight_number="VN-213", destination="X", available_seats=0)
