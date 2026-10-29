import { getJson } from './data.js';
const $=id=>document.getElementById(id);
let readyImage=null, lastUrl=null;
async function refresh() {
  try {
    const data=await getJson('/api/admin/qr');
    $('qr-date').textContent=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',dateStyle:'full'}).format(new Date(`${data.date}T12:00:00+09:00`));
    $('qr-address').textContent=data.url || '오늘은 활동일이 아닙니다.';
    if(!data.session) { readyImage=null; lastUrl=null; $('download').disabled=true; $('qr-frame').textContent='오늘은 활동일이 아닙니다.'; $('qr-message').textContent='등록된 활동일이 있을 때 QR을 표시합니다.'; return; }
    $('qr-message').textContent=`오늘은 ${data.session.qrSlot}번 QR · ${data.session.title}입니다. 로컬 주소는 이 컴퓨터에서 사용하세요.`;
    if(data.url===lastUrl && readyImage) return;
    readyImage=null; $('download').disabled=true; lastUrl=data.url;
    const image=new Image(); image.alt=`오늘의 ${data.session.qrSlot}번 출석 QR코드`;
    image.onload=()=>{if(lastUrl!==data.url)return; readyImage=image; $('qr-frame').replaceChildren(image); $('download').disabled=false;};
    image.onerror=()=>{readyImage=null; lastUrl=null; $('qr-frame').textContent='QR 이미지를 불러오지 못했습니다.';};
    image.src=`${data.imageUrl}?date=${data.date}&slot=${data.session.qrSlot}`;
  } catch(error) {readyImage=null; lastUrl=null; $('download').disabled=true; $('qr-frame').textContent='QR 정보를 불러오지 못했습니다.'; $('qr-message').textContent=error.message;}
}
$('download').addEventListener('click',async()=>{
  if(!readyImage)return;
  try {
    const response=await fetch(readyImage.src,{cache:'no-store'}); if(!response.ok)throw new Error();
    const blob=await response.blob(); const url=URL.createObjectURL(blob); const link=document.createElement('a'); link.href=url; link.download='qrcheck-qr.svg'; link.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  } catch {$('qr-message').textContent='이미지 다운로드에 실패했습니다.';}
});
$('print').addEventListener('click',()=>window.print());
await refresh(); setInterval(refresh,10000);
