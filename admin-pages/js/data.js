export const today = () => new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Seoul'}).format(new Date());
export const koreanTime = () => new Intl.DateTimeFormat('en-GB', {timeZone:'Asia/Seoul',timeStyle:'medium'}).format(new Date());
export async function getJson(url, signal) {
  const response = await fetch(url, {cache:'no-store', signal});
  if (!response.ok) throw new Error(response.status === 403 ? '로컬 개발 모드에서만 사용할 수 있습니다.' : '서버 조회에 실패했습니다.');
  return response.json();
}
export const attendanceRepository = {
  load: (date, signal) => getJson(`/api/admin/attendance?date=${encodeURIComponent(date)}`, signal),
  summary: signal => getJson('/api/admin/summary', signal)
};
