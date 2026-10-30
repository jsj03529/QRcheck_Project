from datetime import datetime, timedelta, timezone

from app import service
from app.repo import Attendance
from app.tokens import session_token
from tests.test_admin import setup


def test_pending_turns_absent_only_after_deadline_and_preserves_real_attendance(monkeypatch):
    now = datetime(2026, 11, 2, 9, 30, tzinfo=timezone.utc)
    clock = [now]
    monkeypatch.setattr(service, 'utcnow', lambda: clock[0])
    client, repo = setup(demo=False)
    first, second = repo.add_member('회원하나', '1'), repo.add_member('회원둘', '2')
    session = repo.add_session(now.date(), now-timedelta(hours=1), now+timedelta(hours=1))
    token = session_token('test-secret', session.id, session.date)
    client.get('/c', params={'t':token})
    assert client.post('/api/checkin', json={'token':token,'name':first.name}).json()['status'] == 'ok'
    clock[0] = session.closes_at
    data = client.get('/api/admin/attendance', params={'date':session.date}).json()
    assert data['counts']['pending'] == 1 and data['counts']['absent'] == 0
    clock[0] += timedelta(microseconds=1)
    data = client.get('/api/admin/attendance', params={'date':session.date}).json()
    assert data['counts'] == dict(total=2,present=1,pending=0,absent=1,no_session=0)
    assert data['rate'] == 50 and data['session']['closed'] is True
    assert repo.get_attendance(session.id, first.id).status == 'present'
    assert repo.get_attendance(session.id, second.id).status == 'absent'
    client.get('/api/admin/summary')
    assert len(repo.attendance) == 2
    assert client.post('/api/checkin',json={'token':token,'name':second.name}).json()['status'] == 'not_open'


def test_cumulative_rate_uses_real_attendance_and_excludes_prejoin_and_future_sessions(monkeypatch):
    now = datetime(2026, 10, 30, 10, tzinfo=timezone.utc)
    monkeypatch.setattr(service, 'utcnow', lambda: now)
    client, repo = setup(demo=False)
    member = repo.add_member('회원', '1')
    member.created_at = now-timedelta(days=3)
    def add(offset):
        start=now+timedelta(days=offset)
        return repo.add_session(start.date(),start,start+timedelta(hours=1))
    prejoin, first, second, future = [add(offset) for offset in [-4,-2,-1,1]]
    repo.attendance.append(Attendance(1000, first.id, member.id, 'present', None, 'device', first.opens_at))
    repo.attendance.append(Attendance(1001, second.id, member.id, 'excused', None, None, None))
    data=client.get('/api/admin/attendance',params={'date':second.date}).json()
    assert data['rows'][0]['status'] == 'absent'
    assert data['rows'][0]['cumulative'] == dict(present=1,total=2,rate=50.0)
    assert data['rate'] == 0 and 'excused' not in str(data)
    first_day=client.get('/api/admin/attendance',params={'date':first.date}).json()
    assert first_day['rows'][0]['cumulative'] == dict(present=1,total=1,rate=100.0)
    assert repo.get_attendance(prejoin.id,member.id) is None
    assert repo.get_attendance(future.id,member.id) is None


def test_no_members_or_activity_reports_no_percentage(monkeypatch):
    now=datetime(2026,10,30,10,tzinfo=timezone.utc)
    monkeypatch.setattr(service,'utcnow',lambda:now)
    client,repo=setup(demo=False)
    repo.add_session(now.date(),now-timedelta(hours=1),now+timedelta(hours=1))
    data=client.get('/api/admin/summary').json()
    assert data['rate'] is None and data['counts']['total'] == 0
    missing=client.get('/api/admin/attendance?date=2000-01-01').json()
    assert missing['rate'] is None and missing['session'] is None
