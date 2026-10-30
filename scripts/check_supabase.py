"""실제 연결·테이블·정기 활동일 RPC를 점검. 키/개인정보는 출력하지 않는다."""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings
from app.repo import build_repo


def main():
    try:
        settings = Settings.from_env()
        if settings.data_backend != "supabase":
            raise ValueError("DATA_BACKEND=supabase로 설정하세요. 메모리 모드로 실제 DB 연결을 검증할 수 없습니다.")
        repo = build_repo(settings)
    except Exception:
        print("설정을 확인하세요: .env의 DATA_BACKEND, SUPABASE_URL, 서버용 키, QR_SECRET(32글자 이상).")
        return 1

    step = ""
    try:
        for table in ("members", "sessions", "attendance", "weekly_schedules"):
            step = table
            repo.db.table(table).select("id,phone_last4" if table == "members" else "*").limit(1).execute()
            print(f"OK: {table}")
        step = "ensure_attendance_session"
        session = repo.get_session_for_date(datetime.now(ZoneInfo(settings.timezone)).date())
        print("OK: 활동일 자동 준비 RPC")
        step = "attendance_reporting"
        now = datetime.now(ZoneInfo(settings.timezone))
        repo.finalize_attendance(now)
        repo.member_stats(now.date(), now)
        print("OK: 자동 결석 및 누적 출석률 RPC")
        print("오늘 활동일 있음" if session else "오늘 활동일 없음: 정기 요일/시간 또는 발표용 활동일을 등록하세요.")
        print("Supabase 실제 연결 확인 완료. 출석 저장은 회원 화면에서 이어서 검증하세요.")
        return 0
    except Exception as error:
        # 예외 문자열에는 프로젝트 설정 등이 포함될 수 있어 값 자체는 출력하지 않는다.
        code = getattr(error, "code", type(error).__name__)
        print(f"연결 실패: {step}, 오류 종류 {code}. URL/서버용 키와 schema.sql → weekly_qr.sql → phone_last4.sql → attendance_reporting.sql 적용 여부를 확인하세요.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
