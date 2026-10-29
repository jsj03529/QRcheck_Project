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
from app.tokens import find_slot, slot_token

SECRET = "shared-with-qr-friend"


def make_client(**overrides):
    settings = Settings(qr_secret=SECRET, **overrides)
    repo = MemoryRepo(settings.timezone, demo=True)
    return TestClient(create_app(settings, repo)), repo, settings


def today_token(repo, settings):
    session = repo.get_session_for_date(local_today(settings, datetime.now(timezone.utc)))
    return slot_token(SECRET, session.qr_slot)


def post(client, token, name, student_id=None):
    return client.post("/api/checkin", json={"token": token, "name": name, "student_id": student_id}).json()


# ------------------------------------------------------------------ QR 3장
def test_three_fixed_qrs_are_different_and_recognised():
    tokens = {slot_token(SECRET, n) for n in (1, 2, 3)}
    assert len(tokens) == 3
    assert find_slot(slot_token(SECRET, 2), SECRET, 3) == 2
    assert find_slot(slot_token("other-secret", 2), SECRET, 3) is None
    assert find_slot("", SECRET, 3) is None


def test_demo_sessions_rotate_qr_numbers():
    _, repo, settings = make_client()
    today = repo.get_session_for_date(local_today(settings, datetime.now(timezone.utc)))
    slots = [s.qr_slot for s in sorted(repo.sessions.values(), key=lambda s: s.date)]
    assert slots == [1, 2, 3, 1, 2] and today.qr_slot == 2


def test_only_todays_qr_opens_checkin():
    client, repo, settings = make_client()
    today_slot = repo.get_session_for_date(local_today(settings, datetime.now(timezone.utc))).qr_slot
    assert client.get(f"/c?t={slot_token(SECRET, today_slot)}").status_code == 200

    old = next(n for n in (1, 2, 3) if n != today_slot)
    res = client.get(f"/c?t={slot_token(SECRET, old)}")
    assert res.status_code == 400 and "지난 활동일 QR" in res.text
    assert post(client, slot_token(SECRET, old), "김준혁")["status"] == "wrong_slot"

    res = client.get("/c?t=made-up")
    assert res.status_code == 400 and "출석용 QR이 아니에요" in res.text


# ------------------------------------------------------------------ 출석
def test_checkin_single_name_gives_code():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    data = post(client, token, " 김 준혁 ")
    assert data["status"] == "ok" and len(data["code"]) == 4 and data["name"] == "김준혁"
    again = post(client, token, "김준혁")
    assert again["status"] == "already" and again["code"] == data["code"]


def test_same_name_asks_student_id():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    # DB에 김민수가 두 명 → 학번을 물어봄
    first = post(client, token, "김민수")
    assert first["status"] == "need_student_id" and "학번" in first["message"]
    assert post(client, token, "김민수", "20239999")["status"] == "wrong_student_id"   # 없는 학번
    assert post(client, token, "김민수", "2024-2222")["status"] == "wrong_student_id"  # 숫자가 아님
    assert post(client, token, "김민수", "20230001")["status"] == "wrong_student_id"   # 다른 사람(이서연) 학번
    ok = post(client, token, "김민수", " 20242222 ")
    assert ok["status"] == "ok" and ok["name"] == "김민수"


def test_unique_name_does_not_ask_student_id():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    # 같은 이름이 없으면 학번 없이 바로 출석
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


def test_other_phone_typing_checked_in_name_does_not_see_code():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    code = post(client, token, "김준혁")["code"]
    friend = TestClient(client.app)
    friend.get(f"/c?t={token}")
    res = post(friend, token, "김준혁")
    assert res["status"] == "already_other" and res["code"] is None and code not in str(res)


def test_unknown_name_and_empty_name():
    client, repo, settings = make_client()
    token = today_token(repo, settings)
    assert post(client, token, "없는사람")["status"] == "not_found"
    assert post(client, token, "")["status"] == "name_required"


def test_require_student_id_setting():
    client, repo, settings = make_client(require_student_id=True)
    token = today_token(repo, settings)
    client.get(f"/c?t={token}")
    assert post(client, token, "김준혁")["status"] == "need_student_id"
    assert post(client, token, "김준혁", "20231234")["status"] == "ok"


def test_no_session_and_not_open_yet():
    settings = Settings(qr_secret=SECRET)
    repo = MemoryRepo(settings.timezone, demo=False)
    repo.add_member("김준혁", "20231234")
    client = TestClient(create_app(settings, repo))
    token = slot_token(SECRET, 1)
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
    assert res.status_code == 200 and res.text.count("<svg") == 3 and "오늘 활동일은 2번 QR" in res.text


def test_records_page_is_not_part_of_this_build():
    client, _, _ = make_client()
    assert client.get("/me").status_code == 404
