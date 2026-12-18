-- 18/12/2026: domínios secundários do órgão (console → Domínio e publicação). Cada um (e o www dele) redireciona (301) para o
-- domínio principal (orgaos.dominio). Vão na licença do órgão para o nó ("secundarios"). Idempotente.
ALTER TABLE orgaos ADD COLUMN IF NOT EXISTS dominios_secundarios TEXT[] NOT NULL DEFAULT '{}';
