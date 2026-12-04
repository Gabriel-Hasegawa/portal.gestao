-- 04/12/2026: a galeria de vídeos passa a ser de vídeos ENVIADOS ao portal (arquivo próprio em /midia).
-- Os vídeos do YouTube aparecem no bloco "Nas redes"; as linhas antigas com youtube_id ficam até o órgão apagar.
ALTER TABLE videos ADD COLUMN IF NOT EXISTS arquivo TEXT NOT NULL DEFAULT '';
ALTER TABLE videos ADD COLUMN IF NOT EXISTS capa TEXT NOT NULL DEFAULT '';
ALTER TABLE videos ADD COLUMN IF NOT EXISTS tamanho BIGINT;
DO $$
DECLARE c TEXT;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint WHERE conrelid = 'videos'::regclass AND contype = 'c'
             AND pg_get_constraintdef(oid) LIKE '%exemplo%' AND pg_get_constraintdef(oid) NOT LIKE '%arquivo%' LOOP
    EXECUTE format('ALTER TABLE videos DROP CONSTRAINT %I', c);
  END LOOP;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'videos'::regclass AND conname = 'videos_origem_check') THEN
    ALTER TABLE videos ADD CONSTRAINT videos_origem_check CHECK (exemplo OR youtube_id <> '' OR arquivo <> '');
  END IF;
END $$;
