// UI 진입을 위한 교체 지점일 뿐, 실제 접근 권한을 보장하지 않습니다.
// 서버 연동 시 서버 인증과 DB 접근 정책을 반드시 별도로 구현하세요.
export async function requireAdmin() {
  return { mode: 'demo', role: 'admin' };
}
