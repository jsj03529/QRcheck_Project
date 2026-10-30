from datetime import datetime, timedelta, timezone

import pytest

from app import service
from app.repo import Attendance
from tests.test_admin import setup


NOW = datetime(2026, 10, 30, 4, tzinfo=timezone.utc)  # 한국 시간 13:00
URL = '/api/admin/session-time'


def payload(**changes):
    return dict(date='2026-10-30', opens='12:30', closes='14:00', session_id=None) | changes


def test_create_session_and_handle_stale_editor_without_overwriting_other_days(monkeypatch):
    monkeypatch.setattr(service, 'utcnow', lambda: NOW)
    client, repo = setup(demo=False)
    future = repo.add_session((NOW + timedelta(days=3)).date(), NOW + timedelta(days=3), NOW + timedelta(days=3, hours=2), '발표 시연')
    missing = client.get(URL).json()
    assert missing['session'] is None and missing['today'] == '2026-10-30'
    assert missing['now'].endswith('+09:00') and missing['persistent'] is False
    saved = client.put(URL, json=payload(), headers={'Origin': 'http://127.0.0.1'})
    assert saved.status_code == 200
    session = repo.sessions[NOW.date()]
    assert saved.json()['session']['id'] == session.id
    assert session.opens_at.isoformat() == '2026-10-30T12:30:00+09:00'
    assert client.get('/api/admin/qr').json()['phase'] == 'open'
    assert client.put(URL, json=payload(closes='15:00')).status_code == 409
    assert session.closes_at.hour == 14 and len(repo.sessions) == 2
    assert repo.sessions[future.date] is future and future.title == '발표 시연'
    assert client.get('/admin/js/session-time.js').status_code == 200


def test_reopen_preserves_records_and_qr_and_finalizes_at_new_deadline(monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(service, 'utcnow', lambda: clock[0])
    client, repo = setup(demo=False)
    members = [repo.add_member(f'회원{i}', str(i)) for i in range(3)]
    session = repo.add_session(NOW.date(), NOW-timedelta(hours=2), NOW-timedelta(hours=1), '휴대폰 테스트 (임시)')
    repo.attendance.append(Attendance(100, session.id, members[0].id, 'present', None, 'old-device', NOW-timedelta(hours=2)))
    old_qr = client.get('/api/admin/qr').json()
    assert old_qr['phase'] == 'closed'
    client.get('/api/admin/summary')
    assert repo.get_attendance(session.id, members[1].id).status == 'absent'
    saved = client.put(URL, json=payload(session_id=session.id))
    assert saved.status_code == 200 and saved.json()['session']['title'] == session.title
    new_qr = client.get('/api/admin/qr').json()
    assert new_qr['url'] == old_qr['url'] and new_qr['phase'] == 'open'
    assert client.get(new_qr['url']).status_code == 200
    counts = client.get('/api/admin/summary').json()['counts']
    assert counts['present'] == 1 and counts['pending'] == 2 and counts['absent'] == 0
    from urllib.parse import parse_qs, urlsplit
    token = parse_qs(urlsplit(new_qr['url']).query)['t'][0]
    assert client.post('/api/checkin', json={'token': token, 'name': members[1].name}).json()['status'] == 'ok'
    # 다시 연 활동에서도 한 기기로 여러 명 출석은 거절한다.
    assert client.post('/api/checkin', json={'token': token, 'name': members[2].name}).json()['status'] == 'device_used'
    clock[0] = session.closes_at + timedelta(seconds=1)
    counts = client.get('/api/admin/summary').json()['counts']
    assert counts['present'] == 2 and counts['absent'] == 1 and counts['pending'] == 0
    assert repo.get_attendance(session.id, members[0].id).device_id == 'old-device'
    assert len(repo.attendance) == 3


@pytest.mark.parametrize('changes', [
    {'date': '2026-10-29'}, {'opens': '14:00'}, {'opens': '15:00'},
    {'opens': '12:30:00+09:00'}, {'date': 'bad'}, {'closes': '25:00'},
    {'session_id': -1}, {'unexpected': 'field'},
])
def test_invalid_times_do_not_write(monkeypatch, changes):
    monkeypatch.setattr(service, 'utcnow', lambda: NOW)
    client, repo = setup(demo=False)
    assert client.put(URL, json=payload(**changes)).status_code == 422
    assert not repo.sessions


def test_settings_write_requires_local_dev_and_same_origin(monkeypatch):
    monkeypatch.setattr(service, 'utcnow', lambda: NOW)
    for options in [{'dev': False}, {'client_host': '192.168.0.2'}]:
        client, repo = setup(demo=False, **options)
        assert client.get(URL).status_code == 403
        assert client.put(URL, json=payload()).status_code == 403
        assert not repo.sessions
    client, repo = setup(demo=False)
    for headers in [{'Origin': 'http://evil.example'}, {'Origin': 'null'},
                    {'Origin': 'http://127.0.0.1:8003'}, {'Host': 'evil.example'},
                    {'X-Forwarded-For': '127.0.0.1'}, {'Sec-Fetch-Site': 'cross-site'}]:
        assert client.put(URL, json=payload(), headers=headers).status_code == 403
    assert not repo.sessions


def test_deleted_or_replaced_session_does_not_save_as_another_activity(monkeypatch):
    monkeypatch.setattr(service, 'utcnow', lambda: NOW)
    client, repo = setup(demo=False)
    assert client.put(URL, json=payload(session_id=999)).status_code == 409
    assert not repo.sessions
