export const today = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(new Date());
export const koreanTime = () => new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(new Date());
const names = ['김민준', '이서연', '박지호', '최하은', '정도윤', '강수빈', '윤지우', '장예준', '임채원', '한서준', '오유진', '신도현'];
const members = names.map((name, i) => ({ id: i + 1, name, studentId: `${2021 + i % 4}${String(1001 + i).padStart(4, '0')}` }));
const records = [];
for (let day = 0; day < 7; day++) {
  const date = new Date(`${today()}T12:00:00+09:00`);
  date.setUTCDate(date.getUTCDate() - day);
  const key = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(date);
  members.slice(0, day === 0 ? 8 : 5 + day % 6).forEach((member, i) => records.push({ memberId: member.id, date: key, time: `09:${String(5 + i * 4).padStart(2, '0')}:00` }));
}
// 서버 연동 시 이 어댑터를 교체합니다. 화면은 반환 데이터 규격만 사용합니다.
export const attendanceRepository = {
  async load() { return { members: members.map(m => ({ ...m })), records: records.map(r => ({ ...r })) }; },
  async simulateAttendance(date) {
    const member = members.find(m => !records.some(r => r.memberId === m.id && r.date === date));
    if (!member) return false;
    records.push({ memberId: member.id, date, time: koreanTime() });
    window.dispatchEvent(new Event('attendance:changed'));
    return true;
  }
};
