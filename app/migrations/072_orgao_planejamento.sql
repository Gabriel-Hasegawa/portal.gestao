-- Planejamento e LRF (08/12/2026, PNTP 11.5, 11.6, 11.8 a 11.10): cadastro do PPA, da LDO e da LOA com o período e os atos
-- legais (o ato principal da Legislação do portal ou descrito, mais as alterações) e documentos anexos; e o relatório completo
-- (PDF) de cada período do RREO e do RGF, cujos números vêm do Siconfi (tabela relatorios_fiscais).
CREATE TABLE IF NOT EXISTS planejamento (
  id SERIAL PRIMARY KEY,
  tipo TEXT NOT NULL CHECK (tipo IN ('ppa', 'ldo', 'loa')),
  ano_inicio INT NOT NULL, ano_fim INT NOT NULL CHECK (ano_fim >= ano_inicio),
  legislacao_id INT,                       -- ato principal na Legislação do portal
  ato TEXT NOT NULL DEFAULT '',            -- ou descrito (ex.: Lei nº 902, de 10/12/2025), quando não está na Legislação
  ato_data DATE,
  obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now(), atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tipo, ano_inicio)
);
CREATE TABLE IF NOT EXISTS planejamento_atos (   -- alterações e outros atos ligados ao PPA, à LDO ou à LOA
  id SERIAL PRIMARY KEY,
  planejamento_id INT NOT NULL REFERENCES planejamento(id) ON DELETE CASCADE,
  legislacao_id INT NOT NULL,
  UNIQUE (planejamento_id, legislacao_id)
);
CREATE TABLE IF NOT EXISTS planejamento_anexos (
  id SERIAL PRIMARY KEY,
  planejamento_id INT REFERENCES planejamento(id) ON DELETE CASCADE,   -- anexo do PPA, LDO ou LOA
  demonstrativo TEXT NOT NULL DEFAULT '', ano INT, periodo INT,         -- ou relatório completo do RREO/RGF de um período
  titulo TEXT NOT NULL DEFAULT '', url TEXT NOT NULL, tamanho INT,
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS planejamento_anexos_lrf ON planejamento_anexos (demonstrativo, ano, periodo) WHERE planejamento_id IS NULL;
CREATE INDEX IF NOT EXISTS relatorios_fiscais_periodo ON relatorios_fiscais (demonstrativo, ano, periodo, anexo);
