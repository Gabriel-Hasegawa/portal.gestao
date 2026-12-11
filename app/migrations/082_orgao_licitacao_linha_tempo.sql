-- Licitações (11/12/2026): agendamento da publicação do edital, modalidade e processo em campos separados,
-- vínculo com a contratação no PNCP e linha do tempo das movimentações do processo (portal e PNCP).
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS publicar_em TIMESTAMP;
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS modalidade_numero TEXT NOT NULL DEFAULT '';
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS modalidade_ano INT;
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS processo_numero TEXT NOT NULL DEFAULT '';
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS processo_ano INT;
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS pncp_id TEXT NOT NULL DEFAULT '';
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS pncp_situacao TEXT NOT NULL DEFAULT '';
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS pncp_homologado NUMERIC(16,2);
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS pncp_sync_em TIMESTAMPTZ;
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS pncp_erro TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS licitacoes_pncp_id_idx ON licitacoes (pncp_id) WHERE pncp_id <> '';
-- documentos que vieram do PNCP (origem_url = endereço do arquivo no PNCP)
ALTER TABLE licitacao_anexos ADD COLUMN IF NOT EXISTS origem TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS licitacao_eventos (
  id BIGSERIAL PRIMARY KEY, licitacao_id BIGINT NOT NULL REFERENCES licitacoes(id) ON DELETE CASCADE,
  quando TIMESTAMP NOT NULL DEFAULT (now() AT TIME ZONE 'America/Sao_Paulo'), texto TEXT NOT NULL,
  anexo_id BIGINT REFERENCES licitacao_anexos(id) ON DELETE SET NULL, url TEXT NOT NULL DEFAULT '',
  origem TEXT NOT NULL DEFAULT 'portal', chave TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS licitacao_eventos_lic_idx ON licitacao_eventos (licitacao_id, quando);
CREATE UNIQUE INDEX IF NOT EXISTS licitacao_eventos_chave_idx ON licitacao_eventos (licitacao_id, chave) WHERE chave <> '';
-- número e ano da modalidade a partir do número já cadastrado ("012/2026")
UPDATE licitacoes SET modalidade_numero = substring(numero from '^\s*([0-9A-Za-z.\-]+)\s*/'),
       modalidade_ano = substring(numero from '/\s*([0-9]{4})\s*$')::int
 WHERE fonte = 'manual' AND modalidade_numero = '' AND numero ~ '^\s*[0-9A-Za-z.\-]+\s*/\s*[0-9]{4}\s*$';
-- linha do tempo das licitações já cadastradas: a publicação e cada documento
INSERT INTO licitacao_eventos (licitacao_id, quando, texto, chave, criado_por)
  SELECT id, coalesce(data::timestamp, coletado_em AT TIME ZONE 'America/Sao_Paulo'),
         'O edital foi publicado no portal.' || CASE WHEN abertura IS NOT NULL THEN ' Realização: ' || to_char(abertura, 'DD/MM/YYYY "às" HH24:MI') || '.' ELSE '' END,
         'cadastro', criado_por
    FROM licitacoes WHERE fonte = 'manual'
  ON CONFLICT (licitacao_id, chave) WHERE chave <> '' DO NOTHING;
INSERT INTO licitacao_eventos (licitacao_id, quando, texto, anexo_id, chave, criado_por)
  SELECT a.licitacao_id, coalesce(a.data::timestamp, a.criado_em AT TIME ZONE 'America/Sao_Paulo'),
         'Arquivo cadastrado. ' || upper(a.tipo) || CASE WHEN a.titulo <> '' THEN ' / ' || a.titulo ELSE '' END || '.', a.id, 'doc:' || a.id, a.criado_por
    FROM licitacao_anexos a JOIN licitacoes l ON l.id = a.licitacao_id WHERE l.fonte = 'manual' AND a.origem = ''
  ON CONFLICT (licitacao_id, chave) WHERE chave <> '' DO NOTHING;
