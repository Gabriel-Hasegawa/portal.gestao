-- Pessoal (08/12/2026, PNTP 6.1): carga horária, desligamento, término do contrato, forma de provimento e local de trabalho.
-- A API do Fiorilli (Pessoal/Servidores) já devolvia estes campos; o coletor passa a gravá-los. Outras fontes ficam vazias.
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS carga_horaria INT;             -- horas semanais
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS desligamento DATE;             -- exoneração, demissão ou inativação
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS termino DATE;                  -- término do contrato (temporários)
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS provimento TEXT NOT NULL DEFAULT '';      -- ex.: concurso público, comissão
ALTER TABLE servidores ADD COLUMN IF NOT EXISTS local_trabalho TEXT NOT NULL DEFAULT '';
