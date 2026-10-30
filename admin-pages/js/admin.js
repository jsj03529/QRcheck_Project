import { attendanceRepository, today, koreanTime } from './data.js';
import './session-time.js';

const $ = id => document.getElementById(id);
const labels = {
  present: '출석',
  pending: '미출석',
  absent: '결석',
  no_session: '활동 없음'
};
let snapshot = null;
let controller;

$('date').value = today();
$('date').max = today();

const percent = value => value == null ? '—' : `${value}%`;

function render() {
  if (!snapshot) return;

  const query = $('search').value.trim().toLowerCase();
  const rows = snapshot.rows.filter(m =>
    (m.name.toLowerCase().includes(query) || m.studentId.includes(query)) &&
    ($('status').value === 'all' || m.status === $('status').value)
  );

  $('members').replaceChildren();

  for (const member of rows) {
    const tr = document.createElement('tr');
    const name = document.createElement('td');
    const avatar = document.createElement('span');

    avatar.className = 'member-avatar';
    avatar.textContent = member.name.slice(0, 1);
    avatar.setAttribute('aria-hidden', 'true');
    name.append(avatar, document.createTextNode(member.name));
    tr.append(name);

    for (const value of [member.studentId, member.date || '—', member.time || '—']) {
      const td = document.createElement('td');
      td.textContent = value;
      tr.append(td);
    }

    const td = document.createElement('td');
    const badge = document.createElement('span');
    badge.className = `badge ${member.status}`;
    badge.textContent = `● ${labels[member.status]}`;
    td.append(badge);
    tr.append(td);

    const rate = document.createElement('td');
    rate.className = 'member-rate';
    rate.textContent = percent(member.cumulative.rate);

    const detail = document.createElement('small');
    detail.textContent = `${member.cumulative.present} / ${member.cumulative.total}회`;
    rate.append(detail);
    tr.append(rate);
    $('members').append(tr);
  }

  if (!rows.length) {
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    td.colSpan = 6;
    td.className = 'empty';
    td.textContent = '조회 결과가 없습니다. 검색어나 필터를 변경해주세요.';
    tr.append(td);
    $('members').append(tr);
  }

  $('result-count').textContent = rows.length;

  const session = snapshot.session;
  $('date-caption').textContent =
    `${snapshot.date} · ${session ? `${session.title} · ${session.hours} · ${session.closed ? '출석 마감' : '출석 마감 전'}` : '활동 없음'}`;

  const c = snapshot.counts;
  $('summary').textContent = session
    ? `출석 ${c.present}명 · 미출석 ${c.pending}명 · 결석 ${c.absent}명 · 검색 결과 ${rows.length}명`
    : `활동 없는 날짜입니다. 현재 활동 회원 ${c.total}명`;
  $('total').textContent = c.total;
  $('present').textContent = session ? c.present : '—';
  $('absent').textContent = session ? c.pending + c.absent : '—';
  $('missing-detail').textContent = session
    ? `미출석 ${c.pending}명 · 결석 ${c.absent}명`
    : '선택한 날짜에 활동 없음';
  $('rate').textContent = percent(snapshot.rate);
  $('rate-bar').style.width = `${snapshot.rate ?? 0}%`;
}

async function refresh() {
  if (!$('date').value) $('date').value = today();

  controller?.abort();
  const current = new AbortController();
  controller = current;
  $('refresh').disabled = true;

  const timeout = setTimeout(() => current.abort(), 8000);

  try {
    const data = await attendanceRepository.load($('date').value, current.signal);
    if (controller !== current) return;

    snapshot = data;
    render();
    $('updated').textContent = `${koreanTime()} 갱신`;
    $('message').textContent = data.session ? '' : '선택한 날짜는 활동일이 아닙니다.';
  } catch (error) {
    if (controller === current)
      $('message').textContent =
        `${error.name === 'AbortError' ? '서버 응답 지연' : error.message} 마지막 조회 결과를 표시하며 다음 갱신에서 재시도합니다.`;
  } finally {
    clearTimeout(timeout);
    if (controller === current) $('refresh').disabled = false;
  }
}

for (const id of ['search', 'status'])
  $(id).addEventListener('input', render);

$('date').addEventListener('change', refresh);
$('refresh').addEventListener('click', refresh);
window.addEventListener('attendance:changed', refresh);

await refresh();
setInterval(refresh, 10000);
