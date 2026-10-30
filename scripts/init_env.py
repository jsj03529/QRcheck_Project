""".env를 처음 한 번 준비한다. 기존 설정과 비밀값은 덮어쓰지 않는다."""
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target = root / ".env"
if target.exists():
    print("기존 .env를 유지합니다.")
else:
    content = (root / ".env.example").read_text(encoding="utf-8")
    content = content.replace("QR_SECRET=", "QR_SECRET=" + secrets.token_hex(32), 1)
    target.write_text(content, encoding="utf-8")
    print(".env를 만들었습니다. Supabase URL과 서버용 키를 입력해 주세요.")
