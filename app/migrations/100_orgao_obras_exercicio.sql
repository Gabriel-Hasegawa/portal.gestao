-- 17/12/2026: obras paralisadas — registro por exercício ("não houve obra paralisada"), sem PDF
ALTER TABLE obra_declaracoes ADD COLUMN IF NOT EXISTS ano INT;
UPDATE obra_declaracoes SET ano = extract(year from data_ref)::int WHERE ano IS NULL;
DELETE FROM obra_declaracoes d USING obra_declaracoes e WHERE d.ano = e.ano AND d.id < e.id;
CREATE UNIQUE INDEX IF NOT EXISTS obra_declaracoes_ano ON obra_declaracoes (ano);
