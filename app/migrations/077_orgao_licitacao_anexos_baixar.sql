-- Licitações por planilha (09/12/2026): os documentos dos links vão para o repositório do portal (fila no worker),
-- como na Legislação e nos Concursos; o endereço de origem fica registrado.
ALTER TABLE licitacao_anexos ADD COLUMN IF NOT EXISTS origem_url TEXT NOT NULL DEFAULT '';
ALTER TABLE licitacao_anexos ADD COLUMN IF NOT EXISTS baixar BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE licitacao_anexos ADD COLUMN IF NOT EXISTS baixar_tentativas INT NOT NULL DEFAULT 0;
ALTER TABLE licitacao_anexos ADD COLUMN IF NOT EXISTS baixar_erro TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS licitacao_anexos_baixar_idx ON licitacao_anexos (baixar) WHERE baixar;
