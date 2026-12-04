"""Licitações (04/12/2026): quais fontes o portal publica (cadastro no painel, PNCP, sistema de compras), o que conta
como "em aberto" e o ano do processo.

Pedido do órgão: o total de R$ 140 mi da página não condizia com a realidade. Causas: o sistema de compras (Fiorilli)
traz todos os processos (inclusive um registro de preços de R$ 100 mi) e o PNCP repete boa parte deles com outro
número, então a soma das duas fontes conta o mesmo processo duas vezes. Agora o órgão escolhe no painel o que publica
(só o cadastro manual, só o PNCP, os dois, e se quiser o sistema de compras) e a página abre nas licitações em aberto;
as demais aparecem pelo filtro de situação."""
from . import db

FONTES = {'manual': 'Cadastro no painel', 'pncp': 'PNCP', 'fiorilli': 'Sistema de compras (Fiorilli)', 'govbr': 'Sistema de compras (GOVBR)'}
SITUACOES = ['Aberta', 'Em andamento', 'Suspensa', 'Homologada', 'Deserta', 'Fracassada', 'Revogada', 'Anulada', 'Encerrada']
ABERTAS = ('Aberta', 'Em andamento')
MODALIDADES = ['Pregão Eletrônico', 'Pregão Presencial', 'Concorrência Eletrônica', 'Concorrência Presencial', 'Concurso', 'Leilão',
               'Diálogo Competitivo', 'Dispensa Eletrônica', 'Dispensa', 'Inexigibilidade', 'Chamamento Público', 'Credenciamento']
CHAVE = 'licitacoes_publicar'
SITUACAO_FILTRO = {'abertas': 'Em aberto', 'encerradas': 'Encerradas e demais', 'todas': 'Todas'}

# Em aberto: cadastro manual pela situação escolhida; PNCP pelo prazo de propostas ainda não vencido (e não cancelada);
# sistema de compras pela situação que ele informa ("Em Andamento").
ABERTA_SQL = ("(CASE WHEN fonte='manual' THEN situacao IN ('Aberta','Em andamento') "
              "WHEN fonte='pncp' THEN situacao !~* 'anulad|revogad|cancelad|suspens' AND encerramento >= (now() AT TIME ZONE 'America/Sao_Paulo') "
              "ELSE situacao ~* 'andamento|abert' END)")
# O sistema de compras grava o ano da coleta em todos os processos: o ano real vem da data ou do número (000407/25).
ANO_SQL = ("(CASE WHEN fonte='fiorilli' THEN coalesce(extract(year from data)::int, 2000 + nullif(substring(numero from '/([0-9]{2})$'), '')::int, ano) "
           "ELSE ano END)")

def publicadas(banco):
    """Fontes que o órgão escolheu publicar; None = ainda não escolheu (publica todas, como antes)."""
    v = db.cfg(banco, CHAVE)
    v = [x for x in v if x in FONTES] if isinstance(v, list) else []
    return v or None

def onde(banco, prefixo=' AND '):
    pub = publicadas(banco)
    return (prefixo + 'fonte = ANY(%s)', [pub]) if pub else ('', [])

def resumo(banco):
    """Por fonte: registros, em aberto e soma dos valores (para a tela do painel)."""
    return db.todos(banco, f"SELECT fonte, count(*) n, count(*) FILTER (WHERE {ABERTA_SQL}) abertas, sum(valor) valor, "
                           f"sum(valor) FILTER (WHERE {ABERTA_SQL}) valor_abertas FROM licitacoes GROUP BY fonte ORDER BY fonte")

def resumo_home(banco):
    w, p = onde(banco)
    n = db.um(banco, f'SELECT count(*) n FROM licitacoes WHERE {ABERTA_SQL}{w}', p)['n']
    mods = [r['m'] for r in db.todos(banco, f"SELECT DISTINCT modalidade m FROM licitacoes WHERE modalidade<>''{w} ORDER BY 1 LIMIT 40", p)]
    return n, mods
