-- 16/12/2026: relatórios avulsos da Ouvidoria, do e-SIC e do Protocolo quando o serviço funciona em sistema externo
CREATE TABLE IF NOT EXISTS relatorios_atendimento (
  id SERIAL PRIMARY KEY,
  servico TEXT NOT NULL CHECK (servico IN ('esic', 'ouvidoria', 'protocolo')),
  titulo TEXT NOT NULL,
  ano INT,
  arquivo TEXT NOT NULL,
  ext TEXT NOT NULL,
  tamanho INT NOT NULL DEFAULT 0,
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS relatorios_atendimento_servico ON relatorios_atendimento (servico, ano DESC, id DESC);
