-- Saúde (11/12/2026, PNTP 18.1, 18.2 e 18.5): o que vem do DigiSUS Gestor e da API de dados abertos do Ministério da Saúde.
CREATE TABLE IF NOT EXISTS saude_instrumentos (
  id SERIAL PRIMARY KEY,
  chave TEXT NOT NULL UNIQUE,
  fonte TEXT NOT NULL DEFAULT 'digisus',
  ano INT NOT NULL,
  ano_fim INT,
  periodo TEXT NOT NULL DEFAULT '',
  tipo TEXT NOT NULL,
  ordem INT NOT NULL DEFAULT 9,
  documento TEXT NOT NULL DEFAULT '',
  situacao TEXT NOT NULL DEFAULT '',
  data DATE,
  url TEXT NOT NULL DEFAULT '',
  coletado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS saude_unidades (
  id SERIAL PRIMARY KEY,
  chave TEXT NOT NULL UNIQUE,
  fonte TEXT NOT NULL DEFAULT 'cnes',
  ano INT NOT NULL,
  cnes TEXT NOT NULL DEFAULT '',
  nome TEXT NOT NULL DEFAULT '',
  tipo TEXT NOT NULL DEFAULT '',
  esfera TEXT NOT NULL DEFAULT '',
  endereco TEXT NOT NULL DEFAULT '',
  telefone TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  turno TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '',
  coletado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS saude_estoque (
  id SERIAL PRIMARY KEY,
  chave TEXT NOT NULL UNIQUE,
  fonte TEXT NOT NULL DEFAULT 'bnafar',
  ano INT NOT NULL,
  posicao DATE,
  cnes TEXT NOT NULL DEFAULT '',
  unidade TEXT NOT NULL DEFAULT '',
  catmat TEXT NOT NULL DEFAULT '',
  produto TEXT NOT NULL DEFAULT '',
  programa TEXT NOT NULL DEFAULT '',
  quantidade NUMERIC,
  validade DATE,
  coletado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
