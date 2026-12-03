-- 03/12/2026: o SMTP do órgão deixa de ser "do atendimento" e passa a ser o e-mail de saída de todo o portal
-- (e-SIC, Ouvidoria e qualquer serviço que envie e-mail). Mesmos dados, mesma senha cifrada; só muda o nome da tabela.
DO $$ BEGIN
  IF to_regclass('atendimento_smtp') IS NOT NULL AND to_regclass('smtp_portal') IS NULL THEN
    ALTER TABLE atendimento_smtp RENAME TO smtp_portal;
  ELSIF to_regclass('atendimento_smtp') IS NOT NULL THEN
    -- as duas existem (não deveria): mantém a do portal e só traz a antiga se a do portal estiver vazia
    INSERT INTO smtp_portal SELECT * FROM atendimento_smtp ON CONFLICT (id) DO NOTHING;
    DROP TABLE atendimento_smtp;
  END IF;
END $$;
CREATE TABLE IF NOT EXISTS smtp_portal (
  id INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  servidor TEXT NOT NULL, porta INT NOT NULL, seguranca TEXT NOT NULL CHECK (seguranca IN ('ssl','starttls','nenhuma')),
  usuario TEXT NOT NULL DEFAULT '', senha_cifrada TEXT NOT NULL DEFAULT '', remetente TEXT NOT NULL, remetente_nome TEXT NOT NULL DEFAULT '',
  atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(), atualizado_por TEXT NOT NULL DEFAULT '',
  teste_em TIMESTAMPTZ, teste_resultado TEXT NOT NULL DEFAULT ''
);
