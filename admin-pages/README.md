# 운영진 화면 프로토타입

기존 디자인을 유지한 HTML/CSS/JavaScript 운영진 화면입니다. 이제 회원 출석과 같은 FastAPI 서버 및 저장소를 조회합니다. 별도 프런트엔드 빌드는 필요하지 않습니다. 메모리 데모에서는 Supabase 연결이 필요 없으며, 데이터는 브라우저 새로고침이 아닌 서버 재시작 시 초기화됩니다.

## 실행

프로젝트 루트의 PowerShell에서:

```powershell
$env:DATA_BACKEND='memory'
$env:DEV_MODE='true'
$env:SUPABASE_URL=''
$env:SUPABASE_SERVICE_ROLE_KEY=''
$env:QR_SECRET='local-demo-only'
$env:QR_SLOTS='3'
$env:APP_TIMEZONE='Asia/Seoul'
$env:REQUIRE_STUDENT_ID='false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --no-proxy-headers
```

가상환경이 없다면 기존 프로젝트 README의 Python 환경 및 requirements 설치를 먼저 진행하세요. 기존 정적 미리보기용 `serve.cjs`는 보존하지만 API 통합 화면 실행에는 사용하지 않습니다.

```powershell
# 프로젝트 루트에서 테스트 (pytest 설치 필요)
.\.venv\Scripts\python.exe -m pytest -q
```

브라우저에서 http://127.0.0.1:8001/admin/ 을 엽니다. QR 화면은 http://127.0.0.1:8001/admin/qr.html 입니다. 기존 회원 테스트 QR은 http://127.0.0.1:8001/dev/qr 입니다. 서버 종료는 터미널에서 Ctrl+C를 누릅니다. ES 모듈을 사용하므로 HTML 파일을 더블클릭하지 말고 FastAPI 서버로 실행하세요. 메모리 모드는 저장소 공유를 위해 단일 서버 프로세스로 실행하세요.

## 화면 확인

- 기존 FastAPI 데모 회원 5명을 조회합니다. 초기 출석 기록은 없습니다.
- 기존 데모 활동일을 조회하며, 활동일이 없는 날짜는 '활동 없음'으로 표시합니다. 과거 조회만으로 새 활동일을 만들지 않습니다.
- 상단 통계는 항상 오늘 기준입니다. 표와 하단 집계는 선택한 날짜 기준입니다.
- 검색, 날짜, 상태 필터는 동시에 적용됩니다. 테스트 QR에서 이름 '김준혁'으로 출석하면 관리자 화면에 반영됩니다.
- 10초마다 API를 자동 조회합니다. 새로고침 버튼은 즉시 다시 조회하며 검색·필터는 유지됩니다.
- 출석(present), 기록 없는 미출석(pending), 결석(absent), 공결(excused)을 구분합니다. 상단 오늘 미출석은 pending만 집계합니다. 활동일이 없으면 출석률과 미출석은 '—'입니다.
- 마감 후 기록이 없어도 조회 기능이 결석을 자동 생성하지 않습니다. 실제 DB의 자동 결석은 기존 sql/auto_absent.sql 담당이며 메모리 모드에는 cron이 없습니다.
- 오늘 활동일의 QR 번호에 맞는 이미지를 서버가 생성합니다. 활동일이 없으면 안내를 표시하고 다운로드를 비활성화합니다.
- QR 이미지(SVG) 다운로드와 인쇄를 지원합니다. localhost QR은 이 컴퓨터에서만 접속할 수 있습니다.

## 연동 교체 지점

| 파일 | 역할 |
|---|---|
| `js/config.js` | 기존 정적 QR 설정 보존. 현재 통합 화면에서는 미사용 |
| `js/data.js` | FastAPI 관리자 API 조회 어댑터 |
| `js/auth.js` | 기존 진입 지점 보존. 실제 접근 제한은 app/admin.py에서 수행 |
| `js/admin.js` | 조회, 검색, 상태 필터, 집계와 표 렌더링 |
| `js/qr.js` | QR 이미지 표시, 다운로드, 인쇄 |

현재 QR은 서버의 오늘 활동일과 qr_slot을 사용하므로 별도 이미지 경로 설정이 필요하지 않습니다. QR_SECRET과 Supabase 비밀 키는 서버에만 둡니다. QR에 필요한 완성된 출석 URL과 토큰은 표시되지만 비밀 키 자체는 전달하지 않습니다. 개인정보, Supabase 비밀 키, 관리자 키는 이 폴더에 넣지 마세요.

`GET /api/admin/attendance?date=YYYY-MM-DD`는 선택일의 session, rows, counts를 반환합니다. `GET /api/admin/summary`는 오늘 집계, `GET /api/admin/qr`는 오늘 QR 정보, `GET /api/admin/qr.svg`는 QR 이미지입니다. 날짜는 활동일 기준이며 출석 시간은 checked_at을 Asia/Seoul로 변환합니다. 현재 활동 회원(is_active=true) 기준 조회이므로 과거 재적 명단 복원은 지원하지 않습니다. 확인번호와 기기 ID는 관리자 조회에서 제외합니다.

운영진 인증 구현 전까지 관리자 화면·API·이미지는 DEV_MODE=true이고 직접 연결한 loopback 클라이언트 및 localhost Host일 때만 허용합니다. Forwarded 헤더가 있으면 거절하며, 프록시를 통하지 않는 로컬 테스트 전용입니다. DEV_MODE=false에서는 403으로 차단합니다. 공개 운영 전에는 서버 인증·권한 검사를 구현해야 합니다.
