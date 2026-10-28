"""QR 담당용: QR 3장에 넣을 주소를 출력하고, 원하면 SVG 파일로도 만든다.

    python scripts/make_qr_url.py --base https://회원화면주소
    python scripts/make_qr_url.py --base https://회원화면주소 --out qr

QR_SECRET, QR_SLOTS는 .env(또는 환경변수)에서 읽는다. 회원 화면 서버와 같은 값이어야 한다.
주소는 QR_SECRET이 바뀌지 않는 한 그대로라서 한 번 만들어 두고 계속 쓰면 된다.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from app.tokens import slot_token  # noqa: E402

load_dotenv()


def main() -> None:
    parser = argparse.ArgumentParser(description="QR 3장 주소 만들기")
    parser.add_argument("--base", required=True, help="회원 화면 주소, 예: https://club-checkin.onrender.com")
    parser.add_argument("--out", help="SVG 파일을 저장할 폴더 (예: qr)")
    args = parser.parse_args()

    secret = os.getenv("QR_SECRET", "change-me")
    slots = int(os.getenv("QR_SLOTS", "3") or 3)
    if secret == "change-me":
        print("주의: QR_SECRET이 기본값이에요. .env에 회원 화면 서버와 같은 값을 넣어 주세요.\n")

    urls = {n: f"{args.base.rstrip('/')}/c?t={slot_token(secret, n)}" for n in range(1, slots + 1)}
    for n, url in urls.items():
        print(f"{n}번 QR: {url}")

    if args.out:
        import qrcode
        import qrcode.image.svg

        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for n, url in urls.items():
            img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathFillImage)
            img.save(out / f"qr-{n}.svg")
        print(f"\nSVG {len(urls)}장을 {out}/ 에 저장했어요.")


if __name__ == "__main__":
    main()
