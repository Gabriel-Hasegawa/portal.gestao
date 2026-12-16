-- 16/12/2026: ato da Legislação exibido no perfil de departamentos (ex.: decretos de TI no perfil do DTIC)
CREATE TABLE IF NOT EXISTS legislacao_unidades (
  legislacao_id INT NOT NULL REFERENCES legislacao(id) ON DELETE CASCADE,
  secretaria_id INT NOT NULL REFERENCES secretarias(id) ON DELETE CASCADE,
  PRIMARY KEY (legislacao_id, secretaria_id)
);
CREATE INDEX IF NOT EXISTS legislacao_unidades_sec ON legislacao_unidades (secretaria_id);
