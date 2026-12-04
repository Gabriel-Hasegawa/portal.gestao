-- 04/12/2026: perfis do quadro "Serviços mais acessados" (para quem é o serviço: cidadão, servidor, empresa…), cada um
-- com a cor que pinta o botão de filtro, o ícone e a barra de fundo dos seus serviços.
CREATE TABLE IF NOT EXISTS servicos_perfis (
  id SERIAL PRIMARY KEY,
  nome TEXT NOT NULL CHECK (length(nome) BETWEEN 2 AND 40),
  cor TEXT NOT NULL DEFAULT '#1D5FA8' CHECK (cor ~ '^#[0-9A-Fa-f]{6}$'),
  ordem INT NOT NULL DEFAULT 100
);
INSERT INTO servicos_perfis (nome, cor, ordem)
  SELECT * FROM (VALUES ('Cidadão', '#1D5FA8', 10), ('Servidor', '#6B3FA0', 20), ('Empresa', '#A3530B', 30)) v
  WHERE NOT EXISTS (SELECT 1 FROM servicos_perfis);
ALTER TABLE servicos_destaque ADD COLUMN IF NOT EXISTS perfil_id INT REFERENCES servicos_perfis(id) ON DELETE SET NULL;
