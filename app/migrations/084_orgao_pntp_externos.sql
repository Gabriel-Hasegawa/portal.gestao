-- Autoavaliação PNTP (11/12/2026): serviços externos que também atendem um critério (ex.: portal da transparência do sistema
-- contábil). Cada um com o link e os itens de verificação que ele cumpre; somam-se ao que o portal mede ou ao que foi marcado.
CREATE TABLE IF NOT EXISTS pntp_externos (
  id SERIAL PRIMARY KEY,
  ciclo INT NOT NULL,
  criterio TEXT NOT NULL,
  nome TEXT NOT NULL DEFAULT '',
  link TEXT NOT NULL,
  itens JSONB NOT NULL DEFAULT '{}',
  por TEXT NOT NULL DEFAULT '',
  em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS pntp_externos_crit ON pntp_externos (ciclo, criterio);
