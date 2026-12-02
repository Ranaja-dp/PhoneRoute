
import os
import re
from urllib.parse import urlparse, parse_qs

os.environ.setdefault("ADMIN_USERNAME", "test-owner")
os.environ.setdefault("ADMIN_PASSWORD", "test-password-long-enough")
os.environ.setdefault("JWT_SECRET", "unit-test-secret-that-is-long-and-not-for-production")
os.environ.setdefault("PUBLIC_BASE_URL", "https://tracker.test")
os.environ["DATABASE_PATH"] = "/tmp/phoneroute-test.db"

try:
    os.remove(os.environ["DATABASE_PATH"])
except FileNotFoundError:
    pass

from fastapi.testclient import TestClient
from backend.app.main import app


def test_complete_delivery_lifecycle():
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        login = client.post("/api/auth/login", json={"username": "test-owner", "password": "test-password-long-enough"})
        assert login.status_code == 200
        owner = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {owner}"}

        created = client.post("/api/sessions", headers=headers, json={
            "name": "Test delivery", "destination_label": "Test destination",
            "destination_lat": 11.2588, "destination_lon": 75.7804, "arrival_radius_m": 120
        })
        assert created.status_code == 200
        data = created.json()
        assert "pairing_code" not in data
        invalid_destination = client.post("/api/sessions", headers=headers, json={"name":"invalid", "destination_lat":11.0})
        assert invalid_destination.status_code == 422

        installation_secret = "qa-installation-secret-" + ("x" * 40)
        enrollment = client.post("/api/device/enroll", json={
            "installation_secret": installation_secret, "device_name": "QA Android"
        })
        assert enrollment.status_code == 200
        assert enrollment.json()["status"] == "pending"

        pending = client.get("/api/device-enrollments/pending", headers=headers)
        assert pending.status_code == 200
        assert pending.json()[0]["device_name"] == "QA Android"

        assigned = client.post(f"/api/sessions/{data['id']}/assign-device", headers=headers, json={
            "enrollment_id": enrollment.json()["enrollment_id"]
        })
        assert assigned.status_code == 200
        assert assigned.json()["status"] == "assigned"

        approval = client.post("/api/device/enroll/status", json={
            "installation_secret": installation_secret
        })
        assert approval.status_code == 200
        assert approval.json()["status"] == "approved"
        assert approval.json()["session_id"] == data["id"]
        device_headers = {"Authorization": f"Bearer {approval.json()['device_token']}"}

        with client.websocket_connect(f"/ws/{data['id']}?token={owner}") as live:
            outside = client.post("/api/ingest", headers=device_headers, json={
                "latitude": 11.2600, "longitude": 75.7804, "accuracy": 6.4, "speed": 2.0, "bearing": 180, "battery": 83
            })
            assert outside.status_code == 200
            assert outside.json()["status"] == "active"
            event = live.receive_json()
            assert event["type"] == "position"
            assert event["position"]["battery"] == 83

        low_quality = client.post("/api/ingest", headers=device_headers, json={
            "latitude": 11.2588, "longitude": 75.7804, "accuracy": 600, "speed": 0, "bearing": 0, "battery": 82
        })
        assert low_quality.status_code == 200
        assert low_quality.json()["status"] == "active"

        arrived = client.post("/api/ingest", headers=device_headers, json={
            "latitude": 11.2588, "longitude": 75.7804, "accuracy": 4.0, "speed": 0, "bearing": 0, "battery": 82
        })
        assert arrived.status_code == 200
        assert arrived.json()["status"] == "arrived"

        session = client.get(f"/api/sessions/{data['id']}", headers=headers)
        assert session.status_code == 200
        assert session.json()["device_name"] == "QA Android"
        assert session.json()["status"] == "arrived"
        assert session.json()["last_position"]["battery"] == 82

        history = client.get(f"/api/sessions/{data['id']}/history", headers=headers)
        assert history.status_code == 200
        assert len(history.json()) == 3

        share_token = parse_qs(urlparse(data["share_url"]).query)["share"][0]
        public = client.get(f"/api/public/{share_token}")
        assert public.status_code == 200
        assert len(public.json()["history"]) == 3

        with client.websocket_connect(f"/ws/{data['id']}?token={share_token}") as shared_live:
            rotated = client.post(f"/api/sessions/{data['id']}/share-link", headers=headers)
            assert rotated.status_code == 200
            revoked_event = shared_live.receive_json()
            assert revoked_event["type"] == "share_revoked"
        new_share_token = parse_qs(urlparse(rotated.json()["share_url"]).query)["share"][0]
        assert client.get(f"/api/public/{share_token}").status_code == 404
        assert client.get(f"/api/public/{new_share_token}").status_code == 200

        end = client.post(f"/api/sessions/{data['id']}/end", headers=headers)
        assert end.status_code == 200
        blocked = client.post("/api/ingest", headers=device_headers, json={"latitude": 11.2588, "longitude": 75.7804})
        assert blocked.status_code == 409
        assert client.get(f"/api/public/{new_share_token}").status_code == 404

        # The same previously approved device can be assigned to a later delivery.
        next_delivery = client.post("/api/sessions", headers=headers, json={"name": "Next delivery"})
        assert next_delivery.status_code == 200
        available = client.get("/api/devices/available", headers=headers)
        assert available.status_code == 200
        saved_device = next(d for d in available.json() if d["device_name"] == "QA Android")
        reused = client.post(
            f"/api/sessions/{next_delivery.json()['id']}/assign-existing-device",
            headers=headers, json={"device_id": saved_device["id"]}
        )
        assert reused.status_code == 200
        resumed = client.post("/api/ingest", headers=device_headers, json={
            "latitude": 11.2600, "longitude": 75.7804, "accuracy": 5, "battery": 81
        })
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "active"

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]