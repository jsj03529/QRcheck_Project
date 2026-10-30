"""
[test_checkin.py] 자동 테스트

pytest -q 로 실행하면 아래 함수들이 하나씩 돌면서 "이렇게 하면 이런 결과가 나와야 한다"를 확인한다.
Supabase 없이 MemoryRepo(데모 저장소)로 돌아가서 아무 데서나 실행할 수 있다.
GitHub에 push하면 GitHub Actions가 이 테스트를 자동으로 돌려준다 (.github/workflows/test.yml).

코드를 고친 뒤 테스트가 다 통과하면, 기존 기능을 망가뜨리지 않았다는 뜻이다.
"""
import os
from datetime import datetime, timedelta, timezone

os.environ["DATA_BACKEND"] = "memory"

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.repo import MemoryRepo
from app.service import local_today
from app.tokens import read_session_token, session_token

SECRET = "shared-with-qr-friend"


def make_client(**overrides):
    settings = Settings(qr_secret=SECRET, **overrides)
    repo = MemoryRepo(settings.timezone, demo=True)
    return TestClient(create_app(settings, repo)), repo, settings


def today_token(repo, settings):
    session = repo.get_session_for_date(local_today(settings, datetime.now(timezone.utc)))
    return session_token(SECRET, session.id, session.date)


def post(client, token, name, phone_last4=None):
    return client.post("/api/checkin", json={"token": token, "name": name, "phone_last4": phone_last4}).json()


# ------------------------------------------------------------------ 활동일별 QR
def test_session_tokens_are_signed_and_bound_to_date_and_id():
    from datetime import date
    day = date(2026, 10, 29)
    token = session_token(SECRET, 1, day)
    assert read_session_token(token, SECRET) == (1, day)
    assert read_session_token(token, "other-secret") is None
    assert read_session_token(token.replace("2026-10-29", "2026-11-05"), SECRET) is None
    assert read_session_token(token.replace(".1.", ".2."), SECRET) is None
    for malformed in ("", "old-fixed-slot-token", "한글", "v1.2026-99-99.1." + "a" * 32):
        assert read_session_token(malformed, SECRET) is None


def test_each_week_has_a_different_qr_even_after_three_weeks():
    _, repo, settings = make_client()
    today = repo.get_session_for_date(local_today(settings, datetime.now(timezone.utc)))
    sessions = sorted(repo.sessions.values(), key=lambda s: s.date)
    tokens = {session_token(SECRET, s.id, s.date) for s in sessions}
    assert len(tokens) == 5
    old = sessions[-4]
    assert (today.date - old.date).days == 21
    assert session_token(SECRET, old.id, old.date) != session_token(SECRET, today.id, today.date)


def test_only_todays_qr_opens_checkin():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    assert client.get(f"/c?t={token}").status_code == 200

    old = min(repo.sessions.values(), key=lambda s: s.date)
    old_token = session_token(SECRET, old.id, old.date)
    res = client.get(f"/c?t={old_token}")
    assert res.status_code == 400 and "다른 활동일의 QR" in res.text
    assert post(client, old_token, "김준혁")["status"] == "expired_qr"

    res = client.get("/c?t=made-up")
    assert res.status_code == 400 and "출석용 QR이 아니에요" in res.text


# ------------------------------------------------------------------ 출석
def test_checkin_single_name_and_repeat_without_confirmation_code():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    data = post(client, token, " 김 준혁 ")
    assert data["status"] == "ok" and data["name"] == "김준혁" and "code" not in data
    again = post(client, token, "김준혁")
    assert again["status"] == "already" and "code" not in again
    assert len(repo.attendance) == 1 and repo.attendance[0].confirm_code is None


def test_same_name_asks_phone_last4_and_preserves_leading_zero():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    # DB에 김민수가 두 명 → 전화번호 뒤 4자리로 정확한 회원을 선택한다.
    first = post(client, token, "김민수")
    assert first["status"] == "need_phone_last4" and "전화번호 뒤 4자리" in first["message"]
    for invalid in ("9999", "22", "00022", "00-22", "００２２", "5678", "20242222"):
        assert post(client, token, "김민수", invalid)["status"] == "wrong_phone_last4"
    assert not repo.attendance
    ok = post(client, token, "김민수", " 0022 ")
    assert ok["status"] == "ok" and ok["name"] == "김민수"
    assert "code" not in ok and "phone_last4" not in ok and "0022" not in str(ok)
    selected = next(m for m in repo.members if m.student_id == "20242222")
    assert repo.attendance[0].member_id == selected.id


def test_unique_name_does_not_ask_phone_last4():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    # 같은 이름이 없으면 뒤 4자리 없이 바로 출석
    assert post(client, token, "박지훈")["status"] == "ok"


def test_device_cannot_check_in_two_people():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    assert post(client, token, "이서연")["status"] == "ok"
    assert post(client, token, "박지훈")["status"] == "device_used"
    other_phone = TestClient(client.app)
    other_phone.get(f"/c?t={token}")
    assert post(other_phone, token, "박지훈")["status"] == "ok"


def test_same_device_cannot_switch_phone_suffix_to_check_in_a_namesake():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    assert post(client, token, "김민수", "0022")["status"] == "ok"
    # 새로고침 후 이름은 같고 뒤 4자리만 다른 회원을 선택해도 차단한다.
    client.get(f"/c?t={token}")
    blocked = post(client, token, "김민수", "1111")
    assert blocked["status"] == "device_used" and "다른 사람" in blocked["message"]
    assert post(client, token, "김민수", "0022")["status"] == "already"
    selected = next(m for m in repo.members if m.phone_last4 == "0022")
    assert len(repo.attendance) == 1 and repo.attendance[0].member_id == selected.id


def test_other_phone_cannot_claim_existing_attendance():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    assert post(client, token, "김준혁")["status"] == "ok"
    friend = TestClient(client.app)
    friend.get(f"/c?t={token}")
    res = post(friend, token, "김준혁")
    assert res["status"] == "already_other" and "code" not in res


def test_unknown_name_and_empty_name():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    assert post(client, token, "없는사람")["status"] == "not_found"
    assert post(client, token, "")["status"] == "name_required"


def test_require_phone_last4_setting():
    client, repo, settings = make_client(require_phone_last4=True)
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    assert post(client, token, "김준혁")["status"] == "need_phone_last4"
    assert post(client, token, "김준혁", "1234")["status"] == "ok"


def test_same_name_and_same_phone_suffix_never_selects_an_arbitrary_member():
    client, repo, settings = make_client()
    repo.add_member("김민수", "20259999", "0022")
    token = today_token(repo, settings)
    result = post(client, token, "김민수", "0022")
    assert result["status"] == "ambiguous_phone_last4" and "운영진" in result["message"]
    assert not repo.attendance


def test_missing_phone_suffix_and_legacy_student_id_cannot_bypass_disambiguation():
    client, repo, settings = make_client()
    for member in repo.find_members_by_name("김민수"):
        member.phone_last4 = None
    token = today_token(repo, settings)
    assert post(client, token, "김민수", "0022")["status"] == "wrong_phone_last4"
    legacy = client.post("/api/checkin", json={"token": token, "name": "김민수", "student_id": "20242222"}).json()
    assert legacy["status"] == "need_phone_last4" and not repo.attendance


def test_existing_excused_row_can_be_marked_present_without_a_code():
    from app.repo import Attendance
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    session = repo.get_session_for_date(local_today(settings, datetime.now(timezone.utc)))
    member = repo.find_members_by_name("김준혁")[0]
    repo.attendance.append(Attendance(1000, session.id, member.id, "excused", None, None, None))
    assert post(client, token, "김준혁")["status"] == "ok"
    assert len(repo.attendance) == 1 and repo.attendance[0].status == "present"
    assert repo.attendance[0].confirm_code is None and repo.attendance[0].checked_at


def test_no_session_and_not_open_yet():
    settings = Settings(qr_secret=SECRET)
    repo = MemoryRepo(settings.timezone, demo=False)
    repo.add_member("김준혁", "20231234")
    client = TestClient(create_app(settings, repo))
    token = session_token(SECRET, 1, local_today(settings, datetime.now(timezone.utc)))
    assert post(client, token, "김준혁")["status"] == "no_session"

    now = datetime.now(timezone.utc)
    repo.add_session(local_today(settings, now), now + timedelta(hours=1), now + timedelta(hours=3), qr_slot=1)
    assert post(client, token, "김준혁")["status"] == "not_open"
    assert "출석 시간은" in client.get(f"/c?t={token}").text


# ------------------------------------------------------------------ 개발용 QR
def test_dev_qr_only_in_dev_mode():
    client, _, _ = make_client()
    assert client.get("/dev/qr").status_code == 404
    dev, _, _ = make_client(dev_mode=True)
    res = dev.get("/dev/qr")
    assert res.status_code == 403  # TestClient의 기본 host는 loopback이 아님


def test_records_page_is_not_part_of_this_build():
    client, _, _ = make_client()
    assert client.get("/me").status_code == 404
