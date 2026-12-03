-- 03/12/2026: "Avalie esta página" com nota de 0 a 5 e comentário; nota e comentário só aparecem no portal depois de publicados pela equipe
ALTER TABLE avaliacoes ALTER COLUMN util DROP NOT NULL;
ALTER TABLE avaliacoes ADD COLUMN IF NOT EXISTS nota INT;
ALTER TABLE avaliacoes DROP CONSTRAINT IF EXISTS avaliacoes_nota_check;
ALTER TABLE avaliacoes ADD CONSTRAINT avaliacoes_nota_check CHECK (nota IS NULL OR nota BETWEEN 0 AND 5);
ALTER TABLE avaliacoes ADD COLUMN IF NOT EXISTS publicado BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE avaliacoes ADD COLUMN IF NOT EXISTS publicado_em TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS avaliacoes_pub_idx ON avaliacoes (pagina) WHERE publicado;
