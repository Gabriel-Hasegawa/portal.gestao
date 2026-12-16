-- 16/12/2026: tabela de valores das diárias com o link da legislação que fixa os valores (site oficial, Leis Municipais…)
ALTER TABLE diarias_tabelas ADD COLUMN IF NOT EXISTS legislacao_link TEXT NOT NULL DEFAULT '';
