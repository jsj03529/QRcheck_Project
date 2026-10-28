# 운영진 화면 프로토타입

기존 프로젝트 파일과 분리한 HTML/CSS/JavaScript 데모입니다. 설치, 빌드, Supabase 연결이 필요하지 않습니다. 모든 회원 정보는 가상 데이터이며 변경 내용은 새로고침하면 초기화됩니다.

## 실행

프로젝트 루트의 PowerShell에서:

```powershell
node admin-pages/serve.cjs
```

또는 Python이 설치된 환경에서:

```powershell
python -m http.server 8000 --bind 127.0.0.1 --directory admin-pages
```

브라우저에서 http://127.0.0.1:8000/index.html 을 엽니다. QR 화면은 http://127.0.0.1:8000/qr.html 입니다. 서버 종료는 터미널에서 Ctrl+C를 누릅니다. ES 모듈을 사용하므로 HTML 파일을 더블클릭하지 말고 HTTP 서버로 실행하세요.

## 화면 확인

- 초기 회원 12명, 오늘 출석 8명, 미출석 4명입니다.
- 오늘을 포함한 최근 7일은 출석 예시가 있습니다. 그 이전 날짜는 모두 미출석입니다.
- 상단 통계는 항상 오늘 기준입니다. 표와 하단 집계는 선택한 날짜 기준입니다.
- 검색, 날짜, 상태 필터는 동시에 적용됩니다. 테스트 출석 추가는 선택한 날짜의 첫 미출석 회원에 출석을 기록합니다.
- 테스트 출석 추가 시 `attendance:changed` 이벤트로 자동 갱신됩니다. 새로고침 버튼은 데이터 어댑터를 다시 조회합니다.
- QR 설정 전에는 안내 카드가 표시됩니다. 다운로드는 비활성화되며 인쇄는 안내 화면을 출력합니다.
- QR 설정 후 다운로드와 인쇄를 확인하고 휴대전화로 실제 연결 주소를 검증하세요.

## 연동 교체 지점

| 파일 | 역할 |
|---|---|
| `js/config.js` | 공개 배포 주소와 QR 이미지 경로 |
| `js/data.js` | 임시 데이터, `load()` 조회와 출석 변경 이벤트 |
| `js/auth.js` | 데모 진입 처리. 실제 인증·권한 검사는 서버에서 구현 필요 |
| `js/admin.js` | 조회, 검색, 상태 필터, 집계와 표 렌더링 |
| `js/qr.js` | QR 이미지 표시, 다운로드, 인쇄 |

QR 설정 예시: `attendanceUrl`에 최종 HTTPS 출석 URL, `qrImagePath`에 `assets/attendance-qr.png`처럼 **HTML 기준 상대 경로**를 넣고 해당 이미지 파일을 추가합니다. QR 이미지는 자동 생성되지 않으며 URL과 이미지의 일치는 팀에서 확인해야 합니다. 외부 이미지 다운로드에는 해당 서버의 CORS 허용이 필요합니다. 개인정보, Supabase 비밀 키, 관리자 키는 이 폴더에 넣지 마세요.

추후 `attendanceRepository.load()`가 `{ members: [{ id, name, studentId }], records: [{ memberId, date: 'YYYY-MM-DD', time: 'HH:mm:ss' }] }`를 반환하도록 서버 어댑터로 교체합니다. 날짜와 시간은 Asia/Seoul 기준으로 정규화합니다. 서버에서는 운영진 인증, 접근 권한, 중복 기록 처리와 조회 실패 처리를 구현해야 합니다. 신규 기록 구독 또는 폴링에서 `attendance:changed` 이벤트를 발생시키면 현재 화면의 필터를 유지한 채 다시 조회합니다.
