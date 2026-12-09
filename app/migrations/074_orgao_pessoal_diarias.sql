-- Pessoal e diárias (09/12/2026, PNTP 6.3 a 6.5, 7.1 e 7.2).
-- Folha: referência salarial, valor inicial do cargo e ato de criação (Fiorilli), para o padrão remuneratório (6.3).
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS referencia TEXT NOT NULL DEFAULT '';
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS valor_inicial NUMERIC(14,2);
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS ato_cargo TEXT NOT NULL DEFAULT '';

-- Estagiários (6.4) e terceirizados (6.5): cadastro do órgão. coletado_em = última alteração ou conferência da lista.
CREATE TABLE IF NOT EXISTS estagiarios (
  id SERIAL PRIMARY KEY, chave TEXT UNIQUE, fonte TEXT NOT NULL DEFAULT 'manual', ano INT NOT NULL,
  nome TEXT NOT NULL, instituicao TEXT NOT NULL DEFAULT '', curso TEXT NOT NULL DEFAULT '', lotacao TEXT NOT NULL DEFAULT '',
  carga_horaria INT, bolsa NUMERIC(12,2), inicio DATE NOT NULL, fim DATE, desligamento DATE, obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT, criado_em TIMESTAMPTZ NOT NULL DEFAULT now(), coletado_em TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS estagiarios_periodo ON estagiarios (inicio, fim);
CREATE TABLE IF NOT EXISTS terceirizados (
  id SERIAL PRIMARY KEY, chave TEXT UNIQUE, fonte TEXT NOT NULL DEFAULT 'manual', ano INT NOT NULL,
  nome TEXT NOT NULL, funcao TEXT NOT NULL DEFAULT '', empresa TEXT NOT NULL DEFAULT '', empresa_cnpj TEXT NOT NULL DEFAULT '',
  contrato TEXT NOT NULL DEFAULT '', lotacao TEXT NOT NULL DEFAULT '', inicio DATE NOT NULL, fim DATE, desligamento DATE,
  obs TEXT NOT NULL DEFAULT '', criado_por TEXT, criado_em TIMESTAMPTZ NOT NULL DEFAULT now(), coletado_em TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS terceirizados_periodo ON terceirizados (inicio, fim);

-- Diárias pagas (7.1): o que o histórico do empenho informa (lido pelo coletor) e o cargo achado na folha.
ALTER TABLE diarias ADD COLUMN IF NOT EXISTS quantidade NUMERIC(6,1);
ALTER TABLE diarias ADD COLUMN IF NOT EXISTS saida DATE;
ALTER TABLE diarias ADD COLUMN IF NOT EXISTS retorno DATE;
ALTER TABLE diarias ADD COLUMN IF NOT EXISTS destino TEXT NOT NULL DEFAULT '';
ALTER TABLE diarias ADD COLUMN IF NOT EXISTS finalidade TEXT NOT NULL DEFAULT '';
ALTER TABLE diarias ADD COLUMN IF NOT EXISTS cargo_origem TEXT NOT NULL DEFAULT '';
-- complemento feito no painel (pela chave do pagamento): a coleta não sobrescreve
CREATE TABLE IF NOT EXISTS diarias_complemento (
  chave TEXT PRIMARY KEY, cargo TEXT NOT NULL DEFAULT '', quantidade NUMERIC(6,1), saida DATE, retorno DATE,
  destino TEXT NOT NULL DEFAULT '', finalidade TEXT NOT NULL DEFAULT '', por TEXT, em TIMESTAMPTZ NOT NULL DEFAULT now());

-- Tabela de valores das diárias (7.2), com a vigência e a norma que a fixa
CREATE TABLE IF NOT EXISTS diarias_tabelas (
  id SERIAL PRIMARY KEY, inicio DATE NOT NULL, fim DATE, legislacao_id INT, norma TEXT NOT NULL DEFAULT '',
  documento TEXT NOT NULL DEFAULT '', documento_tamanho BIGINT, obs TEXT NOT NULL DEFAULT '',
  criado_por TEXT, criado_em TIMESTAMPTZ NOT NULL DEFAULT now(), alterado_em TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS diarias_valores (
  id SERIAL PRIMARY KEY, tabela_id INT NOT NULL REFERENCES diarias_tabelas(id) ON DELETE CASCADE, ordem INT NOT NULL DEFAULT 0,
  categoria TEXT NOT NULL, dentro_estado NUMERIC(12,2), fora_estado NUMERIC(12,2), fora_pais NUMERIC(12,2), obs TEXT NOT NULL DEFAULT '');
