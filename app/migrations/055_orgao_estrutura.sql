-- Estrutura organizacional (04/12/2026): portal das Unidades/Secretarias/Departamentos. Banco de cada ÓRGÃO. Idempotente.
-- A tabela "secretarias" (Carta de Serviços, editorias das notícias, Diário) passa a ser a ÚNICA lista de unidades
-- administrativas do órgão, agora em árvore (pai_id) e com o perfil público completo. Nada do que existia muda de sentido:
-- responsavel_id continua sendo o USUÁRIO que autoriza as fichas da Carta; o dirigente público fica em unidade_dirigentes.
-- PNTP 2026: 2.1 (estrutura e norma), 2.2 (competências), 2.3 (responsáveis), 2.4 (endereço, telefone, e-mail),
-- 2.5 (horário), 2.7 (perguntas frequentes) e 2.8 (redes sociais).

ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS slug TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS tipo TEXT NOT NULL DEFAULT 'secretaria';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS pai_id INT REFERENCES secretarias(id) ON DELETE SET NULL;
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS ordem INT NOT NULL DEFAULT 100;
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS publicada BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS exemplo BOOLEAN NOT NULL DEFAULT FALSE;
-- competências/atribuições (PNTP 2.2) e história, em HTML limpo (editor) + texto puro (busca e reserva sem JS)
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS competencias TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS competencias_html TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS historia TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS historia_html TEXT NOT NULL DEFAULT '';
-- norma que cria a unidade ou define as competências (lei, lei complementar, decreto, resolução)
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS norma TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS norma_url TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS legislacao_id INT REFERENCES legislacao(id) ON DELETE SET NULL;
-- contatos institucionais (PNTP 2.4) e atendimento (PNTP 2.5)
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS endereco TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS cep TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS telefone TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS whatsapp TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS site TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS lat DOUBLE PRECISION;
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS lon DOUBLE PRECISION;
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS horarios JSONB NOT NULL DEFAULT '[]';   -- [{"dias": "...", "inicio": "08:00", "fim": "17:00"}]
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS horario_obs TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS redes JSONB NOT NULL DEFAULT '[]';      -- mesmo formato das redes do órgão (tipo, nome, url, ordem)
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS foto TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS foto_alt TEXT NOT NULL DEFAULT '';
ALTER TABLE secretarias ADD COLUMN IF NOT EXISTS atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now();

DO $$ BEGIN
  ALTER TABLE secretarias ADD CONSTRAINT secretarias_tipo_check CHECK (tipo IN ('gabinete','secretaria','autarquia','fundacao','fundo','procuradoria','controladoria',
    'assessoria','coordenadoria','diretoria','departamento','divisao','setor','unidade','conselho','comissao','escola','saude','outro'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
  ALTER TABLE secretarias ADD CONSTRAINT secretarias_pai_check CHECK (pai_id IS NULL OR pai_id <> id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
-- o mesmo nome pode existir em ramos diferentes (ex.: "Departamento Administrativo" em duas secretarias)
ALTER TABLE secretarias DROP CONSTRAINT IF EXISTS secretarias_nome_key;
CREATE UNIQUE INDEX IF NOT EXISTS secretarias_nome_ramo_idx ON secretarias (coalesce(pai_id, 0), lower(nome));
CREATE UNIQUE INDEX IF NOT EXISTS secretarias_slug_idx ON secretarias (slug) WHERE slug <> '';
CREATE INDEX IF NOT EXISTS secretarias_pai_idx ON secretarias (pai_id);

-- Dirigentes: o responsável ATUAL (fim vazio) e a galeria dos anteriores. Contatos só institucionais.
CREATE TABLE IF NOT EXISTS unidade_dirigentes (
  id SERIAL PRIMARY KEY,
  secretaria_id INT NOT NULL REFERENCES secretarias(id) ON DELETE CASCADE,
  nome TEXT NOT NULL CHECK (length(nome) BETWEEN 3 AND 120),
  cargo TEXT NOT NULL CHECK (length(cargo) BETWEEN 2 AND 120),
  foto TEXT NOT NULL DEFAULT '',
  foto_alt TEXT NOT NULL DEFAULT '',
  bio TEXT NOT NULL DEFAULT '',
  bio_html TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  telefone TEXT NOT NULL DEFAULT '',
  ato TEXT NOT NULL DEFAULT '' CHECK (length(ato) <= 200),          -- ato de nomeação (ex.: Portaria nº 12/2025)
  ato_url TEXT NOT NULL DEFAULT '',
  inicio DATE,
  fim DATE,
  ordem INT NOT NULL DEFAULT 100,
  exemplo BOOLEAN NOT NULL DEFAULT FALSE,
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (fim IS NULL OR inicio IS NULL OR fim >= inicio)
);
CREATE INDEX IF NOT EXISTS unidade_dirigentes_sec_idx ON unidade_dirigentes (secretaria_id, fim);

-- Galeria da unidade: fotos (arquivo no próprio portal) e vídeos do YouTube (só o ID). Foto com pessoas exige autorização de imagem.
CREATE TABLE IF NOT EXISTS unidade_midias (
  id SERIAL PRIMARY KEY,
  secretaria_id INT NOT NULL REFERENCES secretarias(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL CHECK (tipo IN ('foto','video')),
  url TEXT NOT NULL DEFAULT '',
  youtube_id TEXT NOT NULL DEFAULT '' CHECK (youtube_id = '' OR youtube_id ~ '^[A-Za-z0-9_-]{11}$'),
  titulo TEXT NOT NULL DEFAULT '' CHECK (length(titulo) <= 160),
  alt TEXT NOT NULL DEFAULT '' CHECK (length(alt) <= 300),
  credito TEXT NOT NULL DEFAULT '' CHECK (length(credito) <= 120),
  tem_pessoas BOOLEAN NOT NULL DEFAULT FALSE,
  autorizacao_imagem BOOLEAN NOT NULL DEFAULT FALSE,
  ordem INT NOT NULL DEFAULT 100,
  criado_por TEXT NOT NULL DEFAULT '',
  criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((tipo = 'foto' AND url <> '') OR (tipo = 'video' AND youtube_id <> '')),
  CHECK (NOT tem_pessoas OR autorizacao_imagem)
);
CREATE INDEX IF NOT EXISTS unidade_midias_sec_idx ON unidade_midias (secretaria_id, tipo, ordem);

-- Álbuns de fotos ligados a uma unidade (aparecem no perfil dela)
ALTER TABLE albuns ADD COLUMN IF NOT EXISTS secretaria_id INT REFERENCES secretarias(id) ON DELETE SET NULL;

-- Perguntas frequentes (PNTP 2.7): do órgão (secretaria_id vazio) ou de uma unidade
CREATE TABLE IF NOT EXISTS perguntas_frequentes (
  id SERIAL PRIMARY KEY,
  secretaria_id INT REFERENCES secretarias(id) ON DELETE CASCADE,
  pergunta TEXT NOT NULL CHECK (length(pergunta) BETWEEN 5 AND 300),
  resposta TEXT NOT NULL DEFAULT '',
  resposta_html TEXT NOT NULL DEFAULT '',
  ordem INT NOT NULL DEFAULT 100,
  publicada BOOLEAN NOT NULL DEFAULT TRUE,
  criado_por TEXT NOT NULL DEFAULT '',
  atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS perguntas_frequentes_sec_idx ON perguntas_frequentes (secretaria_id, ordem);
