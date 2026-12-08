-- Empenhos (08/12/2026): classificação orçamentária completa e objeto, para os critérios 4.2 e 4.3 do PNTP.
-- A API do Fiorilli já devolvia estes campos; o coletor passa a gravá-los. Outras fontes ficam com texto vazio.
ALTER TABLE empenhos ADD COLUMN IF NOT EXISTS subfuncao TEXT NOT NULL DEFAULT '';        -- ex.: 122 - Administração Geral
ALTER TABLE empenhos ADD COLUMN IF NOT EXISTS natureza_codigo TEXT NOT NULL DEFAULT '';  -- ex.: 3.3.90.39.01 (categoria, grupo, modalidade, elemento, desdobramento)
ALTER TABLE empenhos ADD COLUMN IF NOT EXISTS funcional TEXT NOT NULL DEFAULT '';        -- funcional programática, ex.: 04.122.1005.2060.0000
ALTER TABLE empenhos ADD COLUMN IF NOT EXISTS objeto TEXT NOT NULL DEFAULT '';           -- descrição do bem ou serviço (histórico do empenho)
