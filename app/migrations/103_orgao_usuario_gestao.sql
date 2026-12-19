-- 19/12/2026 (uni194): usuário técnico "Gestão" do órgão, usado pela equipe da plataforma pelo botão "Entrar no painel" do console.
-- O usuário em si é criado por app/acesso_gestao.py (garantir), na implantação e em toda atualização. Nunca tem senha.
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS gestao BOOLEAN NOT NULL DEFAULT FALSE;
CREATE UNIQUE INDEX IF NOT EXISTS usuarios_gestao_idx ON usuarios (gestao) WHERE gestao;
CREATE TABLE IF NOT EXISTS acessos_gestao (   -- passes já usados: cada um vale uma vez só
  nonce TEXT PRIMARY KEY, quem TEXT NOT NULL DEFAULT '', usado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
