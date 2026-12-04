-- Licitações cadastradas no painel (04/12/2026) e período de propostas (PNCP e cadastro), para a página abrir nas em aberto.
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS abertura TIMESTAMP;
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS encerramento TIMESTAMP;
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS criado_por TEXT NOT NULL DEFAULT '';
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS atualizado_em TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS licitacoes_fonte_idx ON licitacoes (fonte, encerramento);
