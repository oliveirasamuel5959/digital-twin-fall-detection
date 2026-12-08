-- Provision the read-only Grafana role and Cygnus's history schema on every Compose startup.
-- Password arrives through the container environment, never as a command argument.
\getenv grafana_db_password GRAFANA_DB_PASSWORD

SELECT format('CREATE ROLE grafana_reader LOGIN')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_reader')
\gexec

ALTER ROLE grafana_reader PASSWORD :'grafana_db_password';
GRANT CONNECT ON DATABASE :"database_name" TO grafana_reader;
GRANT USAGE ON SCHEMA public TO grafana_reader;
GRANT SELECT ON TABLE public.telemetry_sample, public.prediction, public.outbox_message TO grafana_reader;

-- FIWARE context history (spec/08): Cygnus writes only into schema falldetection, as its own role;
-- Grafana may read whatever Cygnus creates there. Runs without the fiware profile too (empty schema).
\getenv cygnus_db_password CYGNUS_DB_PASSWORD

SELECT format('CREATE ROLE cygnus LOGIN')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cygnus')
\gexec

ALTER ROLE cygnus PASSWORD :'cygnus_db_password';
GRANT CONNECT ON DATABASE :"database_name" TO cygnus;
CREATE SCHEMA IF NOT EXISTS falldetection AUTHORIZATION cygnus;
GRANT USAGE ON SCHEMA falldetection TO grafana_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA falldetection TO grafana_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE cygnus IN SCHEMA falldetection
  GRANT SELECT ON TABLES TO grafana_reader;
