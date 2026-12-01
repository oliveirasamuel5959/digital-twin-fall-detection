-- Provision the fixed, read-only Grafana role on every Compose startup.
-- Password arrives through the container environment, never as a command argument.
\getenv grafana_db_password GRAFANA_DB_PASSWORD

SELECT format('CREATE ROLE grafana_reader LOGIN')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_reader')
\gexec

ALTER ROLE grafana_reader PASSWORD :'grafana_db_password';
GRANT CONNECT ON DATABASE :"database_name" TO grafana_reader;
GRANT USAGE ON SCHEMA public TO grafana_reader;
GRANT SELECT ON TABLE public.telemetry_sample, public.prediction TO grafana_reader;
