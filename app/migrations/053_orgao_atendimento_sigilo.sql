-- 03/12/2026: e-SIC e Ouvidoria com três modos — identificado, sigiloso (identidade preservada: o órgão não vê quem pediu;
-- o sistema usa o e-mail só para os avisos) e anônimo. CPF e telefone opcionais (identificado e sigiloso).
ALTER TABLE esic ADD COLUMN IF NOT EXISTS modo TEXT NOT NULL DEFAULT 'identificado';
UPDATE esic SET modo='anonimo' WHERE anonimo AND modo<>'anonimo';
ALTER TABLE esic DROP CONSTRAINT IF EXISTS esic_modo_check;
ALTER TABLE esic ADD CONSTRAINT esic_modo_check CHECK (modo IN ('identificado','sigiloso','anonimo'));
ALTER TABLE esic ADD COLUMN IF NOT EXISTS cpf TEXT NOT NULL DEFAULT '';        -- só dígitos; nunca exibido completo
ALTER TABLE esic ADD COLUMN IF NOT EXISTS telefone TEXT NOT NULL DEFAULT '';
