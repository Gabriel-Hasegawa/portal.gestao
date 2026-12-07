-- Estrutura organizacional (07/12/2026): modo de cadastro de cada unidade. 'completo' = todas as abas (como era);
-- 'simples' = só o essencial numa tela (nome, vínculo, contatos e responsável sem exigir ato), para unidades que não têm
-- todas as informações. Pode trocar a qualquer hora; nada é apagado ao trocar.
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS cadastro TEXT NOT NULL DEFAULT 'completo';
