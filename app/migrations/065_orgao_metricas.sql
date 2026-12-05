-- Métricas de acesso do portal (05/12/2026): contagem própria, sem cookie e sem IP.
-- portal_acessos: visualizações por dia, seção e caminho (sem a query string).
-- portal_visitantes: um código por visitante e por dia (hash de IP + navegador + dia, com segredo); serve só para contar visitantes únicos.
CREATE TABLE IF NOT EXISTS portal_acessos (dia DATE NOT NULL, secao TEXT NOT NULL, caminho TEXT NOT NULL, n INT NOT NULL DEFAULT 0, PRIMARY KEY (dia, secao, caminho));
CREATE INDEX IF NOT EXISTS portal_acessos_secao ON portal_acessos (secao, dia);
CREATE TABLE IF NOT EXISTS portal_visitantes (dia DATE NOT NULL, chave TEXT NOT NULL, PRIMARY KEY (dia, chave));
