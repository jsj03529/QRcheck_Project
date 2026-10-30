-- 선택 사항: 가상 회원 5명과 오늘 하루 발표용 활동일. 실제 회원 DB에는 필요할 때만 적용.
-- schema.sql → weekly_qr.sql → phone_last4.sql 다음 실행합니다. 기존 회원/활동일은 덮어쓰지 않습니다.
insert into public.members (name, student_id, phone_last4) values
  ('김준혁', '20231234', '1234'), ('이서연', '20230001', '5678'),
  ('김민수', '20221111', '1111'), ('김민수', '20242222', '0022'), ('박지훈', '20213333', '3333')
on conflict (student_id) do nothing;

insert into public.sessions (date, title, opens_at, closes_at)
select day, '발표 시연',
       day::timestamp at time zone 'Asia/Seoul',
       (day + time '23:59:59.999999') at time zone 'Asia/Seoul'
from (select (now() at time zone 'Asia/Seoul')::date as day) today
on conflict (date) do nothing;
