-- Supabase SQL Editor에 붙여넣고 실행하세요.
--
-- [테이블 3개의 관계]
--   members (회원)  ─┐
--                    ├─< attendance (출석 기록) : 회원 한 명 × 활동일 하루 = 한 줄
--   sessions (활동일)┘
--
--   members    : 이름, 관리자용 학번, 동명이인 확인용 전화번호 뒤 4자리
--   sessions   : 날짜 설정. 어느 날 몇 시부터 몇 시까지 출석을 받는지, 그날 몇 번 QR을 쓰는지
--   attendance : 누가 어느 날 출석/결석/공결인지와 출석 기기·시각

create table if not exists members (
  id          bigint generated always as identity primary key,
  name        text not null,                 -- 띄어쓰기 없이 저장 (예: 김준혁)
  student_id  text not null unique check (student_id ~ '^[0-9]+$'),  -- 학번 (숫자만)
  phone_last4 text constraint members_phone_last4_format check (phone_last4 ~ '^[0-9]{4}$'), -- 앞자리 0 보존, 전체 번호는 저장하지 않음
  is_active   boolean not null default true, -- 탈퇴하면 false
  created_at  timestamptz not null default now()
);

create table if not exists sessions (        -- 활동일
  id         bigint generated always as identity primary key,
  date       date not null unique,
  title      text not null default '정기 모임',
  opens_at   timestamptz not null,
  closes_at  timestamptz not null,
  qr_slot    smallint not null default 1 check (qr_slot >= 1),  -- 이전 버전 호환용. 날짜별 QR에서는 사용하지 않음
  closed     boolean not null default false,
  constraint sessions_time_order check (opens_at < closes_at)
);

do $$ begin
  create type att_status as enum ('present', 'absent', 'excused');
exception when duplicate_object then null;
end $$;

create table if not exists attendance (
  id           bigint generated always as identity primary key,
  session_id   bigint not null references sessions(id) on delete cascade,
  member_id    bigint not null references members(id) on delete cascade,
  status       att_status not null,
  confirm_code char(4),                      -- 이전 기록 호환용. 새 출석에는 사용하지 않음
  device_id    text,
  checked_at   timestamptz,
  constraint attendance_once_per_day unique (session_id, member_id),
  constraint attendance_code_unique  unique (session_id, confirm_code)
);

create index if not exists attendance_session_device_idx on attendance (session_id, device_id);
create index if not exists attendance_member_idx on attendance (member_id);
create index if not exists members_name_idx on members (name);

-- 브라우저에서 anon 키로 직접 못 건드리게 RLS만 켜고 정책은 만들지 않는다.
-- 서버(FastAPI)는 service_role 키를 쓰기 때문에 RLS의 영향을 받지 않는다.
alter table members    enable row level security;
alter table sessions   enable row level security;
alter table attendance enable row level security;
