# QR_check 실제 DB 설정 현황

- 프로젝트: `QR_check`
- 조직: `jsj03529's Org`
- 리전: 서울 (`ap-northeast-2`)
- 프로젝트 ID: `kmidwlwqzmnfktdchyux`
- API URL: `https://kmidwlwqzmnfktdchyux.supabase.co`
- 대시보드: https://supabase.com/dashboard/project/kmidwlwqzmnfktdchyux

## 실제 DB에 적용 완료

1. `create_attendance_with_daily_qr`: 회원, 활동일, 출석, 정기 일정 테이블과 활동일 자동 준비 RPC.
2. `index_attendance_member_lookup`: 회원별 출석 조회/외래키 인덱스.
3. `add_member_phone_last4`: 동명이인 확인용 `members.phone_last4`와 숫자 4자리 형식 제약.
4. `add_attendance_reporting_and_deadline_finalization`: 실제 출석률과 마감 후 결석 처리용 서버 전용 RPC.
5. `schedule_attendance_deadline_checks`: pg_cron `auto-absent` 작업을 1분 주기로 등록.

출석 마감은 각 `sessions.closes_at`입니다. 미출석자는 마감 후 결석으로 전환되며 DB에는 최대 1분 내 저장됩니다. 공결 입력 기능은 제공하지 않고 실제 출석만 출석률에 포함합니다. 누적률은 가입 후 이미 시작한 활동 중 선택 날짜까지의 회차를 대상으로 하며 진행 중인 활동도 포함합니다. 대상 회차가 없으면 비율 대신 `—`를 표시합니다. [Supabase Cron 안내](https://supabase.com/docs/guides/cron/quickstart).

실제 DB에서 임시 과거 활동 2회와 가상 회원 2명으로 자동 결석·중복 방지·실제 출석 보존·50% 누적률을 검증한 뒤 해당 검증 데이터만 롤백했습니다. Cron 실행 이력에서 `succeeded`도 확인했습니다. 사용자가 휴대폰으로 시험 중인 오늘 활동과 테스트회원 2명, 기존 출석은 유지했습니다.

4개 테이블에 RLS가 켜져 있으며 서버 역할만 접근하도록 구성했습니다. 익명/일반 로그인 역할은 활동일 준비 RPC를 실행할 수 없습니다. DB에서 서버 권한의 저장·조회, 동일 기기 중복 출석 거부, RPC 호출을 검증했습니다.

2026-10-30에는 로컬 FastAPI를 실제 Supabase에 연결해 내부 IP의 회원 화면에서 출석하고 관리자에 1명/100%가 반영되는 것을 확인했습니다. 서버를 종료·재시작한 후에도 출석 기록과 같은 확인번호가 유지됐으며, 다시 출석하면 중복 저장 없이 기존 확인번호를 보여줬습니다. 임시 검증 회원·활동일·출석만 삭제했습니다. 이후 사용자에게 확인한 정기 일정 2개와 발표용 활동일 1개를 등록했습니다. 실제 회원 명단과 출석 기록은 아직 비어 있습니다.

Security Advisor의 [RLS Enabled No Policy 안내](https://supabase.com/docs/guides/database/database-linter?lint=0008_rls_enabled_no_policy)는 이 서버 전용 접근 방식에서 예상되는 INFO입니다. 브라우저는 DB를 직접 조회하지 않고 FastAPI를 거칩니다. 신규 DB의 [미사용 인덱스 안내](https://supabase.com/docs/guides/database/database-linter?lint=0005_unused_index)도 실제 출석 데이터가 쌓이기 전에는 예상됩니다.

## 동명이인 확인 방식 변경

회원 화면은 동명이인에게 학번 대신 전화번호 뒤 4자리를 요청합니다. 회원 등록 시 `members.phone_last4`에 `0022`처럼 4자리 문자열을 입력합니다. 전체 전화번호는 저장하지 않습니다. 기존 회원의 값은 자동 추정하지 않으며, 값이 없거나 이름·뒤 4자리 모두 같은 회원이 있으면 운영진 확인이 필요합니다. 관리자 명단의 학번은 유지합니다.

새 출석은 별도 확인번호를 만들거나 응답·표시하지 않습니다. 기존 `attendance.confirm_code`와 기록은 호환용으로 유지합니다.

실제 Supabase의 임시 동명이인 2명으로 웹 출석을 검증했습니다. 잘못된 뒤 4자리는 거부되고 `0022`는 해당 회원의 출석으로 저장됐으며, 확인번호는 null이고 완료 화면에는 상태·이름만 표시됐습니다. 검증용 회원·활동일·출석은 정리했고 정기 일정 2개와 11월 2일 발표용 활동일은 유지했습니다. 자동 테스트 31개와 신규/기존 DB 업그레이드 반복 실행도 통과했습니다.

## 서버 키 설정 (완료)

사용자가 로컬 `.env`에 서버용 키를 입력했고, 네 테이블 조회와 활동일 자동 준비 RPC의 실제 연결 검증을 통과했습니다. 키 값은 문서·화면·로그·Git에 기록하지 않습니다. 아래 절차는 다른 환경에서 다시 설정할 때 참고합니다.

1. https://supabase.com/dashboard/project/kmidwlwqzmnfktdchyux/settings/api-keys 에 로그인합니다.
2. **Publishable and secret API keys** 탭에서 **Secret keys**를 확인합니다.
3. 기존 서버용 키를 복사하거나, 없다면 대시보드에서 새 서버용 키를 만듭니다. 이름 예: `qrcheck-server`.
4. 프로젝트 루트 `.env`의 `SUPABASE_SECRET_KEY=`에 `sb_secret_...` 키를 붙여넣고 저장합니다.
5. 프로젝트 URL은 이미 `.env`에 입력했습니다. `QR_SECRET`은 유지합니다. 키를 채팅이나 Git에 올리지 않습니다.

`sb_publishable_...` 공개 키는 이 서버용 키 대신 사용할 수 없습니다. 기존 API 키 탭의 `service_role` 키를 사용해야 한다면 `SUPABASE_SERVICE_ROLE_KEY=`에 입력할 수 있습니다.

입력 후 실제 연결 확인:

```powershell
.\.venv\Scripts\python.exe scripts/check_supabase.py
# 현재 검증 환경을 계속 사용할 경우:
.\.review\venv\Scripts\python.exe scripts/check_supabase.py
```

참고: [Supabase 서버용 키 안내](https://supabase.com/docs/guides/getting-started/api-keys).

## 일정과 시연

사용자가 확인한 일정으로 실제 DB 등록을 완료했습니다. 모든 시간은 한국 시간(`Asia/Seoul`)입니다.

| 구분 | 출석 허용 시간 | DB 등록 |
|---|---|---|
| 매주 월요일 | 18:30~20:30 | 정기 일정, 2026-10-30부터 적용 |
| 매주 수요일 | 18:30~20:30 | 정기 일정, 2026-10-30부터 적용 |
| 2026-11-02 발표 | 18:30~20:30 | 별도 활동일, 제목 `발표 시연` |

정기 일정은 종료일 없이 사용하며, 활동일에 서버를 켜고 QR 화면을 열면 오늘 활동일이 자동으로 준비됩니다. 발표일은 미리 등록했으므로 해당 날짜의 정기 활동일과 중복 생성되지 않습니다. DB 조회와 앱의 11월 2일 관리자 API 응답에서 `발표 시연` 활동일을 확인했습니다.

현재 포트 8003은 실제 Supabase 모드로 실행 중입니다. PC 관리자 화면은 http://127.0.0.1:8003/admin/, QR 화면은 http://127.0.0.1:8003/admin/qr.html 입니다. 휴대폰에서는 같은 와이파이/핫스팟에 연결해 QR에 들어 있는 http://192.168.0.10:8003 주소로 접속합니다. PC 내부 IP는 네트워크가 바뀌면 달라질 수 있으므로 재실행할 때 확인합니다.

오늘(2026-10-30, 금)은 정기 활동일은 아니지만 사용자의 휴대폰 테스트를 위해 `휴대폰 테스트 (임시)` 활동일을 준비했습니다. Vercel 배포를 실제 화면에서 검증하며 **15:40~16:40 KST**로 다시 열었습니다. 같은 이름 `테스트회원` 2명(뒤 4자리 `1111` / `0022`)과 사용자가 시험한 출석 기록은 유지합니다. 다음 정기 활동일인 11월 2일(월) 발표 시간은 18:30~20:30입니다.

관리자 `/admin/`의 **테스트·시연 시간 설정**에서 오늘 또는 이후 날짜의 시간을 조회·저장합니다. `PUT /api/admin/session-time`은 서버용 Supabase 클라이언트로 해당 날짜·ID의 시간과 `closed=false`만 수정합니다. 등록된 활동일이 없으면 새 테스트·시연 활동일을 삽입합니다. 기존 출석·활동 제목·매주 일정은 유지하며, 다른 날짜의 활동일을 덮어쓰지 않습니다. 마감된 오늘 활동을 다시 연 뒤에도 새로운 마감 시 자동 결석 처리됩니다. 로컬 개발/loopback/Host 제한과 쓰기 요청의 Origin 검사를 적용했습니다. 자동 테스트 50개 통과 후, 실제 화면 저장 → DB 재조회 → QR 접수 중 자동 전환과 기존 출석·정기 일정·발표 일정 보존을 확인했습니다.

새 관리자·QR UI 검증은 실제 Supabase에 연결한 포트 8004에서 완료했습니다. 현재 사용자 화면은 http://127.0.0.1:8004/admin/ 및 http://127.0.0.1:8004/admin/qr.html 입니다. 사용자가 직접 실행한 8003 서버에는 터미널에서 재시작하면 새 API가 적용됩니다. 8004 검증 서버는 사용자 확인용으로 유지했습니다.
