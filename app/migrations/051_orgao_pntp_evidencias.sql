-- Autoavaliação PNTP (30/11/2026): checklist de evidências por critério — para cada item de verificação, onde o portal atende
-- (página e seção). evidencias: {"disponibilidade": {"pagina": "/transparencia/despesas", "secao": "Tabela de empenhos"}, ...}.
-- Vale também para os critérios medidos pelo portal (só registra o local; a nota continua a da medição automática).
ALTER TABLE pntp_marcacoes ADD COLUMN IF NOT EXISTS evidencias JSONB NOT NULL DEFAULT '{}';
