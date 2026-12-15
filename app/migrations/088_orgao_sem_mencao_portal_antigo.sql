-- 15/12/2026: o portal não diz de onde veio o registro ou o documento (só cargas por API citam a fonte).
-- Tira as menções ao "portal anterior"/"site antigo" gravadas pelas importações; a marca técnica que evita
-- repetir anexos do site antigo passa para documentos.origem_ref (não aparece para o público).
ALTER TABLE documentos ADD COLUMN IF NOT EXISTS origem_ref text NOT NULL DEFAULT '';
UPDATE documentos SET origem_ref = substring(descricao from '\[site antigo [^]]*\]') WHERE descricao LIKE '%[site antigo %';
UPDATE documentos SET descricao = '' WHERE descricao LIKE '%documento migrado do portal anterior%' OR descricao LIKE '%[site antigo %';
UPDATE tramitacao SET descricao = regexp_replace(descricao, '\s*Registro migrado do portal anterior\.?', '', 'g') WHERE descricao LIKE '%migrado do portal anterior%';
UPDATE conteudos SET html = regexp_replace(html, '<p><em>Publicado originalmente em [0-9/]+ no portal anterior\.</em></p>', '', 'g'),
                     texto = btrim(regexp_replace(texto, '\s*Publicado originalmente em [0-9/]+ no portal anterior\.', '', 'g')),
                     resumo = btrim(regexp_replace(resumo, '\s*Publicado originalmente em [0-9/]+ no portal anterior\.', '', 'g'))
 WHERE html LIKE '%no portal anterior.%' OR texto LIKE '%no portal anterior.%' OR resumo LIKE '%no portal anterior.%';
UPDATE albuns SET descricao = btrim(regexp_replace(descricao, '\s*Fotos migradas do portal anterior\.', '', 'g')) WHERE descricao LIKE '%Fotos migradas do portal anterior%';
UPDATE album_fotos SET credito = 'Acervo do órgão' WHERE credito = 'Portal anterior do órgão';
UPDATE midias SET credito = 'Acervo do órgão' WHERE credito = 'Portal anterior do órgão';
