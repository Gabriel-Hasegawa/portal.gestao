-- 04/12/2026: cadastro manual de atos (origem 'cadastro') e repositório próprio dos documentos da Legislação.
-- pdf_url passa a apontar para /legislacao/arquivo/<hex>.<ext> quando o documento está guardado no portal; link_origem guarda
-- o endereço de onde ele foi baixado. baixar = na fila de download (worker / botão "Baixar agora").
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS html TEXT NOT NULL DEFAULT '';
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS link_origem TEXT NOT NULL DEFAULT '';
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS arquivo_tamanho BIGINT;
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS baixar BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS baixar_erro TEXT NOT NULL DEFAULT '';
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS baixar_tentativas INT NOT NULL DEFAULT 0;
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS criado_por TEXT NOT NULL DEFAULT '';
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS atualizado_em TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS legislacao_baixar_idx ON legislacao (id) WHERE baixar;
DO $$
DECLARE c TEXT;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint WHERE conrelid = 'legislacao'::regclass AND contype = 'c'
             AND pg_get_constraintdef(oid) LIKE '%origem%' AND pg_get_constraintdef(oid) NOT LIKE '%cadastro%' LOOP
    EXECUTE format('ALTER TABLE legislacao DROP CONSTRAINT %I', c);
  END LOOP;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'legislacao'::regclass AND conname = 'legislacao_origem_ok') THEN
    ALTER TABLE legislacao ADD CONSTRAINT legislacao_origem_ok CHECK (origem IN ('diario','importado','cadastro'));
  END IF;
END $$;
