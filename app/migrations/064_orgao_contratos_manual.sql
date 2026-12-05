-- Contratos (04/12/2026): cadastro no painel com os documentos (contrato, extrato, aditivos...), situação e link da fonte;
-- a página pública busca cada modalidade nas fontes que o órgão escolher (cadastro, PNCP ou sistema terceiro).
ALTER TABLE contratos ADD COLUMN IF NOT EXISTS situacao TEXT NOT NULL DEFAULT '';
ALTER TABLE contratos ADD COLUMN IF NOT EXISTS link TEXT NOT NULL DEFAULT '';
ALTER TABLE contratos ADD COLUMN IF NOT EXISTS criado_por TEXT NOT NULL DEFAULT '';
ALTER TABLE contratos ADD COLUMN IF NOT EXISTS atualizado_em TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS contratos_fonte_idx ON contratos (fonte, fim);
CREATE TABLE IF NOT EXISTS contrato_anexos (
  id BIGSERIAL PRIMARY KEY, contrato_id BIGINT NOT NULL REFERENCES contratos(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL, titulo TEXT NOT NULL DEFAULT '', url TEXT NOT NULL, tamanho BIGINT, data DATE,
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS contrato_anexos_con_idx ON contrato_anexos (contrato_id);
