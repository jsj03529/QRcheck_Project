# Vercel 배포

휴대폰 화면(`/c`)과 Python 출석 API(`/api/checkin`)를 함께 배포합니다. Supabase는 기존 `QR_check` 프로젝트를 사용합니다. PC는 같은 DB와 QR 서명키를 사용해 관리자·시간 설정·QR 표시 화면을 실행합니다. 휴대폰과 PC에 각각 인터넷 연결이 있으면 다른 와이파이에서도 출석할 수 있습니다.

## 준비된 설정

- FastAPI 진입점: `app/main.py`의 `app`
- Python: `.python-version`의 3.12
- 리전: `vercel.json`의 서울 `icn1`
- 의존성: `requirements.txt`에 검증된 런타임 의존성 버전을 평탄하게 고정합니다. Vercel의 프레임워크 탐지 단계에서 포함 파일 파싱 오류가 나지 않게 `-c` 포함 구문을 사용하지 않습니다. `requirements.lock`은 개발/테스트 환경의 전체 버전 기록입니다.
- 배포 소스: `app/`의 실행 코드·템플릿·정적 파일과 런타임 설정만 포함
- `.env`, 가상환경, 테스트, 관리자 HTML, 문서, Git 파일은 업로드 대상에서 제외
- Vercel에서는 `DEV_MODE`·자동 내부 IP 감지를 끄고 Supabase 모드만 허용

2026-10-30 Vercel의 `ss-a49a/qrcheck`에 Production 배포를 완료했습니다. 운영 주소는 **https://qrcheck-beige.vercel.app** 입니다. 두 Secret은 사용자가 직접 등록했으며 값 조회·출력 없이 등록 유형과 대상 환경만 확인했습니다.

## 배포 검증 결과

| 항목 | 결과 |
| --- | --- |
| Target / Status | Production / READY |
| Deployment | `dpl_EJbhwgmqzFU6rgRFPkhXTXZhkAKT` |
| Framework / Region / Python | FastAPI / 서울 `icn1` / 3.12 |
| 소스 | `codex/session-qr-supabase`, 기준 커밋 `9ad1891` 이후 미커밋 작업 내용 포함 |
| 업로드 소스 SHA-256 | `6a6e842b0001475fc4676c8a28ee1de7063ce7699c81140b50fbf34c4cd7bc1b` |
| 빌드 | `Build Completed in /vercel/output [7s]`, `Deployment completed` |
| 공개 접속 | 운영 도메인 `/` HTTP 200, Vercel 로그인 리다이렉트 없음 |
| QR | PC가 서명한 오늘 QR HTTP 200, 잘못된 토큰 HTTP 400 |
| DB 연결 | 공개 화면/출석 API에서 등록되지 않은 검증 이름을 조회해 `not_found` 응답 및 UI 표시 확인. 출석 행 생성 없음 |
| 회원 정적 파일 | CSS·JS HTTP 200 |
| 관리자 / 비밀 파일 | 외부 관리자 화면·시간 설정 API HTTP 403, `/.env` HTTP 404 |
| 기기 쿠키 / 캐시 | 출석 경로 쿠키 Secure·HttpOnly, 응답 no-store |
| 자동 테스트 | 53개 통과, pip check 정상 |
| 실행 로그 | 배포 후 최근 15분 error/fatal 조건에 해당하는 로그 없음 |
| 추가 관측 설정 | 별도 Log Drain 없음. 지속 모니터링·알림은 이번 작업에 포함하지 않음 |

오늘 테스트 활동은 **15:40~16:40 KST**로 열어 두었습니다. 기존 테스트회원 두 명과 출석 기록, 월·수 정기 일정, 11월 2일 발표 일정은 유지했습니다. PC에서 지금 실행 중인 새 QR 화면은 **http://127.0.0.1:8004/admin/qr.html** 이며 QR 목적지가 운영 HTTPS 주소인지 확인했습니다. 로컬 `.env`의 공개 주소도 갱신했습니다. 이미 실행하던 이전 서버에는 재시작 전까지 이전 설정이 남을 수 있습니다.

## Production 환경변수

| 이름 | 값/설정 | 저장 형식 |
| --- | --- | --- |
| `DATA_BACKEND` | `supabase` | Config |
| `DEV_MODE` | `false` | Config |
| `AUTO_LOCAL_ADDRESS` | `false` | Config |
| `APP_TIMEZONE` | `Asia/Seoul` | Config |
| `REQUIRE_PHONE_LAST4` | 로컬과 동일 | Config |
| `PUBLIC_BASE_URL` | 실제 HTTPS 운영 도메인 | Config |
| `SUPABASE_URL` | 기존 Supabase 프로젝트 URL | Config |
| `SUPABASE_SECRET_KEY` | 로컬 서버와 같은 Supabase 서버용 키 | Secret |
| `QR_SECRET` | 로컬 PC와 같은 QR 서명키 | Secret |

두 Secret은 서버에서만 읽습니다. `.env` 파일 전체나 비밀키를 소스·정적 파일·채팅·CLI 인자에 넣지 않습니다. Production에만 설정하며 Preview에 운영 DB 키를 복제하지 않습니다. 기존 `SUPABASE_SERVICE_ROLE_KEY`를 쓰는 로컬 환경도 배포 시 서버용 키로 사용할 수 있습니다.

## 배포와 검증

1. 위 환경변수를 등록합니다. 에이전트가 로컬 비밀값을 Vercel에 전달하는 경우 해당 두 값과 대상 프로젝트에 대한 사용자 승인이 필요합니다.
2. Production으로 배포한 뒤 상태가 `READY`인지 확인합니다.
3. 운영 도메인에서 Vercel 로그인 없이 회원 화면이 열리는지 확인합니다. 배포별 검사 URL의 보호와 운영 도메인의 공개 범위를 구분합니다.
4. 관리자 화면·API가 외부에서 차단되고, QR 회원 화면·정적 파일·출석 API가 동작하는지 확인합니다.
5. 운영 도메인에서 실제 DB 조회를 확인하고, 성공·중복·시간 제한이 유지되는지 검증합니다. 자동 결석 처리는 기존 Supabase Cron이 계속 담당합니다.
6. 검증 완료 후 로컬 `.env`의 `PUBLIC_BASE_URL`을 운영 HTTPS 주소로 변경하고 PC 서버를 재시작합니다. 키와 QR 서명 방식은 유지합니다.

로컬 CMD에서 PC 관리자 실행 예시:

```cmd
powershell -NoProfile -File ".\start-local.ps1" -PublicBaseUrl https://qrcheck-beige.vercel.app -Port 8003
```

PC QR 주소는 `http://127.0.0.1:8003/admin/qr.html`입니다. 휴대폰은 PC 내부 IP 대신 QR에 들어간 HTTPS 배포 주소를 엽니다. 로컬 서버를 이미 실행 중이면 해당 터미널에서 Ctrl+C로 종료한 다음 다시 실행합니다.

Vercel CLI를 별도로 쓸 때는 계정 로그인과 올바른 팀/프로젝트 연결을 확인한 뒤 배포합니다. 저장소에 기록된 CLI 검증 버전은 65.8.0입니다. `.vercel/project.json`은 로컬 연결 정보이며 Git에 포함하지 않습니다.
