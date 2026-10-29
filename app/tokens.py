"""
[tokens.py] QR 3장에 들어갈 토큰 만들기·확인하기

■ QR 3장 돌려쓰기
  QR은 1번·2번·3번 세 장을 한 번 만들어 두고, 활동일마다 번갈아 쓴다.
      1번째 활동일 → 1번 QR, 2번째 → 2번 QR, 3번째 → 3번 QR, 4번째 → 다시 1번 ...
  오늘이 몇 번 QR인지는 Supabase sessions 테이블의 qr_slot 칸에 적혀 있다.

■ QR 안에 들어가는 주소
      https://<회원 화면 주소>/c?t=<토큰>
  예) https://club-checkin.onrender.com/c?t=c84f72e720b54bb8dd4d

■ 토큰을 왜 이렇게 복잡하게 만들까?
  주소가 ?q=1, ?q=2 처럼 단순하면, 1번 QR만 보고도 2번·3번 주소를 짐작해서
  동아리실에 없어도 출석할 수 있다. 그래서 비밀값(QR_SECRET)을 섞어서 만든다.
  비밀값을 모르는 사람은 다른 번호의 토큰을 만들 수 없다.

■ HMAC이 뭔가요?
  "비밀값 + 메시지"를 섞어서 고정 길이의 지문(해시)을 만드는 방법이다.
  같은 비밀값·같은 메시지면 항상 같은 결과가 나오고, 비밀값을 모르면 결과를 예측할 수 없다.
  여기서는 메시지로 "slot1", "slot2", "slot3"을 쓴다.

QR 담당도 이 파일을 그대로 복사해서 쓰면 된다 (파이썬 기본 라이브러리만 사용).
"""
from __future__ import annotations

import hashlib
import hmac


def slot_token(secret: str, slot: int) -> str:
    """
    n번 QR에 들어갈 토큰을 만든다.

    secret: .env의 QR_SECRET (QR 담당과 같은 값)
    slot:   QR 번호 (1, 2, 3)
    반환:   20글자짜리 16진수 문자열 (예: "c84f72e720b54bb8dd4d")
    """
    return hmac.new(secret.encode(), f"slot{slot}".encode(), hashlib.sha256).hexdigest()[:20]


def find_slot(token: str, secret: str, slots: int) -> int | None:
    """
    주소에 붙어 온 토큰이 몇 번 QR 것인지 알아낸다.

    1번부터 slots번까지 토큰을 하나씩 만들어 보고 같은 게 있으면 그 번호를 돌려준다.
    어느 QR 것도 아니면 None (= 아무렇게나 만든 주소이거나 비밀값이 다름).
    """
    if not token:
        return None
    for slot in range(1, slots + 1):
        # compare_digest: 문자열을 비교하는 시간이 항상 같아서, 비교 시간으로 정답을 추측하는 공격을 막는다.
        if hmac.compare_digest(slot_token(secret, slot), token):
            return slot
    return None
