-- 21/12/2026: correções de texto nos dados do Legislativo. Idempotente; só mexe no que está errado.
-- 1) Acentuação corrompida (UTF-8 lido como Windows-1252: "CÃ¢mara", "â€”") no perfil dos vereadores: crédito, descrição da foto e biografia.
--    Texto que não volta limpo para UTF-8 fica como está.
-- 2) Situações de proposições que só diferem em maiúsculas ("Encaminhada ao presidente" / "Presidente"): fica a grafia mais usada.
DO $$
DECLARE r record; c text; novo text;
BEGIN
  IF to_regclass('vereadores') IS NOT NULL THEN
    FOR r IN SELECT id FROM vereadores WHERE foto_credito ~ '(Ã|â€)' OR foto_alt ~ '(Ã|â€)' OR bio ~ '(Ã|â€)' LOOP
      FOREACH c IN ARRAY ARRAY['foto_credito', 'foto_alt', 'bio'] LOOP
        BEGIN
          novo := NULL;
          EXECUTE format('SELECT convert_from(convert_to(%I, ''WIN1252''), ''UTF8'') FROM vereadores WHERE id=$1 AND %I ~ ''(Ã|â€)''', c, c) INTO novo USING r.id;
          IF novo IS NOT NULL THEN
            EXECUTE format('UPDATE vereadores SET %I=$1 WHERE id=$2', c) USING novo, r.id;
          END IF;
        EXCEPTION WHEN others THEN NULL;
        END;
      END LOOP;
    END LOOP;
  END IF;
  IF to_regclass('proposicoes') IS NOT NULL THEN
    UPDATE proposicoes p SET situacao = m.s
      FROM (SELECT lower(situacao) k, (array_agg(situacao ORDER BY n DESC, situacao))[1] s
              FROM (SELECT situacao, count(*) n FROM proposicoes GROUP BY 1) x GROUP BY 1 HAVING count(*) > 1) m
     WHERE lower(p.situacao) = m.k AND p.situacao <> m.s;
  END IF;
END $$;
