-- 17/12/2026: propostas comerciais com link único e acompanhamento (console da gestão)
CREATE TABLE IF NOT EXISTS propostas (
    id SERIAL PRIMARY KEY,
    codigo TEXT NOT NULL UNIQUE,
    titulo TEXT NOT NULL,
    cliente TEXT NOT NULL,
    cliente_tipo TEXT NOT NULL DEFAULT 'executivo',
    contato_nome TEXT NOT NULL DEFAULT '',
    contato_email TEXT NOT NULL DEFAULT '',
    demo_orgao_id INT REFERENCES orgaos(id) ON DELETE SET NULL,
    itens JSONB NOT NULL DEFAULT '[]',
    texto TEXT NOT NULL DEFAULT '',
    condicoes TEXT NOT NULL DEFAULT '',
    validade DATE,
    avisar_email TEXT NOT NULL DEFAULT '',
    criado_por TEXT NOT NULL DEFAULT '',
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS proposta_eventos (
    id BIGSERIAL PRIMARY KEY,
    proposta_id INT NOT NULL REFERENCES propostas(id) ON DELETE CASCADE,
    quando TIMESTAMPTZ NOT NULL DEFAULT now(),
    tipo TEXT NOT NULL,              -- envio, abertura, lida, pagina, aviso
    visitante TEXT NOT NULL DEFAULT '',
    secao TEXT NOT NULL DEFAULT '',
    caminho TEXT NOT NULL DEFAULT '',
    detalhe TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS proposta_eventos_p ON proposta_eventos (proposta_id, quando);
