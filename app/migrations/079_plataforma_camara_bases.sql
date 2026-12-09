-- 09/12/2026: Câmaras já cadastradas com o sistema GOVBR ou Fiorilli passam a coletar as próprias despesas, licitações,
-- contratos e pessoal (antes só os repasses). Só muda quem ainda tem a lista padrão antiga; reaplicar não altera nada.
UPDATE fontes SET params = jsonb_set(params, '{bases}', '["empenhos","despesas_unidade","licitacoes","contratos","servidores","transferencias"]'::jsonb)
 WHERE fonte = 'govbr' AND params ? 'recebedora' AND params->'bases' = '["transferencias"]'::jsonb;
UPDATE fontes SET params = jsonb_set(params, '{bases}', '["empenhos","despesas_unidade","licitacoes","contratos","servidores","transferencias","emendas"]'::jsonb)
 WHERE fonte = 'fiorilli' AND params ? 'recebedora' AND params->'bases' = '["transferencias","emendas"]'::jsonb;
