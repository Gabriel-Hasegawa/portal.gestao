-- Convênios e parcerias (08/12/2026, PNTP 5.1 a 5.3): recebidos, concedidos e sem repasse de recursos. Os recebidos também
-- vêm das fontes públicas (Transferegov, Portal da Transparência da CGU e Governo de SP); o órgão completa o que a fonte não
-- traz (inteiro teor, valores, vigência). Campos corrigidos à mão (editados) não são sobrescritos pela coleta.
CREATE TABLE IF NOT EXISTS convenios (
  id SERIAL PRIMARY KEY,
  tipo TEXT NOT NULL CHECK (tipo IN ('Recebido', 'Concedido', 'Sem repasse')),
  chave TEXT UNIQUE,                        -- chave natural do registro coletado; NULL no cadastro manual
  fonte TEXT NOT NULL DEFAULT 'manual',     -- manual, transferegov, cgu, sp
  numero TEXT NOT NULL DEFAULT '', ano INT NOT NULL,
  modalidade TEXT NOT NULL DEFAULT '',      -- convênio, termo de fomento, transferência especial, fundo a fundo, acordo de cooperação...
  parte TEXT NOT NULL DEFAULT '', parte_cnpj TEXT NOT NULL DEFAULT '',
  objeto TEXT NOT NULL DEFAULT '', obrigacoes TEXT NOT NULL DEFAULT '',
  inicio DATE, fim DATE, situacao TEXT NOT NULL DEFAULT '',
  valor_previsto NUMERIC(16,2), contrapartida NUMERIC(16,2), valor_realizado NUMERIC(16,2),
  legislacao_id INT, link TEXT NOT NULL DEFAULT '',
  documento TEXT NOT NULL DEFAULT '', documento_tamanho INT,
  obs TEXT NOT NULL DEFAULT '',
  editados TEXT[] NOT NULL DEFAULT '{}',
  publicado BOOLEAN NOT NULL DEFAULT TRUE,
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  coletado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS convenios_tipo_ano ON convenios (tipo, ano);
CREATE TABLE IF NOT EXISTS convenio_aditivos (
  id SERIAL PRIMARY KEY,
  convenio_id INT NOT NULL REFERENCES convenios(id) ON DELETE CASCADE,
  numero TEXT NOT NULL DEFAULT '', data DATE, descricao TEXT NOT NULL DEFAULT '',
  documento TEXT NOT NULL DEFAULT '', tamanho INT,
  criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
