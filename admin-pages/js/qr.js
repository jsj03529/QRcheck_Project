import { getJson } from './data.js';

const $ = id => document.getElementById(id);
let readyImage = null,
  lastUrl = null,
  busy = false;

function clearImage(message) {
  readyImage = null;
  lastUrl = null;
  $('qr-frame').textContent = message;
}

async function refresh() {
  if (busy) return;

  busy = true;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);

  try {
    const data = await getJson('/api/admin/qr', controller.signal);
    $('qr-date').textContent = new Intl.DateTimeFormat('ko-KR', {
      timeZone: 'Asia/Seoul',
      dateStyle: 'full'
    }).format(new Date(`${data.date}T12:00:00+09:00`));

    if (!data.session) {
      clearImage('오늘은 활동일이 아닙니다.');
      $('qr-network-note').textContent = '';
      $('qr-message').textContent =
        '정기 활동일 또는 별도 등록된 활동일에 QR이 자동으로 표시됩니다.';
      return;
    }
    const phase = {
      open: '출석 접수 중',
      upcoming: '출석 시작 전',
      closed: '출석 마감'
    }[data.phase];

    $('qr-message').textContent = `${data.session.title} · ${data.session.hours} · ${phase}`;
    $('qr-network-note').textContent = new URL(data.url).protocol === 'https:'
      ? '휴대폰 카메라로 스캔하세요. 인터넷에 연결되어 있으면 다른 와이파이나 모바일 데이터에서도 출석할 수 있습니다.'
      : data.mobileReachable
        ? '휴대폰 카메라로 스캔하세요. 컴퓨터와 같은 와이파이에 연결해야 합니다.'
        : '현재 QR은 이 컴퓨터에서만 열립니다. 휴대폰 시연용 주소를 설정하고 서버를 다시 실행하세요.';

    if (data.url === lastUrl && readyImage) return;

    clearImage('오늘의 QR을 준비하고 있습니다.');
    lastUrl = data.url;
    const image = new Image();
    image.alt = `${data.date} 출석 QR코드`;
    image.onload = () => {
      if (lastUrl !== data.url) return;

      readyImage = image;
      $('qr-frame').replaceChildren(image);
    };
    image.onerror = () => {
      if (lastUrl === data.url)
        clearImage('QR 이미지를 불러오지 못했습니다. 다음 갱신에서 다시 시도합니다.');
    };
    image.src = `${data.imageUrl}?day=${data.date}&session_id=${data.session.id}`;
  } catch (error) {
    clearImage('QR 정보를 불러오지 못했습니다.');
    $('qr-network-note').textContent = '';
    $('qr-message').textContent = error.name === 'AbortError'
      ? '서버 응답이 지연되고 있습니다.'
      : error.message;
  } finally {
    clearTimeout(timeout);
    busy = false;
  }
}

await refresh();
setInterval(refresh, 10000);
