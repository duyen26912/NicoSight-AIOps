-- G3-09: role + extension cho DB của aiops-backend (Postgres 16 + pgvector). Idempotent: chạy lại bao nhiêu
-- lần cũng được, mỗi lần đồng bộ lại mật khẩu và quyền.
--
-- Chạy bằng superuser, nối vào DB của app (POSTGRES_DB, mặc định "aiops"):
--   k3s:     make -C infra aiops-db         (kubectl exec vào pod aiops-postgres; chạy ở mỗi `make up`)
--   local:   docker compose (mount vào /docker-entrypoint-initdb.d) và `make db-bootstrap`
--   CI:      .github/workflows/ci.yml (container postgres của job lint-and-test)
-- Mật khẩu đọc từ biến môi trường của container postgres (\getenv), không qua argv:
--   AIOPS_APP_PASSWORD, AIOPS_RUNTIME_PASSWORD
--
-- Hai role:
--   aiops_app      owner của database và schema public, chạy migration (db/migrations, G3-13). Không superuser.
--   aiops_runtime  role của backend lúc chạy (DATABASE_URL trong Secret aiops-db). Không tạo / sửa bảng;
--                  SELECT/INSERT/UPDATE/DELETE trên bảng aiops_app tạo (default privileges), TRỪ audit_log:
--                  chỉ SELECT/INSERT (PRD F6). Migration của G3-13 phải REVOKE ngay khi tạo bảng; file này
--                  REVOKE lại mỗi lần chạy để quyền không bị nới lặng lẽ.
\set ON_ERROR_STOP on
\getenv app_password AIOPS_APP_PASSWORD
\getenv runtime_password AIOPS_RUNTIME_PASSWORD
\if :{?app_password}
\else
  DO $$ BEGIN RAISE EXCEPTION 'bootstrap.sql: thiếu biến môi trường AIOPS_APP_PASSWORD'; END $$;
\endif
\if :{?runtime_password}
\else
  DO $$ BEGIN RAISE EXCEPTION 'bootstrap.sql: thiếu biến môi trường AIOPS_RUNTIME_PASSWORD'; END $$;
\endif
SELECT :'app_password' = '' OR :'runtime_password' = '' AS empty_password \gset
\if :empty_password
  DO $$ BEGIN RAISE EXCEPTION 'bootstrap.sql: AIOPS_APP_PASSWORD / AIOPS_RUNTIME_PASSWORD rỗng'; END $$;
\endif

SELECT 'CREATE ROLE aiops_app' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aiops_app') \gexec
SELECT 'CREATE ROLE aiops_runtime' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aiops_runtime') \gexec
ALTER ROLE aiops_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  CONNECTION LIMIT 20 PASSWORD :'app_password';
ALTER ROLE aiops_runtime WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  CONNECTION LIMIT 40 PASSWORD :'runtime_password';

ALTER DATABASE :"DBNAME" OWNER TO aiops_app;
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE :"DBNAME" TO aiops_runtime;

ALTER SCHEMA public OWNER TO aiops_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO aiops_runtime;

-- pgvector: cần superuser để tạo; kiểu vector và toán tử dùng được cho mọi role.
CREATE EXTENSION IF NOT EXISTS vector;

ALTER DEFAULT PRIVILEGES FOR ROLE aiops_app IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO aiops_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE aiops_app IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO aiops_runtime;

-- Audit log append-only (G3-13 tạo bảng + trigger chặn UPDATE/DELETE; đây là lớp quyền).
SELECT 'REVOKE UPDATE, DELETE, TRUNCATE ON public.audit_log FROM aiops_runtime'
  WHERE to_regclass('public.audit_log') IS NOT NULL \gexec

SELECT format('bootstrap OK: db=%s owner=%s vector=%s', current_database(),
              pg_get_userbyid(d.datdba), (SELECT extversion FROM pg_extension WHERE extname = 'vector')) AS result
  FROM pg_database d WHERE d.datname = current_database();
