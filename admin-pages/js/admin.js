import { attendanceRepository, today, koreanTime } from './data.js';
import { requireAdmin } from './auth.js';
await requireAdmin();
const $ = id => document.getElementById(id);
let snapshot = { members: [], records: [] };
$('date').value = today();
$('date').max = today();
function render() {
  const date = $('date').value;
  if (!date) { $('date').value = today(); return render(); }
  const todaysIds = new Set(snapshot.records.filter(r => r.date === today()).map(r => r.memberId));
  $('total').textContent = snapshot.members.length;
  $('present').textContent = todaysIds.size;
  $('absent').textContent = snapshot.members.length - todaysIds.size;
  $('rate').textContent = `${snapshot.members.length ? Math.round(todaysIds.size / snapshot.members.length * 100) : 0}%`;
  const query = $('search').value.trim().toLowerCase();
  const rows = snapshot.members.map(member => ({ ...member, record: snapshot.records.filter(r => r.memberId === member.id && r.date === date).sort((a, b) => a.time.localeCompare(b.time))[0] }));
  const visible = rows.filter(m => (m.name.toLowerCase().includes(query) || m.studentId.includes(query)) && ($('status').value === 'all' || Boolean(m.record) === ($('status').value === 'present')));
  $('members').replaceChildren();
  for (const member of visible) {
    const tr = document.createElement('tr');
    const name = document.createElement('td');
    const avatar = document.createElement('span'); avatar.className = 'member-avatar'; avatar.textContent = member.name.slice(0, 1);
    name.append(avatar, document.createTextNode(member.name)); tr.append(name);
    for (const value of [member.studentId, member.record?.date || '—', member.record?.time || '—']) { const td = document.createElement('td'); td.textContent = value; tr.append(td); }
    const td = document.createElement('td'); const badge = document.createElement('span'); badge.className = `badge ${member.record ? 'present' : 'absent'}`; badge.textContent = member.record ? '● 출석' : '● 미출석'; td.append(badge); tr.append(td); $('members').append(tr);
  }
  if (!visible.length) { const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = 5; td.className = 'empty'; td.textContent = '조회 결과가 없습니다. 검색어나 필터를 변경해주세요.'; tr.append(td); $('members').append(tr); }
  const count = rows.filter(m => m.record).length;
  $('result-count').textContent = visible.length;
  $('date-caption').textContent = `${date.replaceAll('-', '. ')} 기준 · 전체 회원의 출석 상태를 확인하세요.`;
  $('summary').textContent = `조회일 출석 ${count}명 · 미출석 ${rows.length - count}명 · 검색 결과 ${visible.length}명`;
}
async function refresh() {
  $('refresh').disabled = true;
  try { snapshot = await attendanceRepository.load(); render(); $('updated').textContent = `${koreanTime()} 갱신`; }
  catch { $('message').textContent = '출석 정보를 불러오지 못했습니다. 다시 시도해주세요.'; }
  finally { $('refresh').disabled = false; }
}
for (const id of ['date', 'search', 'status']) $(id).addEventListener('input', render);
$('refresh').addEventListener('click', refresh);
window.addEventListener('attendance:changed', refresh);
$('simulate').addEventListener('click', async () => { const added = await attendanceRepository.simulateAttendance($('date').value); $('message').textContent = added ? '테스트 출석을 추가하고 화면을 갱신했습니다. 필터에 따라 기록이 숨겨질 수 있습니다.' : '선택한 날짜에 모든 회원이 이미 출석했습니다.'; });
await refresh();
