"""등록된 활동일의 출석 URL 및 QR SVG를 만든다. 기본은 오늘 활동일."""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings
from app.qr import checkin_url
from app.repo import build_repo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="휴대폰 접속 주소. 생략하면 PUBLIC_BASE_URL 사용")
    parser.add_argument("--date", type=date.fromisoformat, help="등록된 활동일, YYYY-MM-DD")
    parser.add_argument("--out", type=Path, help="SVG 저장 폴더")
    parser.add_argument("--demo", action="store_true", help="Supabase 없이 메모리 데모로 검증")
    args = parser.parse_args()
    if args.demo:
        os.environ["DATA_BACKEND"] = "memory"
    settings = Settings.from_env()
    if args.base:
        settings = replace(settings, public_base_url=args.base.rstrip("/"), auto_local_address=False)
    day = args.date or datetime.now(ZoneInfo(settings.timezone)).date()
    session = build_repo(settings).get_session_for_date(day)
    if session is None:
        parser.error(f"{day}에 등록된 활동일이 없습니다.")
    if not settings.public_base_url:
        parser.error("--base 또는 PUBLIC_BASE_URL을 지정해 주세요.")
    url = checkin_url(settings, session)
    print(f"{session.date}: {url}")
    if args.out:
        import qrcode
        import qrcode.image.svg
        args.out.mkdir(parents=True, exist_ok=True)
        output = args.out / f"qr-{session.date}.svg"
        qrcode.make(url, image_factory=qrcode.image.svg.SvgPathFillImage, border=4).save(output)
        print(f"SVG: {output}")


if __name__ == "__main__":
    main()
