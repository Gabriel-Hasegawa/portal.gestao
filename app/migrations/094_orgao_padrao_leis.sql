-- 16/12/2026: padrão remuneratório pelas leis (PNTP 6.3): cargos com a referência salarial e as leis que fixam o valor das referências
ALTER TABLE legislacao ADD COLUMN IF NOT EXISTS alteracao_salarial BOOLEAN NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS cargos_referencias (
  id SERIAL PRIMARY KEY,
  cargo TEXT NOT NULL,
  referencia TEXT NOT NULL DEFAULT '',
  vinculo TEXT NOT NULL DEFAULT 'efetivo',
  legislacao_id INT REFERENCES legislacao(id) ON DELETE SET NULL,
  ato TEXT NOT NULL DEFAULT '',                 -- lei que cria o cargo ou fixa a referência, como foi escrita
  ordem INT NOT NULL DEFAULT 0,
  criado_por TEXT NOT NULL DEFAULT '',
  atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
