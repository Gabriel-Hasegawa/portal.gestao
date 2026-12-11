-- 11/12/2026: retrato da contratação no PNCP (itens e resultados, atas, contratos e empenhos) para o painel da página da licitação
ALTER TABLE licitacoes ADD COLUMN IF NOT EXISTS pncp_dados JSONB;
