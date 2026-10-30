"""활동일 ID와 날짜에 묶인 서명 토큰. 지난 주 QR은 다시 유효해지지 않는다."""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import date

TOKEN_RE = re.compile(r"v1\.(\d{4}-\d{2}-\d{2})\.([1-9][0-9]{0,18})\.([a-f0-9]{32})", re.ASCII)


def session_token(secret: str, session_id: int, day: date) -> str:
    payload = f"v1.{day.isoformat()}.{session_id}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{payload}.{signature}"


def read_session_token(token: str, secret: str) -> tuple[int, date] | None:
    if not isinstance(token, str) or not (match := TOKEN_RE.fullmatch(token)):
        return None
    try:
        day = date.fromisoformat(match[1])
    except ValueError:
        return None
    session_id = int(match[2])
    return (session_id, day) if hmac.compare_digest(session_token(secret, session_id, day), token) else None
