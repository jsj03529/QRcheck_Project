import os
os.environ["DATA_BACKEND"] = "memory"

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import service
from app.config import Settings
from app.main import create_app
from app.repo import Attendance, DuplicateAttendance, DuplicateDevice, MemoryRepo, SupabaseRepo
from app.tokens import session_token
from tests.test_admin import setup


def test_local_admin_qr_uses_phone_address_and_expires_next_week(monkeypatch):
    client, repo = setup(public_base_url="http://192.168.0.10:8000")
    data = client.get("/api/admin/qr").json()
    assert data["url"].startswith("http://192.168.0.10:8000/c?t=v1.")
    assert data["mobileReachable"] is True
    assert "qrSlot" not in data["session"]
    token = parse_qs(urlsplit(data["url"]).query)["t"][0]
    old = repo.get_session_for_date(datetime.fromisoformat(data["date"]).date())
    # 새 활동일에서도 옛 토큰을 재사용할 수 없어야 함. 화면과 POST 모두 검사.
    now = old.opens_at + timedelta(weeks=3, hours=1)
    new = repo.add_session(now.date(), now - timedelta(minutes=1), now + timedelta(hours=1), qr_slot=old.qr_slot)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    assert client.get("/c", params={"t": token}).status_code == 400
    assert client.post("/api/checkin", json={"token": token, "name": "김준혁"}).json()["status"] == "expired_qr"
    current = client.get("/api/admin/qr").json()
    assert current["session"]["id"] == new.id and current["url"] != data["url"]


def test_cache_and_qr_day_race_and_dev_alias():
    client, _ = setup()
    qr = client.get("/api/admin/qr")
    assert qr.headers["cache-control"] == "no-store"
    assert qr.json()["mobileReachable"] is False
    assert client.get("/api/admin/qr.svg?day=2000-01-01").status_code == 409
    assert client.get("/api/admin/qr.svg?session_id=99999").status_code == 409
    assert client.get("/dev/qr").status_code == 200
    remote, _ = setup(client_host="192.168.0.25")
    for path in ("/dev/qr", "/admin/qr.html", "/api/admin/qr", "/api/admin/qr.svg"):
        assert remote.get(path).status_code == 403
    token = parse_qs(urlsplit(qr.json()["url"]).query)["t"][0]
    assert remote.get("/c", params={"t": token}).status_code == 200


def test_token_rechecked_at_submit_after_close(monkeypatch):
    client, repo = setup()
    data = client.get("/api/admin/qr").json()
    token = parse_qs(urlsplit(data["url"]).query)["t"][0]
    assert client.get("/c", params={"t": token}).status_code == 200
    session = repo.sessions[datetime.fromisoformat(data["date"]).date()]
    monkeypatch.setattr(service, "utcnow", lambda: session.closes_at + timedelta(microseconds=1))
    assert client.post("/api/checkin", json={"token": token, "name": "김준혁"}).json()["status"] == "not_open"
    assert not repo.attendance


def test_same_device_parallel_checkin_is_atomic():
    barrier = Barrier(2)
    class RacingRepo(MemoryRepo):
        def find_present_by_device(self, session_id, device_id):
            result = super().find_present_by_device(session_id, device_id)
            barrier.wait(timeout=5)
            return result
    settings = Settings(qr_secret="test-secret")
    repo = RacingRepo(demo=False)
    now = datetime.now(timezone.utc)
    session = repo.add_session(service.local_today(settings, now), now - timedelta(hours=1), now + timedelta(hours=1))
    repo.add_member("회원하나", "1")
    repo.add_member("회원둘", "2")
    def submit(name):
        return service.check_in(repo, settings, token=session_token(settings.qr_secret, session.id, session.date),
                                name=name, phone_last4=None, device_id="same-device", now=now).status
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ["회원하나", "회원둘"]))
    assert sorted(results) == ["device_used", "ok"]
    assert len(repo.attendance) == 1


def test_supabase_rpc_adapter_passes_day_and_timezone():
    class FakeDB:
        def rpc(self, name, params):
            self.call = name, params
            return self
        def execute(self):
            return SimpleNamespace(data=[{"id": 10, "date": "2026-10-29", "title": "모임",
                "opens_at": "2026-10-29T09:00:00+00:00", "closes_at": "2026-10-29T13:00:00+00:00"}])
    repo = SupabaseRepo.__new__(SupabaseRepo)
    repo.db, repo.timezone = FakeDB(), "Asia/Seoul"
    day = datetime(2026, 10, 29).date()
    session = repo.get_session_for_date(day)
    assert session.id == 10 and session.date == day
    assert repo.db.call == ("ensure_attendance_session", {"p_date": "2026-10-29", "p_timezone": "Asia/Seoul"})


def test_database_duplicate_device_mapping_and_conditional_update():
    class DBError(Exception):
        code = "23505"
    with pytest.raises(DuplicateDevice):
        SupabaseRepo._raise_duplicate(DBError("attendance_present_device_unique"))
    class FakeDB:
        def table(self, table): return self
        def update(self, fields): return self
        def eq(self, column, value): return self
        def neq(self, column, value):
            assert (column, value) == ("status", "present")
            return self
        def execute(self): return SimpleNamespace(data=[])
    repo = SupabaseRepo.__new__(SupabaseRepo)
    repo.db = FakeDB()
    with pytest.raises(DuplicateAttendance):
        repo.mark_present(1, "device", datetime.now(timezone.utc))


def test_invalid_settings_fail_instead_of_silently_using_memory():
    with pytest.raises(ValueError):
        Settings(data_backend="supabsae")
    with pytest.raises(ValueError):
        Settings(data_backend="supabase")
    for url in ("javascript:alert(1)", "http://0.0.0.0:8000", "https://user:pass@example.com", "https://example.com?secret=x"):
        with pytest.raises(ValueError):
            Settings(public_base_url=url)


def test_database_error_response_does_not_expose_server_key():
    from postgrest.exceptions import APIError
    class FailingRepo(MemoryRepo):
        def get_session_for_date(self, day):
            raise APIError({"message": "sensitive-internal-setting", "code": "PGRST202", "details": "", "hint": ""})
    client = TestClient(create_app(Settings(), FailingRepo(demo=False)))
    response = client.post("/api/checkin", json={"token": "x", "name": "test"})
    assert response.status_code == 503
    assert "sensitive-internal-setting" not in response.text
