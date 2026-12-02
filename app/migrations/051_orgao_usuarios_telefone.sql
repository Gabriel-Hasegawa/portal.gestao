-- Telefone de contato dos usuários do painel (02/12/2026). Banco de CADA ÓRGÃO. Idempotente.
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS telefone TEXT NOT NULL DEFAULT '';
