-- 19/12/2026 (uni195): monitoramento dos portais e das VPS (app/monitor.py). Só no banco da gestão; nenhum dado pessoal.
CREATE TABLE IF NOT EXISTS monitor_portais (   -- situação atual de cada endereço testado ("orgao:ID" ou "console")
  alvo TEXT PRIMARY KEY, nome TEXT NOT NULL DEFAULT '', dominio TEXT NOT NULL DEFAULT '', no_id INT,
  ok BOOLEAN, falhas INT NOT NULL DEFAULT 0, lentas INT NOT NULL DEFAULT 0, tipo TEXT NOT NULL DEFAULT '', motivo TEXT NOT NULL DEFAULT '',
  sem_conexao BOOLEAN NOT NULL DEFAULT FALSE, ms INT, http INT, direto JSONB, cert_ate TIMESTAMPTZ, cert_visto TIMESTAMPTZ, ok_desde TIMESTAMPTZ, verificado_em TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS monitor_dias (   -- disponibilidade por dia
  alvo TEXT NOT NULL, dia DATE NOT NULL, total INT NOT NULL DEFAULT 0, falhas INT NOT NULL DEFAULT 0, soma_ms BIGINT NOT NULL DEFAULT 0, PRIMARY KEY (alvo, dia)
);
CREATE TABLE IF NOT EXISTS monitor_vps (   -- última medida de cada VPS; instancias = pastas do portal naquela VPS
  chave TEXT PRIMARY KEY, ultima JSONB NOT NULL, em TIMESTAMPTZ NOT NULL DEFAULT now(), contado_em TIMESTAMPTZ, contagem JSONB NOT NULL DEFAULT '{}', instancias JSONB NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS monitor_medidas (   -- histórico (uma a cada 10 minutos, 30 dias)
  vps TEXT NOT NULL, em TIMESTAMPTZ NOT NULL DEFAULT now(), mem_pct REAL, disco_pct REAL, carga REAL
);
CREATE INDEX IF NOT EXISTS monitor_medidas_idx ON monitor_medidas (vps, em);
CREATE TABLE IF NOT EXISTS monitor_incidentes (
  id SERIAL PRIMARY KEY, chave TEXT NOT NULL, nivel TEXT NOT NULL, titulo TEXT NOT NULL, detalhe TEXT NOT NULL DEFAULT '',
  inicio TIMESTAMPTZ NOT NULL DEFAULT now(), fim TIMESTAMPTZ, avisado_em TIMESTAMPTZ, lembrado_em TIMESTAMPTZ, volta_em TIMESTAMPTZ, sem_aviso TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS monitor_incidentes_aberto ON monitor_incidentes (chave) WHERE fim IS NULL;
CREATE TABLE IF NOT EXISTS monitor_estado (chave TEXT PRIMARY KEY, valor JSONB NOT NULL);   -- último ciclo e envios de e-mail
