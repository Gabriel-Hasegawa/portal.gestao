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
# 10/12/2026: separados também pela forma (eletrônico ou presencial), para o órgão poder buscar, por exemplo, o pregão
# eletrônico no cadastro do painel e o pregão presencial no PNCP. Modalidade sem a forma informada fica na presencial.
GRUPOS = {'pregao_eletronico': 'Pregão eletrônico', 'pregao_presencial': 'Pregão presencial (ou sem forma informada)',
          'concorrencia_eletronica': 'Concorrência eletrônica', 'concorrencia_presencial': 'Concorrência presencial (ou sem forma informada)',
          'dispensa_eletronica': 'Dispensa eletrônica', 'dispensa': 'Dispensa', 'inexigibilidade': 'Inexigibilidade',
          'convite': 'Convite e tomada de preços (lei antiga)', 'leilao': 'Leilão, concurso e diálogo competitivo',
          'chamamento': 'Chamamento público', 'credenciamento': 'Credenciamento', 'outras': 'Outras ou não informada'}
_REGRAS = (('pregao_eletronico', r'preg.*eletr'), ('pregao_presencial', 'preg'), ('concorrencia_eletronica', r'concorr.*eletr'),
           ('concorrencia_presencial', 'concorr'), ('dispensa_eletronica', r'dispensa.*eletr'), ('dispensa', 'dispensa'),
           ('inexigibilidade', 'inexig'), ('convite', 'convite|tomada'), ('leilao', 'leil|concurso|di.logo'), ('chamamento', 'chamamento'),
           ('credenciamento', 'credenc'))
GRUPO_SQL = '(CASE ' + ' '.join(f"WHEN modalidade ~* '{rx}' THEN '{g}'" for g, rx in _REGRAS) + " ELSE 'outras' END)"
# Padrão (10/12/2026): dispensas (inclusive a eletrônica) vêm do PNCP; as demais modalidades, do cadastro no painel.
PADRAO = {g: (['pncp'] if g in ('dispensa', 'dispensa_eletronica') else ['manual']) for g in GRUPOS}
# Escolha salva antes da separação por forma: o grupo antigo vale para os novos que saíram dele.
_ANTIGOS = {'pregao': ('pregao_eletronico', 'pregao_presencial'), 'concorrencia': ('concorrencia_eletronica', 'concorrencia_presencial'),
            'dispensa': ('dispensa', 'dispensa_eletronica'), 'chamamento': ('chamamento', 'credenciamento')}

# Em aberto: cadastro manual pela situação escolhida; PNCP pelo prazo de propostas ainda não vencido (e não cancelada);
# sistema de compras pela situação que ele informa ("Em Andamento").
# 10/12/2026: no cadastro vale também a grafia do site antigo ("Aberto"); quem veio por planilha só conta enquanto a data
# de realização (ou o fim das propostas) não passou — no site antigo a situação ficava "Aberto" depois da sessão.
ABERTA_SQL = ("(CASE WHEN fonte='manual' THEN situacao ~* '^(abert|em andamento)' AND (coalesce(encerramento, data::timestamp) >= (now() AT TIME ZONE 'America/Sao_Paulo')::date "
              "OR (coalesce(criado_por, '') <> 'planilha' AND encerramento IS NULL)) "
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
    return next((g for g, rx in _REGRAS if re.search(rx, m, re.I)), 'outras')

def publicadas(banco, chave=CHAVE):
    """Fontes por grupo de modalidade ({grupo: [fontes]}). Sem escolha salva: o PADRAO (dispensas do PNCP, demais do cadastro).
    Aceita a escolha antiga (lista única de fontes, que vale para todas as modalidades, ou os grupos antes da separação por forma)."""
    v = db.cfg(banco, chave)
    if isinstance(v, list):
        v = {g: v for g in GRUPOS}
    if not isinstance(v, dict):
        return dict(PADRAO)
    for velho, novos in _ANTIGOS.items():
        if velho in v and not any(n in v for n in novos if n != velho):
            for n in novos:
                v[n] = v[velho]
    out = {g: [f for f in (v.get(g) or []) if f in FONTES] for g in GRUPOS}
    return out if any(out.values()) else dict(PADRAO)

def escolhida(banco, chave=CHAVE):
    return db.cfg(banco, chave) is not None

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



# ---- 09/12/2026: PNTP 8.2 a 8.5 pelos documentos anexados (cadastro do painel e planilha), não só pelos links do PNCP ----
FASES = {'Retificação / errata', 'Esclarecimento / impugnação', 'Ata da sessão', 'Adjudicação', 'Homologação', 'Ratificação',
         'Ata de registro de preços', 'Contrato', 'Extrato do contrato', 'Aditivo', 'Revogação / anulação'}
DIRETA_SQL = "(modalidade ~* 'dispensa|inexig')"


def publicar_manual(b):
    """Planilha gravada: se o órgão já escolheu as fontes por modalidade, inclui o cadastro do painel em todas (senão o importado não aparece)."""
    pub = publicadas(b)
    if pub and not all('manual' in v for v in pub.values()):
        db.set_cfg(b, CHAVE, {g: (v if 'manual' in v else v + ['manual']) for g, v in pub.items()})
        return True
    return False


def pntp(b, h):
    """{'8.2'..'8.5': resultado} medido nas licitações publicadas e nos documentos de cada uma; {} sem nenhum documento anexado."""
    w, p = onde(b)
    xs = db.todos(b, f"""SELECT l.id, l.fonte, l.link, l.ano, l.direta,
                         coalesce((SELECT array_agg(a.tipo) FROM licitacao_anexos a WHERE a.licitacao_id=l.id), '{{}}') tipos
                         FROM (SELECT id, fonte, link, {ANO_SQL} ano, {DIRETA_SQL} direta FROM licitacoes {('WHERE ' + w) if w else ''}) l""", p)
    fora = 0
    if w:
        fora = db.um(b, f"SELECT count(*) n FROM licitacoes l WHERE NOT {w} AND EXISTS (SELECT 1 FROM licitacao_anexos a WHERE a.licitacao_id=l.id)", p)['n']
    if not any(x['tipos'] for x in xs) and not fora:
        return {}
    aviso = (f' {fora} licitação(ões) com documentos não aparecem no portal porque a fonte "Cadastro no painel" não está marcada '
             'em Painel → Licitações → Fontes por modalidade.') if fora else ''
    pncp = lambda x: x['fonte'] == 'pncp' and bool(x['link'])
    def item(sel, tem, nome, falta):
        com = [x for x in sel if tem(x)]
        rec = [x for x in com if x['ano'] and x['ano'] >= h.year - 1]
        ant = [x for x in com if x['ano'] and x['ano'] < h.year - 1]
        if not com:
            m = falta + aviso
        else:
            m = f'{len(com)} de {len(sel)} licitações publicadas com {nome}' + (f' ({sum(1 for x in com if pncp(x))} pelo link do PNCP)' if any(pncp(x) for x in com) else '') + '.' + aviso
        return dict(itens=dict(disponibilidade=bool(com), atualidade=bool(rec), serie=bool(ant), gravacao=True, filtro=True),
                    det=m, link='/licitacoes', em_dia=bool(rec),
                    motivos={'disponibilidade': m,
                             'atualidade': f'{len(rec)} de {h.year - 1} ou {h.year}' if rec else f'nenhuma de {h.year - 1} ou {h.year} com {nome}',
                             'serie': f'desde {min(x["ano"] for x in ant)}' if ant else 'nenhuma de anos anteriores',
                             'gravacao': 'documentos para baixar na página de cada licitação', 'filtro': 'filtros de ano, modalidade e situação'})
    lic = [x for x in xs if not x['direta']]
    dire = [x for x in xs if x['direta']]
    return {
        '8.2': item(lic, lambda x: 'Edital' in x['tipos'] or 'Aviso de licitação' in x['tipos'] or pncp(x), 'o edital',
                    'nenhuma licitação publicada com o edital anexado.'),
        '8.3': item(lic, lambda x: bool(FASES & set(x['tipos'])), 'documentos das fases (atas, homologação, contrato etc.)',
                    'nenhuma licitação publicada com documentos das fases (ata, homologação, contrato...).'),
        '8.4': item(dire, lambda x: bool(x['tipos']) or pncp(x), 'documentos do processo de dispensa ou inexigibilidade',
                    'nenhuma dispensa ou inexigibilidade publicada com documentos.'),
        '8.5': item(xs, lambda x: 'Ata de registro de preços' in x['tipos'], 'a ata de registro de preços',
                    'nenhuma licitação publicada com a ata de registro de preços anexada.'),
    }
