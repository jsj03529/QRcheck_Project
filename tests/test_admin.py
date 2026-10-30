import os
os.environ["DATA_BACKEND"] = "memory"

from datetime import datetime
from urllib.parse import urlsplit, parse_qs
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.repo import MemoryRepo, Attendance, SupabaseRepo


def setup(dev=True, demo=True, client_host="127.0.0.1", **overrides):
    settings = Settings(dev_mode=dev, qr_secret="test-secret", **overrides)
    repo = MemoryRepo(demo=demo)
    client = TestClient(create_app(settings, repo), base_url="http://127.0.0.1", client=(client_host, 12345))
    return client, repo


def test_qr_checkin_admin_shared_repo_and_duplicate():
    client, repo = setup()
    qr = client.get('/api/admin/qr').json()
    token = parse_qs(urlsplit(qr['url']).query)['t'][0]
    assert client.get(qr['url']).status_code == 200
    assert client.get(qr['imageUrl']).headers['content-type'].startswith('image/svg+xml')
    body = dict(token=token, name='김준혁')
    first = client.post('/api/checkin', json=body).json()
    assert first['status'] == 'ok'
    assert client.post('/api/checkin', json=body).json()['status'] == 'already'
    other = TestClient(client.app, base_url='http://127.0.0.1')
    assert other.post('/api/checkin', json=body).json()['status'] == 'already_other'
    data = client.get('/api/admin/attendance', params={'date': qr['date']}).json()
    assert data['counts']['present'] == 1 and data['counts']['pending'] == 4
    row = next(r for r in data['rows'] if r['name'] == '김준혁')
    assert row['studentId'] == '20231234' and row['status'] == 'present' and row['time']
    assert row['checkedAt'].endswith('+09:00')
    assert len(repo.list_attendance(qr['session']['id'])) == 1
    assert data['rate'] == 20
    assert 'confirm_code' not in str(data) and 'device_id' not in str(data)
    assert 'phone_last4' not in str(data) and 'phoneLast4' not in str(data)
    assert 'test-secret' not in str(qr)


def test_states_missing_day_and_inactive_member():
    client, repo = setup()
    qr = client.get('/api/admin/qr').json()
    session = repo.find_session_for_admin(datetime.fromisoformat(qr['date']).date())
    for i, status in enumerate(['absent', 'excused']):
        repo.attendance.append(Attendance(100+i, session.id, repo.members[i].id, status, None, None, None))
    data = client.get('/api/admin/attendance', params={'date': qr['date']}).json()
    assert data['counts'] == dict(total=5, present=0, pending=5, absent=0, no_session=0)
    assert 'excused' not in str(data)
    assert data['rate'] == 0
    assert all(r['time'] is None for r in data['rows'])
    before = len(repo.sessions)
    missing = client.get('/api/admin/attendance?date=2000-01-01').json()
    assert missing['session'] is None and missing['counts']['no_session'] == 5
    assert len(repo.sessions) == before
    repo.members[-1].is_active = False
    assert client.get('/api/admin/summary').json()['counts']['total'] == 4
    assert client.get('/api/admin/attendance?date=bad').status_code == 422


def test_no_session_qr():
    client, _ = setup(demo=False)
    assert client.get('/api/admin/qr').json()['session'] is None
    assert client.get('/api/admin/qr.svg').status_code == 404


def test_access_guards():
    paths = ['/admin/', '/admin/qr.html', '/admin/js/admin.js', '/api/admin/attendance?date=2026-10-29', '/api/admin/summary', '/api/admin/qr', '/api/admin/qr.svg']
    for dev, host in [(False, '127.0.0.1'), (True, '192.168.0.2')]:
        client, _ = setup(dev=dev, client_host=host)
        for path in paths:
            assert client.get(path).status_code == 403
    client, _ = setup()
    for header in [{'X-Forwarded-For':'127.0.0.1'}, {'Host':'example.com'}]:
        assert client.get('/api/admin/summary', headers=header).status_code == 403
    assert client.get('/admin/README.md').status_code == 404
    assert client.get('/admin/serve.cjs').status_code == 404
    assert client.get('/admin/').status_code == 200


def test_supabase_adapter_pagination_without_network():
    # 실제 Supabase 클라이언트 생성 없이 조회 어댑터만 검증.
    class FakeQuery:
        def table(self, name): return self
        def select(self, fields): return self
        def eq(self, column, value): return self
        def order(self, column): return self
        def range(self, start, end): self.start = start; return self
        def execute(self):
            from types import SimpleNamespace
            # 서버 페이지 제한이 요청 범위보다 작아도 끝까지 읽는다.
            return SimpleNamespace(data=[dict(id=i, name='회원', student_id=str(i), is_active=True) for i in range(self.start, min(self.start+2, 5))])
    repo = SupabaseRepo.__new__(SupabaseRepo)
    repo.db = FakeQuery()
    assert len(repo.list_active_members()) == 5
