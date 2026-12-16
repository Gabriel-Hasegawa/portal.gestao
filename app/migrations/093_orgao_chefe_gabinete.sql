-- 16/12/2026: chefe de gabinete junto do prefeito(a) e do vice (Estrutura organizacional)
ALTER TABLE governantes DROP CONSTRAINT IF EXISTS governantes_cargo_check;
ALTER TABLE governantes ADD CONSTRAINT governantes_cargo_check CHECK (cargo IN ('prefeito', 'vice', 'chefe_gabinete'));
