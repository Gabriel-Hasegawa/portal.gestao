-- 09/12/2026 — Renúncia de receitas (PNTP 16.1 a 16.4): desonerações tributárias com a fundamentação legal, valores
-- previsto e realizado por espécie, beneficiários e projetos de incentivo à cultura e ao esporte. Cadastro do órgão
-- (a API de dados abertos da Fiorilli não tem essa listagem). Declarações de inexistência por ano ficam em config
-- ('renuncias').
CREATE TABLE IF NOT EXISTS renuncias (
  id SERIAL PRIMARY KEY,
  ano INT NOT NULL,
  especie TEXT NOT NULL DEFAULT '',
  tributo TEXT NOT NULL DEFAULT '',
  beneficio TEXT NOT NULL,
  legislacao_id INT,
  fundamento TEXT NOT NULL DEFAULT '',
  previsto NUMERIC(16,2),
  realizado NUMERIC(16,2),
  obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  alterado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS renuncias_ano ON renuncias (ano);

CREATE TABLE IF NOT EXISTS renuncia_beneficiarios (
  id SERIAL PRIMARY KEY,
  renuncia_id INT NOT NULL REFERENCES renuncias(id) ON DELETE CASCADE,
  ordem INT NOT NULL DEFAULT 0,
  nome TEXT NOT NULL,
  documento TEXT NOT NULL DEFAULT '',
  valor NUMERIC(16,2)
);
CREATE INDEX IF NOT EXISTS renuncia_beneficiarios_r ON renuncia_beneficiarios (renuncia_id);

CREATE TABLE IF NOT EXISTS incentivos_cultura (
  id SERIAL PRIMARY KEY,
  ano INT NOT NULL,
  area TEXT NOT NULL DEFAULT 'Cultura',
  projeto TEXT NOT NULL,
  beneficiario TEXT NOT NULL DEFAULT '',
  documento TEXT NOT NULL DEFAULT '',
  valor_aprovado NUMERIC(16,2),
  aprovado_em DATE,
  legislacao_id INT,
  fundamento TEXT NOT NULL DEFAULT '',
  obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  alterado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS incentivos_cultura_ano ON incentivos_cultura (ano);
