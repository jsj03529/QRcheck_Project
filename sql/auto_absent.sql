-- attendance_reporting.sql 다음 실행합니다. 같은 이름의 작업은 재실행해도 갱신됩니다.
-- PC 서버를 꺼도 Supabase가 1분마다 마감된 활동일을 결석 처리합니다.
create extension if not exists pg_cron with schema pg_catalog;
select cron.schedule('auto-absent','* * * * *','select public.finalize_attendance();');
select public.finalize_attendance();
