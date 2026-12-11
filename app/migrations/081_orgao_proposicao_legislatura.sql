-- 11/12/2026: vínculo explícito da proposição à legislatura (isolamento por mandato no perfil do vereador). Idempotente.
ALTER TABLE proposicoes ADD COLUMN IF NOT EXISTS legislatura INT REFERENCES legislaturas(numero);
CREATE INDEX IF NOT EXISTS proposicoes_legislatura_idx ON proposicoes (legislatura, ano DESC, numero DESC);

-- Backfill idempotente: preenche proposicoes.legislatura cruzando proposicoes.ano com legislaturas.anos (ex.: 2017–2020)
UPDATE proposicoes p
   SET legislatura = (
       SELECT l.numero
         FROM legislaturas l
        WHERE l.anos ~ '^\d{4}\D+\d{4}$'
          AND p.ano BETWEEN (regexp_match(l.anos, '^(\d{4})\D+(\d{4})$'))[1]::int
                        AND (regexp_match(l.anos, '^(\d{4})\D+(\d{4})$'))[2]::int
        ORDER BY l.numero DESC
        LIMIT 1
   )
 WHERE p.legislatura IS NULL;

-- Backfill idempotente: corrige proposicao_autores.vereador_id para apontar ao mandato da legislatura da proposição
UPDATE proposicao_autores pa
   SET vereador_id = v.id
  FROM proposicoes p
  JOIN vereadores v ON v.legislatura = p.legislatura
 WHERE pa.proposicao_id = p.id
   AND p.legislatura IS NOT NULL
   AND lower(v.nome) = lower(pa.nome)
   AND pa.vereador_id IS DISTINCT FROM v.id;
