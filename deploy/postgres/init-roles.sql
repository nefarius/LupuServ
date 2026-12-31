\set ON_ERROR_STOP on
\getenv app_password POSTGRES_APP_PASSWORD
\getenv backup_password POSTGRES_BACKUP_PASSWORD
BEGIN;
SELECT 'CREATE ROLE lupuserv LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lupuserv') \gexec
SELECT 'CREATE ROLE lupuserv_backup LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lupuserv_backup') \gexec
ALTER ROLE lupuserv PASSWORD :'app_password';
ALTER ROLE lupuserv_backup PASSWORD :'backup_password';
GRANT CONNECT ON DATABASE "lupuserv-events" TO lupuserv, lupuserv_backup;
GRANT USAGE, CREATE ON SCHEMA public TO lupuserv;
GRANT USAGE ON SCHEMA public TO lupuserv_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO lupuserv_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO lupuserv_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE lupuserv IN SCHEMA public GRANT SELECT ON TABLES TO lupuserv_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE lupuserv IN SCHEMA public GRANT SELECT ON SEQUENCES TO lupuserv_backup;
COMMIT;
