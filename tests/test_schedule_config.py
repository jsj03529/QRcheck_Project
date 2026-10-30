from datetime import date, time
from zoneinfo import ZoneInfo

import pytest

from scripts.configure_schedule import one_off_session


def test_future_presentation_session_is_in_seoul_time():
    day = date(2026, 11, 2)
    assert day.isoweekday() == 1
    result = one_off_session(day, ZoneInfo("Asia/Seoul"), "발표 시연", time(14), time(16))
    assert result == {"date": "2026-11-02", "title": "발표 시연",
                      "opens_at": "2026-11-02T14:00:00+09:00", "closes_at": "2026-11-02T16:00:00+09:00"}


def test_all_day_is_explicit_and_missing_hours_are_not_assumed():
    day, tz = date(2026, 11, 2), ZoneInfo("Asia/Seoul")
    with pytest.raises(ValueError):
        one_off_session(day, tz, "발표")
    with pytest.raises(ValueError):
        one_off_session(day, tz, "발표", time(18), time(17))
    with pytest.raises(ValueError):
        one_off_session(day, tz, "발표", time(14), time(16), all_day=True)
    result = one_off_session(day, tz, "발표", all_day=True)
    assert result["opens_at"] == "2026-11-02T00:00:00+09:00"
    assert result["closes_at"] == "2026-11-02T23:59:59.999999+09:00"
