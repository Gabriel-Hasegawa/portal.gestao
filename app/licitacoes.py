"""Licitações (04/12/2026): de onde vêm as licitações que o portal publica, por modalidade (cadastro no painel, PNCP ou
sistema terceiro de compras), o que conta como "em aberto", o ano do processo e os documentos de cada fase.

Pedido do órgão: o total de R$ 140 mi da página não condizia com a realidade. Causas: o sistema de compras (Fiorilli)
traz todos os processos (inclusive um registro de preços de R$ 100 mi) e o PNCP repete boa parte deles com outro
número, então a soma das duas fontes conta o mesmo processo duas vezes. Agora o órgão escolhe no painel, modalidade
por modalidade, de onde a página busca os registros, e a página abre nas licitações em aberto (demais pelo filtro).
Os documentos do sistema Fiorilli não saem pela API pública (ficam numa tela interna); por isso cada processo do
sistema leva o link para a consulta de licitações dele."""
from . import db

FONTES = {'manual': 'Cadastro no painel', 'pncp': 'PNCP', 'fiorilli': 'Sistema terceiro (Fiorilli)', 'govbr': 'Sistema terceiro (GOVBR)'}
SITUACOES = ['Aberta', 'Em andamento', 'Suspensa', 'Homologada', 'Deserta', 'Fracassada', 'Revogada', 'Anulada', 'Encerrada']
ABERTAS = ('Aberta', 'Em andamento')
MODALIDADES = ['Pregão Eletrônico', 'Pregão Presencial', 'Concorrência Eletrônica', 'Concorrência Presencial', 'Concurso', 'Leilão',
               'Diálogo Competitivo', 'Dispensa Eletrônica', 'Dispensa', 'Inexigibilidade', 'Chamamento Público', 'Credenciamento']
# Documentos de cada fase do processo, na ordem em que costumam sair.
TIPOS_ANEXO = ['Aviso de licitação', 'Edital', 'Anexo do edital', 'Retificação / errata', 'Esclarecimento / impugnação', 'Ata da sessão',
               'Adjudicação', 'Homologação', 'Ratificação', 'Ata de registro de preços', 'Contrato', 'Extrato do contrato', 'Aditivo',
               'Revogação / anulação', 'Outros']
CHAVE = 'licitacoes_publicar'
SITUACAO_FILTRO = {'abertas': 'Em aberto', 'encerradas': 'Encerradas e demais', 'todas': 'Todas'}

# Grupos de modalidade: as fontes escrevem o nome de jeitos diferentes ("Pregão - Eletrônico", "PREGÃO ELETRÔNICO").
GRUPOS = {'pregao': 'Pregão', 'concorrencia': 'Concorrência', 'dispensa': 'Dispensa', 'inexigibilidade': 'Inexigibilidade',
          'convite': 'Convite e tomada de preços (lei antiga)', 'leilao': 'Leilão, concurso e diálogo competitivo',
          'chamamento': 'Chamamento público e credenciamento', 'outras': 'Outras ou não informada'}
GRUPO_SQL = ("(CASE WHEN modalidade ~* 'preg' THEN 'pregao' WHEN modalidade ~* 'concorr' THEN 'concorrencia' "
             "WHEN modalidade ~* 'dispensa' THEN 'dispensa' WHEN modalidade ~* 'inexig' THEN 'inexigibilidade' "
             "WHEN modalidade ~* 'convite|tomada' THEN 'convite' WHEN modalidade ~* 'leil|concurso|di.logo' THEN 'leilao' "
             "WHEN modalidade ~* 'chamamento|credenc' THEN 'chamamento' ELSE 'outras' END)")

# Em aberto: cadastro manual pela situação escolhida; PNCP pelo prazo de propostas ainda não vencido (e não cancelada);
# sistema de compras pela situação que ele informa ("Em Andamento").
ABERTA_SQL = ("(CASE WHEN fonte='manual' THEN situacao IN ('Aberta','Em andamento') "
              "WHEN fonte='pncp' THEN situacao !~* 'anulad|revogad|cancelad|suspens' AND encerramento >= (now() AT TIME ZONE 'America/Sao_Paulo') "
              "ELSE situacao ~* 'andamento|abert' END)")
# O sistema de compras grava o ano da coleta em todos os processos: o ano real vem do número (000407/25) ou da data.
ANO_SQL = ("(CASE WHEN fonte='fiorilli' THEN coalesce(2000 + nullif(substring(numero from '/([0-9]{2})$'), '')::int, extract(year from data)::int, ano) "
           "ELSE ano END)")

# ---- Contratos (04/12/2026): mesma política das licitações — o órgão escolhe, por modalidade, de onde a página busca os
# contratos (cadastro no painel, PNCP ou sistema terceiro); a página abre nos vigentes e os demais saem pelo filtro.
CHAVE_CONTRATOS = 'contratos_publicar'
SITUACOES_CONTRATO = ['Vigente', 'Suspenso', 'Encerrado', 'Rescindido', 'Anulado']
TIPOS_ANEXO_CONTRATO = ['Contrato', 'Extrato do contrato', 'Ata de registro de preços', 'Ordem de serviço / fornecimento', 'Garantia contratual',
                        'Termo aditivo', 'Apostilamento', 'Termo de recebimento', 'Rescisão', 'Outros']
CONTRATO_FILTRO = {'vigentes': 'Vigentes', 'encerrados': 'Encerrados e demais', 'todas': 'Todos'}
# Vigente: situação não encerrada (cadastro: Vigente ou Suspenso) e fim da vigência ainda não passado (sem fim: vigente).
VIGENTE_SQL = ("(coalesce(situacao, '') !~* 'encerr|rescind|anulad|cancelad|extint|revogad' "
               "AND (fim IS NULL OR fim >= (now() AT TIME ZONE 'America/Sao_Paulo')::date))")
ANO_CONTRATO_SQL = "coalesce(extract(year from assinatura)::int, ano)"

def grupo(modalidade):
    import re
    m = modalidade or ''
    for g, rx in (('pregao', 'preg'), ('concorrencia', 'concorr'), ('dispensa', 'dispensa'), ('inexigibilidade', 'inexig'), ('convite', 'convite|tomada'),
                  ('leilao', 'leil|concurso|di.logo'), ('chamamento', 'chamamento|credenc')):
        if re.search(rx, m, re.I):
            return g
    return 'outras'

def publicadas(banco, chave=CHAVE):
    """Fontes por grupo de modalidade ({grupo: [fontes]}); None = ainda não escolheu (publica todas, como antes).
    Aceita a escolha antiga (lista única de fontes), que vale para todas as modalidades."""
    v = db.cfg(banco, chave)
    if isinstance(v, list):
        v = {g: v for g in GRUPOS}
    if not isinstance(v, dict):
        return None
    out = {g: [f for f in (v.get(g) or []) if f in FONTES] for g in GRUPOS}
    return out if any(out.values()) else None

def fontes_usadas(pub):
    return [f for f in FONTES if any(f in v for v in pub.values())] if pub else None

def onde(banco, pub='?', chave=CHAVE):
    """(sql, params) que restringe às fontes publicadas de cada modalidade; ('', []) sem escolha."""
    pub = publicadas(banco, chave) if pub == '?' else pub
    if not pub:
        return '', []
    partes, p = [], []
    for g, fs in pub.items():
        if fs:
            partes.append(f'({GRUPO_SQL}=%s AND fonte = ANY(%s))'); p += [g, fs]
    return ('(' + ' OR '.join(partes) + ')' if partes else 'FALSE'), p

def resumo(banco, tabela='licitacoes'):
    """Por modalidade e fonte: registros, em aberto (contratos: vigentes) e valores (para a tela do painel)."""
    aberta = VIGENTE_SQL if tabela == 'contratos' else ABERTA_SQL
    return db.todos(banco, f"SELECT {GRUPO_SQL} grupo, fonte, count(*) n, count(*) FILTER (WHERE {aberta}) abertas, sum(valor) valor "
                           f"FROM {tabela} GROUP BY 1, 2")

def resumo_home(banco):
    w, p = onde(banco)
    w = f' AND {w}' if w else ''
    n = db.um(banco, f'SELECT count(*) n FROM licitacoes WHERE {ABERTA_SQL}{w}', p)['n']
    mods = [r['m'] for r in db.todos(banco, f"SELECT DISTINCT modalidade m FROM licitacoes WHERE modalidade<>''{w} ORDER BY 1 LIMIT 40", p)]
    return n, mods

def anexos(banco, lid, tipo='licitacao'):
    """Documentos do processo (ou do contrato) na ordem das fases (edital antes da homologação...), e por data dentro da mesma fase."""
    from datetime import date
    ordem = {t: i for i, t in enumerate(TIPOS_ANEXO_CONTRATO if tipo == 'contrato' else TIPOS_ANEXO)}
    t = 'contrato' if tipo == 'contrato' else 'licitacao'
    xs = db.todos(banco, f'SELECT * FROM {t}_anexos WHERE {t}_id=%s', (lid,))
    return sorted(xs, key=lambda x: (ordem.get(x['tipo'], 99), x['data'] or date.min, x['id']))



# ---- 09/12/2026: licitações por planilha (Dados antigos → Planilha, modelo licitacoes) ----
CHAVE_ANOS_PLANILHA = 'licitacoes_anos_planilha'
TENTATIVAS = 3


def anos_planilha(b):
    """Anos substituídos pela planilha: as coletas automáticas (sistema de compras e PNCP) não gravam mais nesses anos."""
    try:
        return {int(a) for a in (db.cfg(b, CHAVE_ANOS_PLANILHA, []) or [])}
    except Exception:
        return set()


def marcar_anos_planilha(b, anos):
    db.set_cfg(b, CHAVE_ANOS_PLANILHA, sorted(anos_planilha(b) | {int(a) for a in anos}))


def pendentes(b):
    return db.um(b, 'SELECT count(*) n FROM licitacao_anexos WHERE baixar')['n']


def processar(o, segundos=30):
    """Copia para o repositório do portal os documentos das licitações importadas que ainda são link externo."""
    import time
    from . import legis_arquivos as LA, concursos as CC
    b = o['banco']; fim = time.monotonic() + segundos; ok = falhas = 0
    while time.monotonic() < fim:
        x = db.um(b, 'SELECT id, url, baixar_tentativas FROM licitacao_anexos WHERE baixar ORDER BY baixar_tentativas, id LIMIT 1')
        if not x:
            break
        if not x['url'].startswith('https://'):
            db.exe(b, 'UPDATE licitacao_anexos SET baixar=FALSE WHERE id=%s', (x['id'],)); continue
        time.sleep(CC.PAUSA)
        try:
            url, tam = LA.guardar(o, CC.baixar(x['url']))
            db.exe(b, "UPDATE licitacao_anexos SET url=%s, tamanho=%s, baixar=FALSE, baixar_erro='' WHERE id=%s", (url, tam, x['id']))
            ok += 1
        except Exception as e:
            t = x['baixar_tentativas'] + 1
            msg = str(e) if isinstance(e, ValueError) else f'falha de conexão ({type(e).__name__})'
            db.exe(b, 'UPDATE licitacao_anexos SET baixar_tentativas=%s, baixar=%s, baixar_erro=%s WHERE id=%s', (t, t < TENTATIVAS, msg[:200], x['id']))
            falhas += 1
    return ok, falhas


def tick(segundos=30):
    from . import orgaos
    for o in orgaos.todos():
        try:
            if pendentes(o['banco']):
                processar(o, segundos)
        except Exception:
            pass
