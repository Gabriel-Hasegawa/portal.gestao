-- 04/12/2026: ícone escolhido (biblioteca do portal) para cada serviço em destaque; vazio = automático pelo nome.
ALTER TABLE servicos_destaque ADD COLUMN IF NOT EXISTS icone TEXT NOT NULL DEFAULT '';
