-- 16/12/2026: julgamento das contas anuais do Prefeito pela Câmara (PNTP 11.3 e 11.4), por exercício, ligado ao prefeito da época
CREATE TABLE IF NOT EXISTS contas_prefeito (
  id SERIAL PRIMARY KEY,
  exercicio INT NOT NULL UNIQUE,
  resultado TEXT NOT NULL DEFAULT '',
  tce_processo TEXT NOT NULL DEFAULT '',
  tce_parecer TEXT NOT NULL DEFAULT '',
  tce_data DATE,
  tce_url TEXT NOT NULL DEFAULT '',
  decreto TEXT NOT NULL DEFAULT '',
  decreto_data DATE,
  decreto_url TEXT NOT NULL DEFAULT '',
  ata_url TEXT NOT NULL DEFAULT '',
  obs TEXT NOT NULL DEFAULT '',
  governante_id INT REFERENCES governantes(id) ON DELETE SET NULL,
  origem TEXT NOT NULL DEFAULT '',
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
