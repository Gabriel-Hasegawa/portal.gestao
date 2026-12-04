-- Estrutura organizacional (04/12/2026): miniatura (thumbnail) de cada unidade, mostrada no cartão da lista /estrutura.
-- Imagem institucional (fachada, brasão da secretaria, ambiente), enviada no painel; sem ela o cartão usa a foto da unidade.
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS miniatura TEXT NOT NULL DEFAULT '';
