-- 09/12/2026 — Plano de contratações anual (PNTP 8.6) e licitantes e contratados sancionados (PNTP 8.7), Prefeitura e Câmara.
-- PCA: o que o PNCP tem (consulta diária pelo CNPJ do órgão) e o documento anexado pelo órgão. Declarações por ano em config ('contratacoes').
CREATE TABLE IF NOT EXISTS pca (
  ano INT PRIMARY KEY,
  pncp_itens INT, pncp_valor NUMERIC(16,2), pncp_publicado TIMESTAMP, pncp_atualizado TIMESTAMP, pncp_consultado TIMESTAMPTZ,
  documento TEXT NOT NULL DEFAULT '', tamanho BIGINT, legislacao_id INT, aprovado_em DATE, obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT NOT NULL DEFAULT '', alterado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sancoes (
  id SERIAL PRIMARY KEY,
  nome TEXT NOT NULL, documento TEXT NOT NULL DEFAULT '', papel TEXT NOT NULL DEFAULT 'Contratado',
  sancao TEXT NOT NULL, fundamento TEXT NOT NULL DEFAULT '', processo TEXT NOT NULL DEFAULT '', referencia TEXT NOT NULL DEFAULT '',
  valor NUMERIC(16,2), aplicada_em DATE NOT NULL, inicio DATE, fim DATE,
  url TEXT NOT NULL DEFAULT '', tamanho BIGINT, obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now(), alterado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sancoes_aplicada ON sancoes (aplicada_em);
