-- 11/12/2026: dados de consultas externas (bases da Transparência, ex.: saúde do DigiSUS, CNES e BNAFAR) publicados no perfil da unidade.
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS consultas JSONB NOT NULL DEFAULT '[]';
