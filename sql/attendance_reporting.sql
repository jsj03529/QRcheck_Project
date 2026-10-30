-- schema.sql → weekly_qr.sql → phone_last4.sql 다음 실행합니다.
create index if not exists sessions_unclosed_deadline_idx
  on public.sessions(closes_at) where not closed;

-- 마감된 활동일의 미출석만 결석으로 저장합니다. 기존 출석을 덮어쓰지 않습니다.
create or replace function public.finalize_attendance()
returns bigint language plpgsql security invoker set search_path = '' as $$
declare inserted_count bigint;
begin
  insert into public.attendance(session_id,member_id,status)
  select s.id,m.id,'absent'::public.att_status
  from public.sessions s
  join public.members m on m.is_active and m.created_at <= s.closes_at
  where s.closes_at < now() and not s.closed
  on conflict on constraint attendance_once_per_day do nothing;
  get diagnostics inserted_count = row_count;
  -- 이전 버전의 공결 기록도 실제 출석이 아니므로 마감 후 결석으로 처리합니다.
  update public.attendance a set status='absent'::public.att_status
  from public.sessions s
  where a.session_id=s.id and a.status::text='excused' and s.closes_at < now();
  update public.sessions set closed=true where closes_at < now() and not closed;
  return inserted_count;
end;
$$;

-- 가입 후 시작한 활동 중 선택 날짜까지의 회차만 집계합니다. 진행 중인 활동도 포함합니다.
create or replace function public.attendance_member_stats(p_through_date date)
returns table(member_id bigint,present_count bigint,total_count bigint)
language sql stable security invoker set search_path = '' as $$
  select m.id,
    count(s.id) filter (where a.status='present'::public.att_status),
    count(s.id)
  from public.members m
  left join public.sessions s
    on s.date <= p_through_date and s.opens_at <= now() and m.created_at <= s.closes_at
  left join public.attendance a on a.session_id=s.id and a.member_id=m.id
  where m.is_active
  group by m.id order by m.id;
$$;

revoke all on function public.finalize_attendance() from public, anon, authenticated;
revoke all on function public.attendance_member_stats(date) from public, anon, authenticated;
grant execute on function public.finalize_attendance() to service_role;
grant execute on function public.attendance_member_stats(date) to service_role;
notify pgrst, 'reload schema';
