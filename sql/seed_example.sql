-- 테스트용 회원과 '오늘' 활동일 만들기

insert into members (name, student_id) values
  ('김준혁', '20231234'),
  ('이서연', '20230001'),
  ('김민수', '20221111'),
  ('김민수', '20242222'),   -- 동명이인
  ('박지훈', '20213333')
on conflict do nothing;

-- 오늘(한국 시간) 18:00~22:00 활동일, 1번 QR 사용
insert into sessions (date, title, opens_at, closes_at, qr_slot)
values (
  (now() at time zone 'Asia/Seoul')::date,
  '정기 모임',
  ((now() at time zone 'Asia/Seoul')::date + time '18:00') at time zone 'Asia/Seoul',
  ((now() at time zone 'Asia/Seoul')::date + time '22:00') at time zone 'Asia/Seoul',
  1
)
on conflict (date) do nothing;

-- 앞으로 8주 동안 매주 수요일 활동일을 한 번에 만들고,
-- QR 번호를 지난 활동일 다음 번호부터 1 → 2 → 3 → 1 ... 순서로 자동 배정 (필요할 때 주석 해제)
-- with last as (
--   select coalesce((select qr_slot from sessions order by date desc limit 1), 0) as slot
-- ), days as (
--   select d::date as day, row_number() over (order by d) as n
--   from generate_series((now() at time zone 'Asia/Seoul')::date + 1,
--                        (now() at time zone 'Asia/Seoul')::date + 56, interval '1 day') as d
--   where extract(isodow from d) = 3
-- )
-- insert into sessions (date, title, opens_at, closes_at, qr_slot)
-- select day, '정기 모임',
--        (day + time '18:00') at time zone 'Asia/Seoul',
--        (day + time '22:00') at time zone 'Asia/Seoul',
--        ((last.slot + n - 1) % 3) + 1
-- from days, last
-- on conflict (date) do nothing;

-- 다음 활동일이 몇 번 QR인지 확인:
-- select date, title, qr_slot from sessions where date >= (now() at time zone 'Asia/Seoul')::date order by date;
