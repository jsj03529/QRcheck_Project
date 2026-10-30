-- 신규 DB: schema.sql 다음에 실행. 기존 DB: 이 파일만 실행해도 됩니다.
-- 기존 회원/활동일/출석은 삭제하지 않습니다.
begin;

create table if not exists public.weekly_schedules (
  weekday smallint primary key check (weekday between 1 and 7), -- 월=1, 일=7
  title text not null default '정기 모임',
  opens_local time not null,
  closes_local time not null,
  starts_on date not null default ((now() at time zone 'Asia/Seoul')::date),
  ends_on date,
  enabled boolean not null default true,
  constraint weekly_schedule_hours check (opens_local < closes_local),
  constraint weekly_schedule_dates check (ends_on is null or starts_on <= ends_on)
);

alter table public.weekly_schedules enable row level security;
revoke all on public.weekly_schedules from anon, authenticated;
grant all on public.weekly_schedules to service_role;
grant select, insert, update on public.members, public.sessions, public.attendance to service_role;
grant usage, select on sequence public.members_id_seq, public.sessions_id_seq, public.attendance_id_seq to service_role;

-- 동시 요청도 같은 기기로 두 명을 출석시키지 못하도록 DB에서 보장합니다.
-- 기존 중복이 있다면 생성이 실패합니다. 먼저 중복 기록을 검토하세요. 자동 삭제하지 않습니다.
create unique index if not exists attendance_present_device_unique
  on public.attendance(session_id, device_id)
  where status = 'present' and device_id is not null;
create index if not exists attendance_member_idx on public.attendance(member_id);

create or replace function public.ensure_attendance_session(
  p_date date,
  p_timezone text default 'Asia/Seoul'
) returns setof public.sessions
language plpgsql
security invoker
set search_path = ''
as $$
declare
  schedule public.weekly_schedules%rowtype;
begin
  -- 과거 조회로 활동일/결석이 생기지 않도록 오늘만 자동 준비합니다.
  if p_date = (now() at time zone p_timezone)::date then
    select * into schedule from public.weekly_schedules
      where weekday = extract(isodow from p_date)::smallint
        and enabled and starts_on <= p_date
        and (ends_on is null or p_date <= ends_on);
    if found then
      insert into public.sessions(date, title, opens_at, closes_at)
      values (p_date, schedule.title,
              (p_date + schedule.opens_local) at time zone p_timezone,
              (p_date + schedule.closes_local) at time zone p_timezone)
      on conflict (date) do nothing; -- 별도 등록한 발표/휴강 등 활동일 설정을 유지
    end if;
  end if;
  return query select * from public.sessions where date = p_date;
end;
$$;

revoke all on function public.ensure_attendance_session(date, text) from public, anon, authenticated;
grant execute on function public.ensure_attendance_session(date, text) to service_role;
notify pgrst, 'reload schema';
commit;
