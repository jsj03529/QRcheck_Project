# QR 출석체크

휴대폰 기본 카메라로 컴퓨터의 오늘 QR을 스캔 → 이름 입력 → 출석 저장 → 관리자 출석률 자동 갱신.
FastAPI와 Supabase를 사용합니다. 프런트엔드 빌드는 필요 없습니다.

**발표·시연 설명은 [발표용 README](README_PRESENTATION.md)에 정리했습니다.** 이 문서는 설치와 개발·운영 설정을 설명합니다.

## 현재 배포와 바로 시연하기

회원 웹과 출석 API는 [Vercel 운영 사이트](https://qrcheck-beige.vercel.app)에 배포돼 있습니다. PC 관리자·QR 화면은 로컬에서 실행하며 같은 Supabase DB를 사용합니다. 휴대폰과 PC가 다른 와이파이여도 인터넷에 연결돼 있으면 됩니다.

설치와 `.env` 설정이 끝난 프로젝트 루트에서 실행합니다. Windows CMD에서도 같은 명령을 사용할 수 있습니다.

```cmd
powershell -NoProfile -File ".\start-local.ps1" -PublicBaseUrl https://qrcheck-beige.vercel.app -Port 8004
```

- PC QR: [http://127.0.0.1:8004/admin/qr.html](http://127.0.0.1:8004/admin/qr.html)
- PC 출석 관리·시간 설정: [http://127.0.0.1:8004/admin/](http://127.0.0.1:8004/admin/)
- 휴대폰: PC 화면의 오늘 QR을 기본 카메라로 스캔합니다. QR에는 배포 사이트의 `/c?t=...` 출석 링크가 들어 있습니다.

배포 사이트의 첫 주소(`/`)는 QR을 스캔하라는 안내 화면입니다. 출석 폼은 QR 링크로 열립니다. 같은 포트의 서버가 이미 실행 중이면 새 서버를 시작하지 않고 브라우저만 엽니다. 시연 중에는 PC 관리자 서버 터미널을 켜둡니다.

## 활동일별 자동 QR

- QR URL은 활동일 ID·날짜와 서버 비밀값으로 서명합니다. 다음 활동일에는 URL/QR이 달라집니다.
- 관리자 QR 화면은 10초마다 갱신합니다. 날짜가 바뀌면 새 QR로 교체합니다.
- 지난 활동일·다른 회차·조작한 QR과 출석 시간 밖의 요청을 거절합니다. 화면을 열어 두었어도 제출 시 다시 검사합니다.
- 정기 요일·시간은 `weekly_schedules`에 한 번 등록합니다. 해당 요일에 서버를 조회하면 DB가 오늘 활동일을 한 번만 준비합니다. 화면을 켜 놓으면 자동 갱신 요청으로 준비됩니다. 서버가 꺼져 있으면 QR을 제공할 수 없습니다.
- 별도로 등록된 `sessions` 활동일이 우선입니다. 발표 등 일회성 활동일도 사용할 수 있습니다.
- 기존 `qr_slot` 열은 DB 호환을 위해 남아 있지만 QR 선택에는 사용하지 않습니다. 기존 고정 QR 3장은 더 이상 사용할 수 없습니다.

## 1. 설치와 비밀값 설정

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements.lock pytest httpx
.\.venv\Scripts\python.exe scripts/init_env.py
```

생성된 `.env`를 편집합니다. 기존 `.env`는 덮어쓰지 않습니다.

```dotenv
DATA_BACKEND=supabase
SUPABASE_URL=https://프로젝트.supabase.co
SUPABASE_SECRET_KEY=서버용-Secret-key
# 또는 SUPABASE_SERVICE_ROLE_KEY=기존-service_role-키
QR_SECRET=init_env.py가-자동으로-만든-값-유지
PUBLIC_BASE_URL=
APP_TIMEZONE=Asia/Seoul
DEV_MODE=false
```

Supabase 서버 키는 Python 서버에만 보관합니다. 브라우저 코드나 Git에는 넣지 않습니다. `.env`는 Git에서 제외되어 있습니다. `QR_SECRET`은 32글자 이상이며 서버 재시작 후에도 유지해야 합니다. 연결 설정이 없거나 잘못되면 메모리 모드로 조용히 전환하지 않고 실행을 중단합니다.

공식 참고: [Supabase API 키](https://supabase.com/docs/guides/getting-started/api-keys), [Python RPC](https://supabase.com/docs/reference/python/rpc).

## 2. Supabase 테이블 준비

Supabase SQL Editor에서 순서대로 실행합니다.

1. `sql/schema.sql`: 회원·활동일·출석 테이블과 RLS. 이미 적용했다면 생략할 수 있습니다.
2. `sql/weekly_qr.sql`: 정기 요일 설정, 오늘 활동일 준비 함수, 같은 기기 동시 출석 방지 제약.
3. `sql/phone_last4.sql`: 기존 DB에 동명이인 확인용 전화번호 뒤 4자리 필드를 추가합니다. 새 DB에도 재실행할 수 있습니다.
4. `sql/attendance_reporting.sql`: 마감 후 결석 저장과 실제 출석 기준 누적 출석률 RPC.
5. `sql/auto_absent.sql`: pg_cron을 활성화하고 1분마다 자동 결석 처리. PC 서버가 꺼져 있어도 DB가 실행합니다.

기존 회원·출석을 지우는 SQL은 없습니다. 기존 데이터에 같은 기기 중복 출석이 있으면 2번의 unique index 생성이 실패합니다. 그 경우 중복 기록을 먼저 검토해야 하며 자동으로 삭제하지 않습니다.

```powershell
.\.venv\Scripts\python.exe scripts/check_supabase.py
```

실제 회원은 Supabase `members`에 `name`, `student_id`(관리자 명단용), `phone_last4`(전화번호 뒤 4자리), `is_active=true`로 등록합니다. 이름에는 공백을 넣지 않습니다. `phone_last4`는 `0022`처럼 앞자리 0을 포함한 정확히 4자리 문자열이며 전체 전화번호는 저장하지 않습니다. 동명이인은 이 값이 있어야 구분할 수 있고, 이름과 뒤 4자리까지 같으면 운영진에게 확인을 요청합니다. 예시 가상 회원이 필요할 때만 `sql/seed_example.sql`을 실행합니다.

## 3. 매주 정기 출석 설정

현재 `QR_check`에는 **매주 월·수 18:30~20:30** 정기 일정이 등록돼 있습니다. 2026-10-30부터 종료일 없이 적용되며 Asia/Seoul 기준입니다. 다른 환경에 같은 일정을 등록하거나 시간을 변경하려면 아래 명령을 사용합니다. 월=1, 화=2, … 일=7입니다.

```powershell
.\.venv\Scripts\python.exe scripts/configure_schedule.py --weekday 1 --opens 18:30 --closes 20:30 --title '동아리 활동'
.\.venv\Scripts\python.exe scripts/configure_schedule.py --weekday 3 --opens 18:30 --closes 20:30 --title '동아리 활동'
```

같은 요일을 다시 지정하면 그 요일의 정기 설정을 수정합니다. `--starts YYYY-MM-DD`, `--ends YYYY-MM-DD`로 적용 기간을 정할 수 있습니다. 이미 만들어진 활동일은 이 명령으로 바꾸지 않습니다.

2026-11-02 발표용 활동일도 **18:30~20:30**, 제목 `발표 시연`으로 등록돼 있습니다. 다른 환경에서 등록하거나 별도 시연일을 추가하려면:

```powershell
.\.venv\Scripts\python.exe scripts/configure_schedule.py --demo-today
# 특정 날짜의 발표용 활동일:
.\.venv\Scripts\python.exe scripts/configure_schedule.py --session-date 2026-11-02 --opens 18:30 --closes 20:30 --title '발표 시연'
# 발표일 하루 전체를 허용한다고 정한 경우:
.\.venv\Scripts\python.exe scripts/configure_schedule.py --session-date 2026-11-02 --all-day --title '발표 시연'
```

`--demo-today`는 오늘 00:00~23:59:59의 발표 활동일을 준비합니다. `--session-date`는 지정일의 활동일을 미리 등록합니다. 이미 해당 날짜의 활동일이 있으면 덮어쓰지 않으므로 실제 등록 시간을 확인하세요.

이미 등록된 발표 시간은 Python 상수가 아니라 Supabase `sessions` 테이블의 해당 날짜 행에 저장돼 있습니다. `date=2026-11-02` 행의 `opens_at`, `closes_at`이 발표 출석 시작·마감입니다. 현재 값은 한국 시간 `2026-11-02T18:30:00+09:00`, `2026-11-02T20:30:00+09:00`입니다. 정기 시간은 `weekly_schedules`의 `weekday`, `opens_local`, `closes_local`에서 관리합니다. 정기 시간 변경은 이미 생성된 발표 활동일을 수정하지 않습니다.

테스트·발표 시간은 PC 관리자 화면 `/admin/`의 **테스트·시연 시간 설정**에서도 바꿀 수 있습니다. 날짜와 한국 시간 시작·마감을 입력한 뒤 **시간 저장**을 누르면 실제 Supabase `sessions`에 반영됩니다. **지금부터 1시간 입력**은 오늘 시간을 채우는 버튼이며 저장을 눌러야 적용됩니다. 오늘 또는 이후 날짜만 설정하며, 같은 날 시작보다 늦은 마감 시간을 사용합니다. 아직 활동일이 없으면 `테스트·시연` 활동을 만들고, 기존 활동은 ID·제목·출석 기록을 유지하며 시간과 마감 처리 여부만 갱신합니다. 매주 월·수 일정은 변경하지 않습니다. 이미 마감한 오늘 활동을 다시 열면 미출석자는 출석할 수 있고 새 마감 뒤 자동 결석 처리됩니다. 기존 출석·기기 중복 제한은 유지하므로 같은 회원의 반복 출석을 초기화하는 기능은 아닙니다. 날짜별 테스트 활동도 출석률 집계 대상입니다.

## 4. 공개 배포를 사용하지 않는 LAN 시연

현재 발표 구성은 위의 Vercel 공개 주소를 사용합니다. 아래는 LAN으로 직접 연결할 때의 대안입니다. 컴퓨터와 휴대폰을 같은 와이파이 또는 핫스팟에 연결하고 `-PhoneHost`에 실제 PC의 IPv4 주소를 지정합니다. Supabase를 쓰므로 컴퓨터의 인터넷 연결도 필요합니다.

```powershell
.\start-local.ps1 -PhoneHost 192.168.0.10
# 포트 변경:
.\start-local.ps1 -PhoneHost 192.168.0.10 -Port 8003
```

스크립트는 컴퓨터의 IPv4 주소로 `PUBLIC_BASE_URL`을 설정하고 서버를 `0.0.0.0`에 바인딩합니다. IP를 자동 감지한 경우 `AUTO_LOCAL_ADDRESS=true`가 켜지며, QR을 조회할 때마다 현재 기본 네트워크 경로의 IP를 다시 확인합니다. 와이파이가 바뀌면 다음 화면 갱신(최대 약 10초)에 새 주소의 QR로 교체됩니다. 네트워크 주소를 확인할 수 없으면 이전 QR을 계속 표시하지 않습니다. 관리자 화면은 여전히 localhost 직접 접속만 허용합니다.

`-PhoneHost`로 IP를 직접 지정하면 주소는 고정됩니다. 공개 도메인·HTTPS 주소와 `DEV_MODE=false`인 공개 서버는 자동 변경하지 않습니다. Python을 직접 실행할 때는 로컬 `.env`의 `AUTO_LOCAL_ADDRESS=true`와 `DEV_MODE=true`로 같은 동작을 사용할 수 있습니다.

`DEV_MODE=true`로 실행하면 Uvicorn 실행 완료 로그에도 클릭 가능한 `PC QR`, `PC admin`, `Phone` 주소가 표시됩니다. 실제 바인딩은 그대로 유지하므로 휴대폰 접속도 가능합니다. 로그 주소 변경은 서버를 재시작한 뒤 적용됩니다.

1. PC: `http://127.0.0.1:8000/admin/qr.html`을 열어 QR을 띄웁니다.
2. 휴대폰: 기본 카메라로 PC의 QR을 스캔하고 표시된 웹 주소를 엽니다.
3. 휴대폰: DB에 등록된 이름으로 출석합니다. 동명이인이면 전화번호 뒤 4자리를 입력합니다. 성공 화면에는 이름과 출석 완료 상태만 표시하며 별도 확인번호를 발급하지 않습니다.
4. PC: `http://127.0.0.1:8000/admin/`에서 출석·출석률이 10초 이내에 반영되는지 확인합니다.

카드와 표는 모두 선택한 날짜 기준입니다. 미출석은 활동일의 `closes_at`을 지난 뒤 결석으로 바뀌며 실제 DB 기록은 최대 1분 내 자동 저장됩니다. 이미 저장된 출석은 유지됩니다. 공결 입력 기능은 제공하지 않고 실제 `present` 기록만 출석으로 인정합니다.

선택일 출석률은 실제 출석 인원 / 대상 회원 수입니다. 회원별 누적 출석률은 선택 날짜까지 가입 후 시작한 활동의 실제 출석 회차 / 대상 활동 회차이며 진행 중인 활동도 포함합니다. 가입 전에 끝난 활동과 아직 시작하지 않은 활동은 제외하고, 대상 활동이 없으면 `—`로 표시합니다. QR 화면에는 QR·날짜·출석 시간 안내만 표시하며 주소·다운로드·인쇄 버튼은 없습니다.

휴대폰에 `localhost`나 `127.0.0.1`을 입력하면 PC가 아니라 휴대폰 자신을 가리킵니다. QR에는 `http://컴퓨터IP:포트/c?t=...`가 들어가야 합니다. 같은 네트워크인데 연결되지 않으면 게스트 와이파이의 기기 간 통신 차단과 Windows 방화벽의 Python 사설 네트워크 허용을 확인하세요. 실행 스크립트는 방화벽 설정을 변경하지 않습니다. IP 자동 감지 모드에서는 재시작 없이 주소가 갱신되며, 수동 `-PhoneHost` 모드에서는 새 주소로 다시 실행합니다. 출석 허용 시간은 DB 일정대로 유지되며 IP 변경으로 연장되지 않습니다.

DB 없이 UI만 확인하려면 명시적으로 데모를 선택합니다. 데모 회원은 김준혁 20231234, 이서연 20230001, 김민수 20221111/20242222, 박지훈 20213333이며 서버 종료 시 기록이 사라집니다.

```powershell
.\start-local.ps1 -Demo
```

## 5. Vercel 공개 배포와 PC 관리자

Python/FastAPI를 실행할 수 있는 서버에 배포하고 `DATA_BACKEND=supabase`, `DEV_MODE=false`, `PUBLIC_BASE_URL=https://공개출석주소`로 설정합니다. Vercel 배포 설정은 `vercel.json`, Python 버전은 `.python-version`, 업로드할 파일은 `.vercelignore`에 정의했습니다. 배포 절차와 서버 환경변수는 [Vercel 배포 문서](docs/VERCEL_DEPLOYMENT.md)를 참고하세요. 운영진 PC에서는 같은 DB와 같은 `QR_SECRET`을 사용하고 **공개 출석 주소**를 `PUBLIC_BASE_URL`에 지정하여 localhost 관리자만 실행할 수 있습니다.

```powershell
.\start-local.ps1 -PublicBaseUrl https://qrcheck-beige.vercel.app -Port 8004
```

로컬 `.env`의 `PUBLIC_BASE_URL`에 HTTPS 배포 주소가 저장돼 있으면 `start-local.ps1`이 자동으로 사용합니다. 이 모드에서는 휴대폰과 PC의 와이파이가 달라도 됩니다. 휴대폰 출석 서버는 Vercel에서 실행되며, PC 서버는 관리자·시간 설정·QR 표시 용도로 켜둡니다. `-PhoneHost`를 명시하면 LAN 시연 주소를 사용하고, `-Demo`는 기존 메모리/LAN 데모를 사용합니다.

관리자 화면에는 외부 공개용 로그인 기능이 없습니다. 공개 회원 서버에서 `DEV_MODE=true`로 관리자 접근을 열지 않습니다.

## QR 파일이 따로 필요한 경우

```powershell
.\.venv\Scripts\python.exe scripts/make_qr_url.py --base https://공개출석주소 --out qr
# 이미 등록된 특정 활동일:
.\.venv\Scripts\python.exe scripts/make_qr_url.py --date 2026-11-05 --base https://공개출석주소 --out qr
```

출력 파일은 `qr/qr-YYYY-MM-DD.svg`입니다. 매주 화면에 띄울 때는 이 명령을 실행할 필요가 없습니다.

## 검증

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

자동 테스트는 별도의 메모리 저장소와 가짜 DB 응답을 사용하며 실제 Supabase를 변경하지 않습니다. 실제 연결은 `scripts/check_supabase.py`, 실제 저장은 휴대폰 출석 후 관리자 조회와 서버 재시작 후 재조회로 확인합니다.

자세한 코드 흐름은 `docs/코드설명.md`, 관리자 구조는 `admin-pages/README.md`를 참고하세요.
