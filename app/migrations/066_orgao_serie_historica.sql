-- Série histórica das métricas da Transparência (07/12/2026). Banco de CADA ÓRGÃO. Idempotente.
-- (A 055 fica reservada para a estrutura organizacional, ainda fora do main.)
--
-- Os coletores só leem o ano corrente e substituem o que a fonte devolve; esta tabela guarda o NÚMERO apurado de cada mês
-- e de cada ano, para que a série continue no ar mesmo que a fonte deixe de devolver anos antigos ou que o sistema mude.
-- Um período "fechado" não é mais sobrescrito: se a fonte mudar depois, a diferença vira uma revisão para o órgão decidir.
CREATE TABLE IF NOT EXISTS serie_historica (
  metrica TEXT NOT NULL,
  ano INT NOT NULL,
  mes INT NOT NULL CHECK (mes BETWEEN 0 AND 12),   -- 0 = o ano todo
  recorte TEXT NOT NULL DEFAULT '',                -- '' = total; senão o grupo (modalidade, função, unidade, fornecedor...)
  valor NUMERIC(18,2),
  quantidade INT,
  origem TEXT NOT NULL DEFAULT '',                 -- de onde foi apurado (tabela e fonte)
  parcial BOOLEAN NOT NULL DEFAULT FALSE,          -- período em andamento
  fechado BOOLEAN NOT NULL DEFAULT FALSE,          -- período encerrado: não muda sem decisão registrada
  apurado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (metrica, ano, mes, recorte)
);
CREATE INDEX IF NOT EXISTS serie_historica_ano_idx ON serie_historica (ano, mes);

CREATE TABLE IF NOT EXISTS serie_historica_revisoes (
  id BIGSERIAL PRIMARY KEY,
  metrica TEXT NOT NULL, ano INT NOT NULL, mes INT NOT NULL, recorte TEXT NOT NULL DEFAULT '',
  valor_antes NUMERIC(18,2), valor_novo NUMERIC(18,2), qtd_antes INT, qtd_nova INT, origem TEXT NOT NULL DEFAULT '',
  situacao TEXT NOT NULL DEFAULT 'pendente' CHECK (situacao IN ('pendente', 'aceita', 'recusada')),
  motivo TEXT NOT NULL DEFAULT '', usuario TEXT NOT NULL DEFAULT '',
  detectada_em TIMESTAMPTZ NOT NULL DEFAULT now(), decidida_em TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS serie_historica_revisoes_sit_idx ON serie_historica_revisoes (situacao, metrica, ano);

-- Carga de anos anteriores pedida no painel e executada pelo worker (uma por vez)
CREATE TABLE IF NOT EXISTS serie_historica_cargas (
  id BIGSERIAL PRIMARY KEY,
  ano INT NOT NULL,
  situacao TEXT NOT NULL DEFAULT 'pendente' CHECK (situacao IN ('pendente', 'rodando', 'ok', 'falha')),
  mensagem TEXT NOT NULL DEFAULT '',
  pedido_por TEXT NOT NULL DEFAULT '', pedido_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  inicio TIMESTAMPTZ, fim TIMESTAMPTZ
);
