-- Política de backup (08/12/2026): um completo a cada N dias, incremental diário, guarda M completos. Configurada no console
-- (Backup) e entregue aos nós junto com as licenças; o deploy/backup.sh lê daqui.
CREATE TABLE IF NOT EXISTS backup_politica (
  id INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  dias_completo INT NOT NULL DEFAULT 30 CHECK (dias_completo BETWEEN 1 AND 365),
  completos INT NOT NULL DEFAULT 3 CHECK (completos BETWEEN 1 AND 12),
  atualizado_em TIMESTAMPTZ, atualizado_por TEXT NOT NULL DEFAULT ''
);
INSERT INTO backup_politica (id) VALUES (1) ON CONFLICT (id) DO NOTHING;
