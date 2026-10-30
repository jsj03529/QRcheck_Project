import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.repo import MemoryRepo
from app.tokens import session_token


def test_vercel_disables_local_admin_and_address_detection_even_with_dev_env(monkeypatch):
    for key, value in {
        'VERCEL': '1', 'DATA_BACKEND': 'supabase', 'DEV_MODE': 'true', 'AUTO_LOCAL_ADDRESS': 'true',
        'SUPABASE_URL': 'https://example.supabase.co', 'SUPABASE_SECRET_KEY': 'server-only-test-key',
        'QR_SECRET': 'x' * 64, 'PUBLIC_BASE_URL': 'https://qrcheck.example',
    }.items():
        monkeypatch.setenv(key, value)
    settings = Settings.from_env()
    assert settings.dev_mode is False and settings.auto_local_address is False
    assert settings.data_backend == 'supabase'
    client = TestClient(create_app(settings, MemoryRepo()), base_url='https://qrcheck.example', client=('127.0.0.1', 1234))
    for path in ['/admin/', '/admin/qr.html', '/api/admin/attendance?date=2026-10-30', '/api/admin/qr', '/api/admin/session-time']:
        assert client.get(path).status_code == 403
    assert client.put('/api/admin/session-time', json={'date': '2026-11-02', 'opens': '18:30', 'closes': '20:30'}).status_code == 403
    assert client.get('/docs').status_code == 404


def test_vercel_refuses_ephemeral_memory_attendance(monkeypatch):
    monkeypatch.setenv('VERCEL', '1')
    monkeypatch.setenv('DATA_BACKEND', 'memory')
    with pytest.raises(ValueError, match='supabase'):
        Settings.from_env()


def test_public_https_phone_flow_has_secure_cookie_and_no_admin_or_secret_leak():
    settings = Settings(public_base_url='https://qrcheck.example', qr_secret='server-only-test-secret')
    repo = MemoryRepo()
    from datetime import datetime
    from zoneinfo import ZoneInfo
    session = repo.get_session_for_date(datetime.now(ZoneInfo(settings.timezone)).date())
    token = session_token(settings.qr_secret, session.id, session.date)
    client = TestClient(create_app(settings, repo), base_url=settings.public_base_url, client=('203.0.113.50', 1234))
    response = client.get('/c', params={'t': token})
    assert response.status_code == 200
    cookie = response.headers['set-cookie']
    assert 'Secure' in cookie and 'HttpOnly' in cookie and 'SameSite=lax' in cookie
    assert settings.qr_secret not in response.text and 'SUPABASE_SECRET_KEY' not in response.text
    assert client.get('/static/checkin.js').status_code == 200
    assert client.get('/static/style.css').status_code == 200
    assert client.post('/api/checkin', json={'token': token, 'name': '김준혁'}).json()['status'] == 'ok'
    assert client.post('/api/checkin', json={'token': token, 'name': '이서연'}).json()['status'] == 'device_used'
