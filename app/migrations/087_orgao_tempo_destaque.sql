-- 14/12/2026: a previsão do tempo aparece flutuando sobre a foto do banner; no painel ela passa a ficar na região Destaque,
-- logo depois do banner (só quando o banner está visível; sem ele, continua como faixa na área principal).
UPDATE blocos SET regiao = 'destaque', ordem = (SELECT h.ordem FROM blocos h WHERE h.pagina = 'home' AND h.chave = 'hero')
 WHERE pagina = 'home' AND chave = 'tempo' AND regiao = 'principal'
   AND EXISTS (SELECT 1 FROM blocos h WHERE h.pagina = 'home' AND h.chave = 'hero' AND h.visivel);
WITH r AS (SELECT id, row_number() OVER (ORDER BY ordem, (chave = 'tempo'), id) n FROM blocos WHERE pagina = 'home')
UPDATE blocos b SET ordem = r.n FROM r WHERE b.id = r.id AND b.ordem IS DISTINCT FROM r.n;
