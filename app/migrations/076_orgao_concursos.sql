-- 09/12/2026: concursos públicos e processos seletivos (PNTP 6.6 e 6.7), cadastro do órgão e importação do site antigo
CREATE TABLE IF NOT EXISTS concursos (
  id serial PRIMARY KEY,
  tipo text NOT NULL DEFAULT 'concurso',
  numero int,
  ano int NOT NULL,
  titulo text NOT NULL,
  descricao text NOT NULL DEFAULT '',
  cargos text NOT NULL DEFAULT '',
  banca text NOT NULL DEFAULT '',
  situacao text NOT NULL DEFAULT 'Em andamento',
  publicado_em date,
  inscricoes_inicio timestamp,
  inscricoes_fim timestamp,
  realizacao timestamp,
  publicado boolean NOT NULL DEFAULT TRUE,
  origem_chave text UNIQUE,
  origem_url text NOT NULL DEFAULT '',
  criado_por text NOT NULL DEFAULT '',
  criado_em timestamptz NOT NULL DEFAULT now(),
  alterado_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS concurso_atos (
  id serial PRIMARY KEY,
  concurso_id int NOT NULL REFERENCES concursos(id) ON DELETE CASCADE,
  tipo text NOT NULL DEFAULT 'Outro',
  titulo text NOT NULL,
  data timestamp,
  texto text NOT NULL DEFAULT '',
  url text NOT NULL DEFAULT '',
  tamanho bigint,
  origem_url text UNIQUE,
  baixar boolean NOT NULL DEFAULT FALSE,
  baixar_tentativas int NOT NULL DEFAULT 0,
  baixar_erro text NOT NULL DEFAULT '',
  criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS concurso_atos_concurso ON concurso_atos (concurso_id);
CREATE INDEX IF NOT EXISTS concurso_atos_fila ON concurso_atos (id) WHERE baixar;
