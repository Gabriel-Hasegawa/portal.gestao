-- 16/12/2026: Obras (PNTP 10.1 a 10.4): cadastro com localização, planilha contratada, medições, arquivos, paralisação e declaração
CREATE TABLE IF NOT EXISTS obras (
  id SERIAL PRIMARY KEY, titulo TEXT NOT NULL, objeto TEXT NOT NULL DEFAULT '', tipo TEXT NOT NULL DEFAULT '', categoria TEXT NOT NULL DEFAULT '',
  endereco TEXT NOT NULL DEFAULT '', bairro TEXT NOT NULL DEFAULT '', lat DOUBLE PRECISION, lon DOUBLE PRECISION,
  empresa TEXT NOT NULL DEFAULT '', empresa_cnpj TEXT NOT NULL DEFAULT '', contrato_id BIGINT, contrato_numero TEXT NOT NULL DEFAULT '', processo TEXT NOT NULL DEFAULT '',
  valor NUMERIC(16,2), fonte_recurso TEXT NOT NULL DEFAULT '', inicio DATE, previsao DATE, conclusao DATE,
  situacao TEXT NOT NULL DEFAULT 'andamento', percentual NUMERIC(5,2) NOT NULL DEFAULT 0,
  par_motivo TEXT NOT NULL DEFAULT '', par_responsavel TEXT NOT NULL DEFAULT '', par_desde DATE, par_reinicio DATE,
  responsavel_tecnico TEXT NOT NULL DEFAULT '', fiscal TEXT NOT NULL DEFAULT '', publicado BOOLEAN NOT NULL DEFAULT TRUE,
  origem TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now(), atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS obra_itens (
  id SERIAL PRIMARY KEY, obra_id INT NOT NULL REFERENCES obras(id) ON DELETE CASCADE, ordem INT NOT NULL DEFAULT 0, item TEXT NOT NULL DEFAULT '',
  descricao TEXT NOT NULL, unidade TEXT NOT NULL DEFAULT '', quantidade NUMERIC(16,4) NOT NULL DEFAULT 0, preco_unit NUMERIC(16,4) NOT NULL DEFAULT 0,
  total NUMERIC(16,2) NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS obra_medicoes (
  id SERIAL PRIMARY KEY, obra_id INT NOT NULL REFERENCES obras(id) ON DELETE CASCADE, numero INT NOT NULL DEFAULT 1, data DATE NOT NULL,
  periodo_ini DATE, periodo_fim DATE, valor_medido NUMERIC(16,2) NOT NULL DEFAULT 0, valor_pago NUMERIC(16,2) NOT NULL DEFAULT 0, data_pagamento DATE,
  percentual NUMERIC(5,2), obs TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS obra_medicao_itens (
  medicao_id INT NOT NULL REFERENCES obra_medicoes(id) ON DELETE CASCADE, item_id INT NOT NULL REFERENCES obra_itens(id) ON DELETE CASCADE,
  quantidade NUMERIC(16,4) NOT NULL DEFAULT 0, PRIMARY KEY (medicao_id, item_id)
);
CREATE TABLE IF NOT EXISTS obra_arquivos (
  id SERIAL PRIMARY KEY, obra_id INT NOT NULL REFERENCES obras(id) ON DELETE CASCADE, medicao_id INT REFERENCES obra_medicoes(id) ON DELETE SET NULL,
  tipo TEXT NOT NULL DEFAULT 'outro', titulo TEXT NOT NULL DEFAULT '', url TEXT NOT NULL, criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS obra_declaracoes (
  id SERIAL PRIMARY KEY, data_ref DATE NOT NULL, declarante TEXT NOT NULL, cargo TEXT NOT NULL DEFAULT '', texto TEXT NOT NULL,
  url_assinada TEXT NOT NULL DEFAULT '', criado_por TEXT NOT NULL DEFAULT '', criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
