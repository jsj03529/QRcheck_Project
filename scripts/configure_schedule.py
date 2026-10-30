"""Supabase에 정기 출석 일정 또는 날짜를 지정한 발표용 활동일을 등록한다."""
import argparse
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings
from app.repo import build_repo


def one_off_session(day, tz, title, opens=None, closes=None, all_day=False):
    if all_day:
        if opens is not None or closes is not None:
            raise ValueError("--all-day와 --opens/--closes는 함께 사용할 수 없습니다.")
        start = datetime.combine(day, time.min, tz)
        end = start + timedelta(days=1, microseconds=-1)
    else:
        if opens is None or closes is None:
            raise ValueError("--opens와 --closes를 지정하거나 --all-day를 선택하세요.")
        if opens.tzinfo or closes.tzinfo or opens >= closes:
            raise ValueError("시작·마감은 시간대 없는 HH:MM이며 같은 날의 시작 < 마감이어야 합니다.")
        start, end = datetime.combine(day, opens, tz), datetime.combine(day, closes, tz)
    return {"date": day.isoformat(), "title": title, "opens_at": start.isoformat(), "closes_at": end.isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weekday", type=int, choices=range(1, 8), help="매주 요일. 월=1 ~ 일=7")
    mode.add_argument("--session-date", type=date.fromisoformat, help="일회성 활동일, YYYY-MM-DD")
    mode.add_argument("--demo-today", action="store_true", help="오늘 하루 발표용 활동일. 이미 등록된 활동일은 유지")
    parser.add_argument("--opens", type=time.fromisoformat, help="출석 시작, 예: 18:00")
    parser.add_argument("--closes", type=time.fromisoformat, help="같은 날 마감, 예: 22:00")
    parser.add_argument("--all-day", action="store_true", help="일회성 활동일의 하루 전체 허용")
    parser.add_argument("--starts", type=date.fromisoformat, help="정기 활동 시작 날짜")
    parser.add_argument("--ends", type=date.fromisoformat)
    parser.add_argument("--title")
    args = parser.parse_args()
    if args.weekday is not None:
        if args.all_day:
            parser.error("정기 일정은 --opens/--closes로 시간을 지정하세요.")
        if args.opens is None or args.closes is None:
            parser.error("정기 일정은 --opens와 --closes가 필요합니다.")
        if args.opens.tzinfo or args.closes.tzinfo or args.opens >= args.closes:
            parser.error("시작·마감은 시간대 없는 HH:MM이며 같은 날의 시작 < 마감이어야 합니다.")
    elif args.starts is not None or args.ends is not None:
        parser.error("--starts/--ends는 정기 일정에만 사용합니다.")
    settings = Settings.from_env()
    if settings.data_backend != "supabase":
        parser.error("이 명령은 실제 Supabase 설정이 필요합니다.")
    tz = ZoneInfo(settings.timezone)
    today = datetime.now(tz).date()
    if args.weekday is None:
        day = today if args.demo_today else args.session_date
        try:
            payload = one_off_session(day, tz, args.title or "발표 시연", args.opens, args.closes,
                                      args.all_day or args.demo_today)
        except ValueError as error:
            parser.error(str(error))
        repo = build_repo(settings)
        repo.db.table("sessions").upsert(payload, on_conflict="date", ignore_duplicates=True).execute()
        session = repo.get_session_for_date(day)
        print(f"활동일: {session.date} / {session.title} / 기존 활동일은 덮어쓰지 않았습니다.")
        return
    starts = args.starts or today
    if args.ends and args.ends < starts:
        parser.error("종료일은 시작일보다 빠를 수 없습니다.")
    repo = build_repo(settings)
    repo.db.table("weekly_schedules").upsert({
        "weekday": args.weekday, "title": args.title or "정기 모임", "opens_local": args.opens.isoformat(),
        "closes_local": args.closes.isoformat(), "starts_on": starts.isoformat(),
        "ends_on": args.ends.isoformat() if args.ends else None, "enabled": True,
    }, on_conflict="weekday").execute()
    print(f"정기 출석 설정 완료: 요일 {args.weekday}, {args.opens:%H:%M}–{args.closes:%H:%M} ({settings.timezone})")


if __name__ == "__main__":
    main()
