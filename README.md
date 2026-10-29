# QR 출석체크: 출석 페이지 (준혁 담당)

동아리실 QR을 휴대폰으로 찍으면 넘어오는 **출석 페이지**를 담은 파이썬(FastAPI) 사이트예요.
이름을 넣고 출석하기를 누르면 출석이 저장되고 4자리 번호표가 떠요. DB에 같은 이름이 있으면 학번 칸이 나타나요.
휴대폰 화면 기준으로 만들었어요.

코드가 처음이면 **[docs/코드설명.md](docs/코드설명.md)** 부터 읽어 주세요. 팀 분담, 출석 한 번이 처리되는 흐름, 파일별 역할이 정리돼 있어요.

## 데모

설치 없이 휴대폰으로 눌러볼 수 있는 데모: **[QR 출석체크 데모](https://claude.ai/artifact/E1B3fCkpRJJA95yW2vHijy)**

예시 데이터로 브라우저 안에서만 돌아가는 화면이라 실제 DB에는 아무것도 저장되지 않아요.

## 팀 분담

| 담당 | 할 일 | 이 저장소와 연결되는 지점 |
|---|---|---|
| 준혁 | QR 찍은 뒤 넘어오는 출석 페이지 (이름, 같은 이름이면 학번, 출석 버튼) | 이 저장소 |
| 형주 | 관리자 출석 확인 페이지, QR 보여주는 페이지 | `attendance` 테이블 읽기, 오늘 QR 번호는 `sessions.qr_slot` |
| 선주 | DB와 웹 연결, 배포, 링크 전달 | `sql/schema.sql`, `app/repo.py`, `.env` |
| 민균 | QR 3개 만들기 | `scripts/make_qr_url.py`로 뽑은 주소 3개 |

## 화면

| 주소 | 내용 |
|---|---|
| `/c?t=토큰` | 출석 페이지: 이름 → (같은 이름이 있으면 학번) → 출석하기 → 4자리 번호표 |
| `/` | QR 없이 들어왔을 때 안내 |
| `/dev/qr` | 개발용 테스트 QR (`DEV_MODE=true`일 때만 열림) |

QR 찍는 화면은 따로 없어요. 휴대폰 기본 카메라로 QR을 찍으면 바로 출석 페이지가 열려요.

출석 페이지에서 막히는 경우: 활동일이 아님, 출석 시간이 아님, 지난 활동일 QR, 출석용이 아닌 QR, 등록 안 된 이름, 학번이 맞지 않음,
이 휴대폰으로 오늘 다른 사람이 이미 출석함, 이 이름이 다른 휴대폰으로 이미 출석함(번호는 안 보여줌).

## QR 3장 돌려쓰기

QR은 1번·2번·3번 세 장을 한 번 만들어 두고 활동일마다 번갈아 써요.

```
1번째 활동일 → 1번 QR,  2번째 → 2번 QR,  3번째 → 3번 QR,  4번째 → 다시 1번 ...
```

오늘이 몇 번 QR인지는 Supabase `sessions` 테이블의 `qr_slot` 칸에 적혀 있어요.
오늘 번호가 아닌 QR을 찍으면 "지난 활동일 QR이에요" 안내가 뜨고 출석이 안 돼요.

### QR 3개 만들 때 (민균님)

배포 링크 하나로 QR 3개를 만들면 세 개가 모두 같은 QR이 돼요. 각 QR에는 **토큰이 다른 주소**를 넣어야 해요.
배포 후 아래 스크립트로 주소 3개를 뽑아서 쓰면 돼요.

```bash
# .env에 QR_SECRET을 서버와 같은 값으로 넣고
python scripts/make_qr_url.py --base https://배포주소
python scripts/make_qr_url.py --base https://배포주소 --out qr   # qr/qr-1.svg ~ qr-3.svg 저장
```

- 주소 형식: `https://배포주소/c?t=<토큰>`
- n번 토큰 = `HMAC-SHA256(QR_SECRET, "slot<n>")`의 16진수 앞 20글자 (`app/tokens.py`의 `slot_token`)
- `QR_SECRET`은 단톡방에 올리지 말고 따로 전달. 이 값이나 배포 주소가 바뀌면 QR 3장을 새로 뽑아야 해요.

## 1. 데모 모드로 바로 실행 (Supabase 없이)

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- 브라우저에서 `http://localhost:8000/dev/qr` → 테스트용 QR 3장이 나오고, 오늘 쓰는 번호가 크게 보여요.
- 데모 회원: 김준혁 20231234, 이서연 20230001, 김민수 20221111, 김민수 20242222(같은 이름), 박지훈 20213333
- 서버를 끄면 데이터가 사라져요.

### 휴대폰으로 찍어보기

컴퓨터와 휴대폰이 같은 와이파이에 있어야 해요.

1. 컴퓨터 IP 확인 (Mac: `ipconfig getifaddr en0`)
2. 컴퓨터 브라우저에서 `http://컴퓨터IP:8000/dev/qr` 열기
3. 휴대폰 카메라로 QR 찍기

`localhost`로 열면 QR 안 주소도 localhost가 돼서 휴대폰에서 안 열려요. 이때는 화면에 빨간 안내가 떠요.

## 2. Supabase 연결 (선주님)

1. Supabase SQL Editor에서 순서대로 실행
   - `sql/schema.sql`: 테이블 3개 (`members`, `sessions`, `attendance`) + RLS
   - `sql/seed_example.sql`: 테스트 회원과 오늘 활동일(1번 QR). 맨 아래에 몇 주치 활동일을 QR 번호 자동 배정으로 만드는 예시도 있어요.
   - `sql/auto_absent.sql`: 출석 마감 후 미출석자 자동 결석 (먼저 Database > Extensions에서 `pg_cron` 켜기)
2. `.env` 수정
   ```
   DATA_BACKEND=supabase
   SUPABASE_URL=https://xxxx.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=...
   QR_SECRET=팀에서-정한-값
   DEV_MODE=false
   ```
3. 서버 재시작

`service_role` 키는 서버 `.env`에만 두고 GitHub에 올리지 마세요 (`.gitignore`에 `.env` 포함).
테이블은 RLS만 켜고 정책을 안 만들어서, 브라우저에서 anon 키로는 아무것도 못 읽고 못 써요. 모든 읽기·쓰기는 서버를 거쳐요.

## 설정 (.env)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `DATA_BACKEND` | `memory` | `memory`(데모) 또는 `supabase` |
| `QR_SECRET` | `change-me` | QR 3개 만들 때와 같은 값 |
| `QR_SLOTS` | `3` | 돌려쓰는 QR 장수 |
| `REQUIRE_STUDENT_ID` | `false` | `true`면 같은 이름이 없어도 항상 학번 입력 |
| `DEV_MODE` | `false` | `true`면 `/dev/qr`, `/docs` 열림. 배포할 땐 `false` |

## 폴더 구조

```
app/
├── main.py       # 주소(라우트)와 화면 연결
├── service.py    # 출석 규칙
├── repo.py       # 데이터 저장소 (SupabaseRepo / 데모용 MemoryRepo)
├── tokens.py     # QR 3장 토큰
├── config.py     # .env 읽기
├── templates/    # checkin, message, dev_qr, base
└── static/       # style.css, checkin.js
scripts/make_qr_url.py   # QR 3장 주소·SVG 만들기
sql/                     # schema, auto_absent, seed_example
tests/                   # pytest
```

## 테스트

```bash
pip install pytest httpx
pytest -q
```

## 같이 작업하기

- 각자 개인 브랜치(예: `junhyeok`)에서 작업하고, `main`에는 Pull Request로 합쳐 주세요.
- push나 PR을 올리면 GitHub Actions가 `pytest`를 자동으로 돌려요 (`.github/workflows/test.yml`).
- `.env`는 `.gitignore`에 들어 있어서 올라가지 않아요. 비밀값(`QR_SECRET`, Supabase 키)은 팀 내부에서 따로 전달해 주세요.
