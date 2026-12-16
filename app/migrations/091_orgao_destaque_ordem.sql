-- 16/12/2026: destaque numerado nas listas (maior primeiro), com prazo (sem prazo: 7 dias a partir de destaque_em)
ALTER TABLE conteudos ADD COLUMN IF NOT EXISTS destaque_ordem INT NOT NULL DEFAULT 0;
ALTER TABLE conteudos ADD COLUMN IF NOT EXISTS destaque_ate DATE;
ALTER TABLE conteudos ADD COLUMN IF NOT EXISTS destaque_em DATE;
ALTER TABLE comunicados ADD COLUMN IF NOT EXISTS destaque_ordem INT NOT NULL DEFAULT 0;
ALTER TABLE comunicados ADD COLUMN IF NOT EXISTS destaque_ate DATE;
ALTER TABLE comunicados ADD COLUMN IF NOT EXISTS destaque_em DATE;
ALTER TABLE albuns ADD COLUMN IF NOT EXISTS destaque_ordem INT NOT NULL DEFAULT 0;
ALTER TABLE albuns ADD COLUMN IF NOT EXISTS destaque_ate DATE;
ALTER TABLE albuns ADD COLUMN IF NOT EXISTS destaque_em DATE;
