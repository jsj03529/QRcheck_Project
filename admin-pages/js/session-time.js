import { getJson, putJson } from './data.js';

const $ = id => document.getElementById(id);
const endpoint = '/api/admin/session-time';
let loaded = null,
  serverOffset = 0,
  timezone = 'Asia/Seoul';

function message(text, error = false) {
  $('session-time-message').textContent = text;
  $('session-time-message').classList.toggle('error', error);
}

function busy(value) {
  $('session-time-fields').disabled = value;
  $('session-time-reload').disabled = value;
  $('session-time-save').disabled = value || !loaded;
}

function apply(data) {
  loaded = data;
  timezone = data.timezone;
  serverOffset = Date.parse(data.now) - Date.now();
  $('session-date').min = data.today;
  $('session-date').value = data.date;
  $('session-opens').value = data.session?.opens || '18:30:00';
  $('session-closes').value = data.session?.closes || '20:30:00';

  const source = data.persistent ? 'Supabase' : '메모리';
  $('session-time-current').textContent = data.session
    ? `${data.date} · ${data.session.title} · 저장된 시간 ${data.session.opens}~${data.session.closes} (${source})`
    : `${data.date}에 등록된 활동이 없습니다. 저장하면 테스트·시연 활동일을 만듭니다.`;
}

async function request(action) {
  busy(true);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);

  try {
    return await action(controller.signal);
  } finally {
    clearTimeout(timeout);
    busy(false);
  }
}

function errorMessage(error) {
  return error.name === 'AbortError'
    ? '응답이 지연되고 있습니다. 불러오기로 저장 여부를 확인해 주세요.'
    : error.message;
}

async function load(day = $('session-date').value) {
  loaded = null;
  message('');

  try {
    await request(async signal => {
      const query = day ? `?date=${encodeURIComponent(day)}` : '';
      apply(await getJson(endpoint + query, signal));
    });
    return true;
  } catch (error) {
    $('session-time-current').textContent = '시간을 불러오지 못했습니다.';
    message(errorMessage(error), true);
    return false;
  }
}

$('session-date').addEventListener('change', () => load());
$('session-time-reload').addEventListener('click', () => load());

$('session-time-now').addEventListener('click', async () => {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23'
    })
      .formatToParts(new Date(Date.now() + serverOffset))
      .map(part => [part.type, part.value])
  );
  const day = `${parts.year}-${parts.month}-${parts.day}`;

  if ($('session-date').value !== day && !await load(day)) return;
  if (!loaded) return;

  const start = Number(parts.hour) * 60 + Number(parts.minute);
  const end = Math.min(start + 60, 1439);
  const time = minutes =>
    `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}:00`;

  $('session-opens').value = time(start);
  $('session-closes').value = end > start ? time(end) : '23:59:59';
  message(
    `${end < start + 60 ? '오늘 23:59까지로 입력했습니다.' : '지금부터 1시간으로 입력했습니다.'} ‘시간 저장’을 누르면 적용됩니다.`
  );
});

for (const id of ['session-opens', 'session-closes'])
  $(id).addEventListener('input', () =>
    message('변경한 시간을 적용하려면 ‘시간 저장’을 눌러주세요.')
  );

$('session-time-form').addEventListener('submit', async event => {
  event.preventDefault();

  if (!loaded || !$('session-time-form').reportValidity()) return;

  if ($('session-date').value !== loaded.date) {
    message('설정 날짜를 다시 불러와 주세요.', true);
    return;
  }

  if ($('session-opens').value >= $('session-closes').value) {
    message('마감 시간을 시작 시간보다 늦게 설정해 주세요.', true);
    return;
  }

  const body = {
    date: loaded.date,
    session_id: loaded.session?.id ?? null,
    opens: $('session-opens').value,
    closes: $('session-closes').value
  };

  message('저장 중입니다…');

  try {
    await request(async signal => apply(await putJson(endpoint, body, signal)));

    const target = loaded.date === loaded.today
      ? '오늘의 QR 화면에도 10초 이내에 반영됩니다.'
      : 'QR은 설정한 날짜에 표시됩니다.';

    message(`${loaded.persistent ? 'Supabase DB에' : '메모리에'} 저장했습니다. ${target}`);
    window.dispatchEvent(new Event('attendance:changed'));
  } catch (error) {
    message(errorMessage(error), true);
  }
});

load();
