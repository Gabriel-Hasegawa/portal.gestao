-- 09/12/2026: tabela de valores das diárias também no formato da norma (ex.: Lei 826/2022, art. 5º, § 1º: código, local ou
-- distância, sem pernoite, com pernoite), ao lado da tabela completa por cargo e destino.
ALTER TABLE diarias_tabelas ADD COLUMN IF NOT EXISTS simples_titulo TEXT NOT NULL DEFAULT '';
ALTER TABLE diarias_tabelas ADD COLUMN IF NOT EXISTS simples_col1 TEXT NOT NULL DEFAULT 'Sem pernoite';
ALTER TABLE diarias_tabelas ADD COLUMN IF NOT EXISTS simples_col2 TEXT NOT NULL DEFAULT 'Com pernoite';
CREATE TABLE IF NOT EXISTS diarias_simples (
  id SERIAL PRIMARY KEY, tabela_id INT NOT NULL REFERENCES diarias_tabelas(id) ON DELETE CASCADE, ordem INT NOT NULL DEFAULT 0,
  codigo TEXT NOT NULL DEFAULT '', descricao TEXT NOT NULL, valor1 NUMERIC(12,2), valor2 NUMERIC(12,2), obs TEXT NOT NULL DEFAULT '');
