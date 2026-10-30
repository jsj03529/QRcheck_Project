-- 기존 DB 업그레이드. 기존 회원·출석과 학번은 유지합니다.
-- 동명이인 회원은 운영진이 phone_last4를 등록해야 출석할 수 있습니다.
alter table public.members
  add column if not exists phone_last4 text
  constraint members_phone_last4_format check (phone_last4 ~ '^[0-9]{4}$');

comment on column public.members.phone_last4 is
  '동명이인 확인용 전화번호 뒤 4자리. 전체 전화번호는 저장하지 않음.';
