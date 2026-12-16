-- 16/12/2026: prefeito(a) e vice-prefeito(a) atuais e galeria dos prefeitos (Estrutura organizacional)
CREATE TABLE IF NOT EXISTS governantes (
  id SERIAL PRIMARY KEY,
  cargo TEXT NOT NULL DEFAULT 'prefeito' CHECK (cargo IN ('prefeito', 'vice')),
  nome TEXT NOT NULL,
  foto TEXT NOT NULL DEFAULT '',
  foto_alt TEXT NOT NULL DEFAULT '',
  partido TEXT NOT NULL DEFAULT '',
  inicio DATE,
  fim DATE,
  bio TEXT NOT NULL DEFAULT '',
  bio_html TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  telefone TEXT NOT NULL DEFAULT '',
  ato TEXT NOT NULL DEFAULT '',
  ato_url TEXT NOT NULL DEFAULT '',
  origem TEXT NOT NULL DEFAULT '',            -- endereço de onde o registro foi importado (evita duplicar)
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS governantes_origem ON governantes (origem) WHERE origem <> '';
CREATE INDEX IF NOT EXISTS governantes_cargo ON governantes (cargo, inicio DESC);
