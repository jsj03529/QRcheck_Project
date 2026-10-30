export const today = () =>
  new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Seoul'
  }).format(new Date());

export const koreanTime = () =>
  new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Seoul',
    timeStyle: 'medium'
  }).format(new Date());

async function requestJson(url, options) {
  const response = await fetch(url, { cache: 'no-store', ...options });
  const data = await response.json();

  if (!response.ok)
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : data.message ||
          (response.status === 422
            ? '입력한 날짜와 시간을 확인해 주세요.'
            : '서버 요청에 실패했습니다.')
    );

  return data;
}

export const getJson = (url, signal) => requestJson(url, { signal });

export const putJson = (url, body, signal) =>
  requestJson(url, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal
  });

export const attendanceRepository = {
  load: (date, signal) =>
    getJson(`/api/admin/attendance?date=${encodeURIComponent(date)}`, signal),
  summary: signal => getJson('/api/admin/summary', signal)
};
