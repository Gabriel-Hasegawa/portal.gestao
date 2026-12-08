-- Emendas parlamentares da Prefeitura (08/12/2026, PNTP 17.1 a 17.3): federais, estaduais e municipais do cadastro de emendas
-- do sistema contábil (Fiorilli, CadEmendasImpositivas). Na Câmara continua só a municipal (impositivas dos vereadores).
ALTER TABLE emendas ADD COLUMN IF NOT EXISTS esfera TEXT NOT NULL DEFAULT 'MUNICIPAL';   -- FEDERAL, ESTADUAL ou MUNICIPAL
ALTER TABLE emendas ADD COLUMN IF NOT EXISTS tipo_emenda TEXT NOT NULL DEFAULT '';        -- individual, bancada...
ALTER TABLE emendas ADD COLUMN IF NOT EXISTS transferencia TEXT NOT NULL DEFAULT '';      -- forma de repasse
ALTER TABLE emendas ADD COLUMN IF NOT EXISTS beneficiario TEXT NOT NULL DEFAULT '';
