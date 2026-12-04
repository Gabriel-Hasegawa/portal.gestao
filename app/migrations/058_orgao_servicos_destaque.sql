-- 04/12/2026: serviços fixos no quadro "Serviços mais acessados" da página inicial (Portal do Cidadão, Portal do Servidor…),
-- cadastrados em Menus e atalhos → Serviços em destaque; funcionam com ou sem a Carta de Serviços.
CREATE TABLE IF NOT EXISTS servicos_destaque (
  id SERIAL PRIMARY KEY,
  titulo TEXT NOT NULL CHECK (length(titulo) BETWEEN 2 AND 80),
  destino TEXT NOT NULL,
  ordem INT NOT NULL DEFAULT 100,
  ativo BOOLEAN NOT NULL DEFAULT TRUE,
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
