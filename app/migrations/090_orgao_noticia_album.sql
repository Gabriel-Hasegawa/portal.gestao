-- 16/12/2026: mini álbum da notícia (até 10 fotos) vira álbum em Fotos e vídeos, ligado à notícia
ALTER TABLE albuns ADD COLUMN IF NOT EXISTS conteudo_id INT REFERENCES conteudos(id) ON DELETE CASCADE;
CREATE UNIQUE INDEX IF NOT EXISTS albuns_conteudo_uq ON albuns (conteudo_id) WHERE conteudo_id IS NOT NULL;
ALTER TABLE album_fotos ADD COLUMN IF NOT EXISTS capa_noticia BOOLEAN NOT NULL DEFAULT FALSE;
