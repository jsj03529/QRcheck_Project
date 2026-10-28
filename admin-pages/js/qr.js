import { config } from './config.js';
import { requireAdmin } from './auth.js';
await requireAdmin();
const $ = id => document.getElementById(id);
function updateDate() { $('qr-date').textContent = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'full' }).format(new Date()); }
updateDate(); setInterval(updateDate, 60000);
let readyImage = null;
function validUrl(value) { try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url : null; } catch { return null; } }
const target = validUrl(config.attendanceUrl);
if (target) $('qr-address').textContent = target.href;
if (target && config.qrImagePath) {
  const image = new Image(); image.alt = '동아리 출석 웹사이트 QR코드';
  image.onload = () => { readyImage = image; $('qr-frame').replaceChildren(image); $('download').disabled = false; $('qr-message').textContent = '인쇄 전에 휴대전화로 연결 주소를 확인해주세요.'; };
  image.onerror = () => { $('qr-message').textContent = 'QR 이미지를 불러올 수 없습니다. 설정된 파일 경로를 확인해주세요.'; };
  const imageUrl = new URL(config.qrImagePath, document.baseURI);
  if (['http:', 'https:'].includes(imageUrl.protocol)) image.src = imageUrl.href;
  else $('qr-message').textContent = '지원하지 않는 이미지 주소입니다.';
} else { $('qr-message').textContent = '설정 전에는 안내 화면이 표시되며 이미지 다운로드는 비활성화됩니다.'; }
$('download').addEventListener('click', async () => {
  if (!readyImage) return;
  try {
    const response = await fetch(readyImage.src); if (!response.ok) throw new Error();
    const blob = await response.blob(); const url = URL.createObjectURL(blob);
    const link = document.createElement('a'); link.href = url; link.download = `qrcheck-qr.${blob.type.includes('svg') ? 'svg' : blob.type.includes('jpeg') ? 'jpg' : 'png'}`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch { $('qr-message').textContent = '다운로드할 수 없습니다. 같은 폴더의 QR 이미지 파일을 사용하거나 이미지 서버의 CORS 설정을 확인해주세요.'; }
});
$('print').addEventListener('click', () => window.print());
