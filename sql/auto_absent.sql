-- 출석 마감 후 미출석자를 자동으로 '결석' 처리한다.
-- 먼저 Supabase 대시보드의 Database > Extensions에서 pg_cron을 켜세요.

select cron.schedule(
  'auto-absent',
  '*/10 * * * *',   -- 10분마다 마감된 활동일을 확인
  $$
    insert into attendance (session_id, member_id, status)
    select s.id, m.id, 'absent'
    from sessions s
    cross join members m
    where s.closes_at < now()
      and not s.closed
      and m.is_active
      and m.created_at < s.closes_at   -- 활동일 이후에 가입한 사람은 제외
    on conflict on constraint attendance_once_per_day do nothing;

    update sessions set closed = true
    where closes_at < now() and not closed;
  $$
);

-- 등록된 작업 확인: select * from cron.job;
-- 작업 삭제:       select cron.unschedule('auto-absent');
