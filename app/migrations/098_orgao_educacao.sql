-- 16/12/2026: Educação (PNTP 19.1 a 19.3): documentos, lista de espera das creches, Conselho do Fundeb e repasses (FNDE e Fundeb)
CREATE TABLE IF NOT EXISTS edu_documentos (
  id SERIAL PRIMARY KEY, tipo TEXT NOT NULL, titulo TEXT NOT NULL, ano INT, data DATE, url TEXT NOT NULL DEFAULT '',
  origem TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS edu_creche_espera (
  id SERIAL PRIMARY KEY, data_ref DATE NOT NULL, unidade TEXT NOT NULL DEFAULT '', faixa TEXT NOT NULL DEFAULT '', quantidade INT NOT NULL DEFAULT 0,
  url TEXT NOT NULL DEFAULT '', obs TEXT NOT NULL DEFAULT '', origem TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS edu_conselho (
  id SERIAL PRIMARY KEY, nome TEXT NOT NULL, representacao TEXT NOT NULL DEFAULT '', funcao TEXT NOT NULL DEFAULT '', inicio DATE, fim DATE,
  origem TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS edu_repasses (
  id SERIAL PRIMARY KEY, chave TEXT UNIQUE NOT NULL, fonte TEXT NOT NULL DEFAULT 'cadastro', ano INT NOT NULL, mes INT, data DATE,
  programa TEXT NOT NULL, detalhe TEXT NOT NULL DEFAULT '', documento TEXT NOT NULL DEFAULT '', valor NUMERIC(16,2) NOT NULL DEFAULT 0,
  origem TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS edu_repasses_ano_idx ON edu_repasses (ano, programa);
