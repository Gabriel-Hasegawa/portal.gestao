-- Documentos de cada fase das licitações cadastradas no painel (04/12/2026): edital, retificação, homologação,
-- ratificação, extrato do contrato etc. O edital que já estava no campo link passa a ser o primeiro documento.
CREATE TABLE IF NOT EXISTS licitacao_anexos (
  id BIGSERIAL PRIMARY KEY, licitacao_id BIGINT NOT NULL REFERENCES licitacoes(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL, titulo TEXT NOT NULL DEFAULT '', url TEXT NOT NULL, tamanho BIGINT, data DATE,
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS licitacao_anexos_lic_idx ON licitacao_anexos (licitacao_id);
INSERT INTO licitacao_anexos (licitacao_id, tipo, url, data)
  SELECT id, 'Edital', link, data FROM licitacoes l WHERE fonte='manual' AND link<>''
    AND NOT EXISTS (SELECT 1 FROM licitacao_anexos a WHERE a.licitacao_id=l.id);
UPDATE licitacoes SET link='' WHERE fonte='manual' AND link<>'';
