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
    # 11/12/2026: licitações — o edital agendado só aparece na hora, e a contratação do PNCP vinculada a um cadastro não aparece em dobro
    extra = f' AND {VISIVEL_SQL} AND {SEM_DUPLICADA_SQL}' if chave == CHAVE else ''
    if not pub:
        return (f'(TRUE{extra})', []) if extra else ('', [])
    partes, p = [], []
    for g, fs in pub.items():
        if fs:
            partes.append(f'({GRUPO_SQL}=%s AND fonte = ANY(%s))'); p += [g, fs]
    return ('((' + ' OR '.join(partes) + ')' + extra + ')' if partes else 'FALSE'), p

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


def fora_da_planilha(b, linhas):
    """16/12/2026: nos anos substituídos pela planilha, a coleta do PNCP continua gravando as modalidades que a página
    busca do PNCP (por padrão as dispensas): a planilha só substitui o que vem do cadastro."""
    sub = anos_planilha(b)
    if not sub:
        return linhas
    pub = publicadas(b)
    return [x for x in linhas if x['ano'] not in sub or 'pncp' in (pub.get(grupo(x.get('modalidade'))) or [])]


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
            url, tam = LA.guardar(o, CC.baixar(x['url']), LA.EXTRAS_LICITACAO)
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
    try:  # 11/12/2026: licitações vinculadas ao PNCP (cada uma a cada 6 horas)
        pncp_tick()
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



# ---- 11/12/2026: agendamento, linha do tempo das movimentações e vínculo com a contratação no PNCP ----
# Edital agendado: fora do portal (lista, página, contagens) até a data e hora escolhidas.
AGORA_SQL = "(now() AT TIME ZONE 'America/Sao_Paulo')"
VISIVEL_SQL = f"(publicar_em IS NULL OR publicar_em <= {AGORA_SQL})"
# Contratação do PNCP já vinculada a uma licitação do cadastro: aparece só uma vez (a do cadastro, com tudo junto).
SEM_DUPLICADA_SQL = "NOT (fonte = 'pncp' AND numero IN (SELECT pncp_id FROM licitacoes WHERE fonte = 'manual' AND pncp_id <> ''))"

# Fase do documento pelo nome do arquivo (quem arrasta vários de uma vez só confere).
_PALPITES = (('Ata de registro de preços', r'ata.{0,6}registro|\barp\b'), ('Homologação', r'homolog'), ('Adjudicação', r'adjudic'),
             ('Ratificação', r'ratific'), ('Extrato do contrato', r'extrato'), ('Aditivo', r'aditiv|aditamento'),
             ('Contrato', r'contrato'), ('Retificação / errata', r'retific|errata'), ('Esclarecimento / impugnação', r'esclarec|impugna|recurso'),
             ('Ata da sessão', r'\bata\b|sess[aã]o|julgamento|habilita'), ('Revogação / anulação', r'revoga|anula|cancelamento|deserta|fracassad'),
             ('Aviso de licitação', r'aviso|extrato.{0,4}edital'), ('Anexo do edital', r'anexo|termo.{0,4}refer|memorial|planilha|projeto|minuta|\btr\b|\betp\b|estudo'),
             ('Edital', r'edital'))
# Tipos de documento do PNCP → fase do nosso cadastro.
_PNCP_TIPOS = {'Aviso de Contratação Direta': 'Aviso de licitação', 'Edital': 'Edital', 'Minuta do Contrato': 'Anexo do edital',
               'Termo de Referência': 'Anexo do edital', 'Anteprojeto': 'Anexo do edital', 'Projeto Básico': 'Anexo do edital',
               'Estudo Técnico Preliminar': 'Anexo do edital', 'Projeto Executivo': 'Anexo do edital', 'Mapa de Riscos': 'Anexo do edital',
               'DFD': 'Anexo do edital', 'Ata de Registro de Preço': 'Ata de registro de preços', 'Contrato': 'Contrato',
               'Termo de Rescisão': 'Revogação / anulação', 'Termo Aditivo': 'Aditivo', 'Termo de Apostilamento': 'Aditivo'}


def palpite_tipo(nome):
    import re, unicodedata
    t = unicodedata.normalize('NFKD', str(nome or '').lower()).encode('ascii', 'ignore').decode()
    t = re.sub(r'[_\-.]+', ' ', t)
    return next((tipo for tipo, rx in _PALPITES if re.search(rx, t)), '')


def evento(b, lid, texto, quando=None, anexo_id=None, url='', origem='portal', chave='', criado_por=''):
    """Grava uma movimentação na linha do tempo (com chave: uma vez só; a mesma chave atualiza texto e data)."""
    cols = 'licitacao_id, texto, anexo_id, url, origem, chave, criado_por' + (', quando' if quando else '')
    vals = [lid, texto[:1000], anexo_id, url, origem, chave, criado_por] + ([quando] if quando else [])
    sql = f"INSERT INTO licitacao_eventos ({cols}) VALUES ({', '.join(['%s'] * len(vals))})"
    if chave:
        sql += (" ON CONFLICT (licitacao_id, chave) WHERE chave <> '' DO UPDATE SET texto = EXCLUDED.texto, anexo_id = EXCLUDED.anexo_id, url = EXCLUDED.url"
                + (', quando = EXCLUDED.quando' if quando else ''))
    db.exe(b, sql, vals)


def eventos(b, lid, publico=True):
    """Linha do tempo, do mais recente para o mais antigo. No portal, só o que já aconteceu (o agendado aparece na hora)."""
    return db.todos(b, f"""SELECT e.*, a.url a_url, a.tamanho a_tam, a.tipo a_tipo FROM licitacao_eventos e
                          LEFT JOIN licitacao_anexos a ON a.id = e.anexo_id
                          WHERE e.licitacao_id = %s{(' AND e.quando <= ' + AGORA_SQL) if publico else ''}
                          ORDER BY e.quando DESC, e.id DESC""", (lid,))


def quando_br(d):
    return d.strftime('%d/%m/%Y às %H:%M') if d else ''


# ---- PNCP ----
PNCP_APP = 'https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}'
PNCP_CONSULTA = 'https://pncp.gov.br/api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}'
PNCP_API = 'https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}'
PNCP_INTERVALO_H = 6


def pncp_partes(s):
    """Identificador da contratação no PNCP → (cnpj, ano, sequencial). Aceita o número de controle
    (44544906000142-1-000544/2025) ou o endereço da página no PNCP (.../editais/44544906000142/2025/544)."""
    import re
    s = str(s or '').strip()
    m = re.search(r'(\d{14})-\d+-0*(\d{1,7})/(\d{4})', s)
    if m:
        return m.group(1), int(m.group(3)), int(m.group(2))
    m = re.search(r'(?:editais|compras)/(\d{14})/(\d{4})/0*(\d{1,7})', s)
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3))
    return None


def pncp_id_de(s):
    p = pncp_partes(s)
    return f'{p[0]}-1-{p[2]:06d}/{p[1]}' if p else ''


def pncp_link(pid):
    p = pncp_partes(pid)
    return PNCP_APP.format(cnpj=p[0], ano=p[1], seq=p[2]) if p else ''


def _pncp_get(url, params=None):
    import httpx
    from .coletores.comum import buscar
    try:
        return buscar('pncp', url, params or {}, tentativas=4, timeout=60)
    except httpx.HTTPStatusError as e:
        if e.response is not None and e.response.status_code == 404:
            return None
        raise
    except ValueError:  # corpo vazio (ex.: contratação sem atas) não é erro
        return []


def _dt(v):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(v)[:19]) if v else None
    except ValueError:
        return None


_SIT_PNCP = {'Revogada': 'Revogada', 'Anulada': 'Anulada', 'Suspensa': 'Suspensa'}


def pncp_sincronizar(b, lid):
    """Lê a contratação vinculada no PNCP e replica no cadastro: dados, documentos (com a fase), histórico e resultados.
    Devolve um resumo; o erro fica em pncp_erro e a próxima tentativa vem no ciclo seguinte."""
    from decimal import Decimal
    x = db.um(b, 'SELECT * FROM licitacoes WHERE id = %s', (lid,))
    p = pncp_partes(x and (x['pncp_id'] or (x['numero'] if x['fonte'] == 'pncp' else '')))  # 16/12/2026: registros vindos do PNCP também
    if not p:
        return 'sem identificador do PNCP'
    cnpj, ano, seq = p
    k = dict(cnpj=cnpj, ano=ano, seq=seq)
    try:
        c = _pncp_get(PNCP_CONSULTA.format(**k))
        if not c:
            raise ValueError('contratação não encontrada no PNCP: confira o identificador')
        arqs = _pncp_get(PNCP_API.format(**k) + '/arquivos') or []
        hist = _pncp_get(PNCP_API.format(**k) + '/historico') or []
        res = {}
    except Exception as e:
        msg = str(e) if isinstance(e, ValueError) else f'PNCP fora do ar ou lento ({type(e).__name__}); nova tentativa em breve'
        db.exe(b, 'UPDATE licitacoes SET pncp_erro = %s, pncp_sync_em = now() WHERE id = %s', (msg[:300], lid))
        return msg
    painel = None
    try:  # 11/12/2026: itens e resultados, atas, contratos e empenhos (para o painel do PNCP na página)
        painel = pncp_painel(b, lid, k, c, pncp_dados(x))
    except Exception:
        painel = None
    for i in (painel or {}).get('itens', []):
        for r in i.get('resultados') or []:
            res[(i['numero'], r.get('seq'))] = dict(nomeRazaoSocialFornecedor=r['fornecedor'], valorTotalHomologado=r['total'])
    novos = 0
    # documentos: entram como documentos do processo, com a fase; o que o PNCP retirou sai daqui também
    ativos = {}
    for a in arqs:
        url = a.get('url') or a.get('uri') or ''
        if not url:
            continue
        if not a.get('statusAtivo', True):
            continue
        ativos[a.get('sequencialDocumento')] = url
        tipo = _PNCP_TIPOS.get(a.get('tipoDocumentoNome') or '') or palpite_tipo(a.get('titulo')) or 'Outros'
        dt = _dt(a.get('dataPublicacaoPncp'))
        tit = ' '.join(str(a.get('titulo') or '').replace('_', ' ').split())[:200]
        ja = db.um(b, "SELECT id FROM licitacao_anexos WHERE licitacao_id = %s AND origem = 'pncp' AND origem_url = %s", (lid, url))
        if ja:
            db.exe(b, 'UPDATE licitacao_anexos SET tipo = %s, titulo = %s WHERE id = %s', (tipo, tit, ja['id']))
        else:
            db.exe(b, "INSERT INTO licitacao_anexos (licitacao_id, tipo, titulo, url, data, criado_por, origem, origem_url) VALUES (%s,%s,%s,%s,%s,'PNCP','pncp',%s)",
                   (lid, tipo, tit, url, dt.date() if dt else None, url))
            novos += 1
    for a in db.todos(b, "SELECT id, origem_url FROM licitacao_anexos WHERE licitacao_id = %s AND origem = 'pncp'", (lid,)):
        if a['origem_url'] not in ativos.values():
            db.exe(b, 'DELETE FROM licitacao_anexos WHERE id = %s', (a['id'],))
    anexo_do = {s: db.um(b, "SELECT id FROM licitacao_anexos WHERE licitacao_id = %s AND origem = 'pncp' AND origem_url = %s", (lid, u)) for s, u in ativos.items()}
    # histórico: cada registro do PNCP vira uma movimentação
    for h in hist:
        quando = _dt(h.get('logManutencaoDataInclusao'))
        acao = (h.get('tipoLogManutencaoNome') or 'Atualização').strip()
        cat = (h.get('categoriaLogManutencaoNome') or 'Contratação').strip()
        anexo = None
        if h.get('categoriaLogManutencao') == 6 or h.get('documentoTitulo'):
            tit = ' '.join(str(h.get('documentoTitulo') or '').replace('_', ' ').split())
            texto = f"PNCP: {acao.lower()} de documento. {(h.get('documentoTipo') or 'Documento').upper()}{' / ' + tit if tit else ''}."
            anexo = anexo_do.get(h.get('documentoSequencial'))
        elif h.get('categoriaLogManutencao') == 5:
            r = res.get((h.get('itemNumero'), h.get('itemResultadoSequencial'))) or {}
            forn = r.get('nomeRazaoSocialFornecedor')
            val = r.get('valorTotalHomologado')
            texto = f"PNCP: resultado do item {h.get('itemNumero')}" + (f' — {forn}' if forn else '') + (
                f" (R$ {Decimal(str(val)):,.2f})".replace(',', 'X').replace('.', ',').replace('X', '.') if val is not None else '') + '.'
            if acao != 'Inclusão':
                texto = texto[:-1] + f' ({acao.lower()}).'
        elif h.get('categoriaLogManutencao') == 4:
            texto = f"PNCP: {acao.lower()} do item {h.get('itemNumero')}."
        else:
            texto = f'PNCP: {acao.lower()} da {cat.lower()}.'
        if h.get('justificativa'):
            texto += f" Justificativa: {' '.join(str(h['justificativa']).split())[:400]}"
        chave = 'pncp:' + ':'.join(str(h.get(c) or '') for c in ('logManutencaoDataInclusao', 'tipoLogManutencao', 'categoriaLogManutencao',
                                                                   'documentoSequencial', 'itemNumero', 'itemResultadoSequencial'))
        evento(b, lid, texto, quando=quando, anexo_id=anexo['id'] if anexo else None, origem='pncp', chave=chave, criado_por='PNCP')
    # situação da contratação: revogada, anulada ou suspensa no PNCP vale no cadastro
    sit = (c.get('situacaoCompraNome') or '').strip()
    if sit and sit != x['pncp_situacao']:
        evento(b, lid, f'PNCP: situação da contratação — {sit}.', quando=_dt(c.get('dataAtualizacao')), origem='pncp',
               chave=f'pncp-sit:{sit}', criado_por='PNCP')
    nova_sit = _SIT_PNCP.get(sit.split()[0] if sit else '', '')
    if nova_sit and nova_sit != x['situacao']:
        evento(b, lid, f"Situação alterada de {x['situacao'] or 'não informada'} para {nova_sit} (conforme o PNCP).", origem='pncp',
               chave=f'pncp-situacao:{nova_sit}', criado_por='PNCP')
        db.exe(b, 'UPDATE licitacoes SET situacao = %s WHERE id = %s', (nova_sit, lid))
    if painel:
        import json
        db.exe(b, 'UPDATE licitacoes SET pncp_dados = %s::jsonb WHERE id = %s', (json.dumps(painel, ensure_ascii=False), lid))
    hom = c.get('valorTotalHomologado')
    db.exe(b, """UPDATE licitacoes SET pncp_situacao = %s, pncp_homologado = %s, pncp_erro = '', pncp_sync_em = now(),
                 valor = coalesce(valor, %s), encerramento = coalesce(encerramento, %s), abertura = coalesce(abertura, %s) WHERE id = %s""",
           (sit, hom, c.get('valorTotalEstimado'), _dt(c.get('dataEncerramentoProposta')), _dt(c.get('dataAberturaProposta')), lid))
    extra = (f", {painel['resumo']['itens']} item(ns), {painel['resumo']['atas']} ata(s) e {painel['resumo']['contratos']} contrato(s)/empenho(s)" if painel else '')
    return f'{len(hist)} movimentação(ões) e {len(ativos)} documento(s) no PNCP' + extra + (f', {novos} documento(s) novo(s)' if novos else '')


def pncp_tick(limite=6):
    """Worker: atualiza do PNCP as licitações vinculadas (cada uma a cada 6 horas; poucas por volta, a API é lenta)."""
    from . import orgaos
    for o in orgaos.todos():
        b = o['banco']
        try:
            xs = db.todos(b, f"""SELECT id FROM licitacoes WHERE ((fonte = 'manual' AND pncp_id <> '') OR fonte = 'pncp')  -- 16/12/2026: documentos das dispensas do PNCP
                                 AND (pncp_sync_em IS NULL OR pncp_sync_em < now() - interval '{PNCP_INTERVALO_H} hours'
                                      OR (pncp_dados IS NULL AND pncp_sync_em < now() - interval '15 minutes'))  -- 11/12/2026: painel ainda não montado
                                 ORDER BY pncp_sync_em NULLS FIRST LIMIT %s""", (limite,))
        except Exception:
            continue
        for x in xs:
            try:
                pncp_sincronizar(b, x['id'])
            except Exception:
                db.exe(b, "UPDATE licitacoes SET pncp_erro = 'falha ao ler o PNCP', pncp_sync_em = now() WHERE id = %s", (x['id'],))


# ---- 11/12/2026: painel do PNCP na página da licitação (itens e resultados, atas, contratos e empenhos, documentos) ----
PNCP_ORGAO = 'https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}'
PNCP_CONTRATOS = 'https://pncp.gov.br/api/consulta/v1/contratos'
_CACHE_CT = {}  # contratos do órgão por ano (a consulta é pesada): vale 1 hora


def _lista(v):
    if isinstance(v, dict):
        v = v.get('data') or []
    return v if isinstance(v, list) else []


def _br(v):
    d = _dt(v)
    return d.strftime('%d/%m/%Y') if d else ''


def _num(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _contratos_do_orgao(cnpj, ano):
    import time
    from datetime import date
    ch = (cnpj, ano)
    if ch in _CACHE_CT and time.time() - _CACHE_CT[ch][0] < 3600:
        return _CACHE_CT[ch][1]
    fim = min(date(ano, 12, 31), date.today())
    todos, pg = [], 1
    while pg <= 20:
        d = _pncp_get(PNCP_CONTRATOS, params={'dataInicial': f'{ano}0101', 'dataFinal': fim.strftime('%Y%m%d'), 'cnpjOrgao': cnpj, 'pagina': pg, 'tamanhoPagina': 500})
        todos += _lista(d)
        if not isinstance(d, dict) or pg >= (d.get('totalPaginas') or 1):
            break
        pg += 1
    _CACHE_CT[ch] = (time.time(), todos)
    return todos


def _docs(url):
    out = []
    for a in _lista(_pncp_get(url)):
        if a.get('url') and a.get('statusAtivo', True):
            out.append(dict(url=a['url'], titulo=' '.join(str(a.get('titulo') or a.get('tipoDocumentoNome') or 'Documento').replace('_', ' ').split())[:200],
                            tipo=a.get('tipoDocumentoNome') or '', data=_br(a.get('dataPublicacaoPncp'))))
    return out


def pncp_painel(b, lid, k, c, antigo=None):
    """Monta o retrato da contratação no PNCP (guardado em pncp_dados) e põe atas e contratos/empenhos na linha do tempo."""
    from datetime import date, datetime
    from decimal import Decimal
    api = PNCP_API.format(**k)
    pid = f"{k['cnpj']}-1-{k['seq']:06d}/{k['ano']}"
    antigo = antigo or {}
    # itens e resultados (o resultado só é relido quando o item mudou)
    ant = {i['numero']: i for i in antigo.get('itens', [])}
    itens, pg, lidos = [], 1, 0
    while pg <= 20:
        lote = _lista(_pncp_get(api + '/itens', params={'pagina': pg, 'tamanhoPagina': 100}))
        for i in lote:
            n = i.get('numeroItem')
            res = []
            if i.get('temResultado'):
                velho = ant.get(n) or {}
                if velho.get('atualizado') == i.get('dataAtualizacao') and velho.get('resultados') is not None:
                    res = velho['resultados']
                elif lidos < 150:
                    lidos += 1
                    res = [dict(seq=r.get('sequencialResultado'), fornecedor=r.get('nomeRazaoSocialFornecedor') or '', doc=r.get('niFornecedor') or '', qtd=_num(r.get('quantidadeHomologada')),
                                unitario=_num(r.get('valorUnitarioHomologado')), total=_num(r.get('valorTotalHomologado')),
                                situacao=r.get('situacaoCompraItemResultadoNome') or '', data=_br(r.get('dataResultado')))
                           for r in _lista(_pncp_get(api + f'/itens/{n}/resultados'))]
                else:
                    res = None
            itens.append(dict(numero=n, descricao=' '.join(str(i.get('descricao') or '').split())[:300], qtd=_num(i.get('quantidade')),
                              unidade=i.get('unidadeMedida') or '', unitario=_num(i.get('valorUnitarioEstimado')), total=_num(i.get('valorTotal')),
                              situacao=i.get('situacaoCompraItemNome') or '', tipo=i.get('materialOuServicoNome') or '',
                              atualizado=i.get('dataAtualizacao'), resultados=res))
        if len(lote) < 100:
            break
        pg += 1
    # atas de registro de preços
    atas = []
    for a in _lista(_pncp_get(api + '/atas')):
        sa = a.get('sequencialAta') or int(str(a.get('numeroControlePNCP', '0')).split('-')[-1] or 0)
        atas.append(dict(numero=f"{a.get('numeroAtaRegistroPreco')}/{a.get('anoAta')}", controle=a.get('numeroControlePNCP') or '',
                         assinatura=_br(a.get('dataAssinatura')), inicio=_br(a.get('dataVigenciaInicio')), fim=_br(a.get('dataVigenciaFim')),
                         cancelada=bool(a.get('cancelado')), link=f"https://pncp.gov.br/app/atas/{k['cnpj']}/{k['ano']}/{k['seq']}/{sa}",
                         docs=_docs(api + f'/atas/{sa}/arquivos')))
        evento(b, lid, f"PNCP: ata de registro de preços nº {atas[-1]['numero']} assinada em {atas[-1]['assinatura'] or '—'}"
               + (f", vigente até {atas[-1]['fim']}" if atas[-1]['fim'] else '') + (' (cancelada)' if atas[-1]['cancelada'] else '') + '.',
               quando=_dt(a.get('dataPublicacaoPncp')) or _dt(a.get('dataInclusao')), url=atas[-1]['link'], origem='pncp',
               chave=f"pncp-ata:{atas[-1]['controle']}", criado_por='PNCP')
    # contratos e empenhos ligados à contratação (a consulta é por órgão e ano; filtra-se pelo número de controle da compra)
    ini = (_dt(c.get('dataPublicacaoPncp')) or datetime(k['ano'], 1, 1)).year
    ant_ct = {x['controle']: x for x in antigo.get('contratos', [])}
    contratos = []
    for ano in range(max(ini, date.today().year - 4), date.today().year + 1):
        for x in _contratos_do_orgao(k['cnpj'], ano):
            if x.get('numeroControlePncpCompra') != pid:
                continue
            ctl = x.get('numeroControlePNCP') or ''
            velho = ant_ct.get(ctl) or {}
            docs = velho.get('docs') if velho.get('atualizado') == x.get('dataAtualizacaoGlobal') and velho.get('docs') is not None else (
                _docs(PNCP_ORGAO.format(cnpj=k['cnpj']) + f"/contratos/{x.get('anoContrato')}/{x.get('sequencialContrato')}/arquivos") if len(contratos) < 60 else [])
            tipo = (x.get('tipoContrato') or {}).get('nome') or 'Contrato'
            contratos.append(dict(controle=ctl, numero=x.get('numeroContratoEmpenho') or '', tipo=tipo,
                                  fornecedor=' '.join(str(x.get('nomeRazaoSocialFornecedor') or '').split()), doc=x.get('niFornecedor') or '',
                                  valor=_num(x.get('valorGlobal')), assinatura=_br(x.get('dataAssinatura')), inicio=_br(x.get('dataVigenciaInicio')),
                                  fim=_br(x.get('dataVigenciaFim')), objeto=' '.join(str(x.get('objetoContrato') or '').split())[:300],
                                  atualizado=x.get('dataAtualizacaoGlobal'), docs=docs,
                                  link=f"https://pncp.gov.br/app/contratos/{k['cnpj']}/{x.get('anoContrato')}/{x.get('sequencialContrato')}"))
            ct = contratos[-1]
            val = f" (R$ {Decimal(str(ct['valor'])):,.2f})".replace(',', 'X').replace('.', ',').replace('X', '.') if ct['valor'] is not None else ''
            evento(b, lid, f"PNCP: {ct['tipo'].lower()} nº {ct['numero']} assinado em {ct['assinatura'] or '—'} — {ct['fornecedor']}{val}.",
                   quando=_dt(x.get('dataPublicacaoPncp')) or _dt(x.get('dataAssinatura')), url=ct['link'], origem='pncp', chave=f'pncp-ct:{ctl}', criado_por='PNCP')
    contratos.sort(key=lambda x: (x['assinatura'][6:] + x['assinatura'][3:5] + x['assinatura'][:2]) if x['assinatura'] else '', reverse=True)
    # vencedores (soma do homologado por fornecedor)
    venc = {}
    for i in itens:
        for r in i['resultados'] or []:
            v = venc.setdefault(r['fornecedor'] or '—', dict(fornecedor=r['fornecedor'] or '—', doc=r['doc'], itens=0, total=0.0))
            v['itens'] += 1; v['total'] += r['total'] or 0
    dados = dict(atualizado=datetime.now().strftime('%d/%m/%Y às %H:%M'), controle=pid, link=pncp_link(pid),
                 compra=dict(modalidade=c.get('modalidadeNome') or '', situacao=c.get('situacaoCompraNome') or '', srp=bool(c.get('srp')),
                             estimado=_num(c.get('valorTotalEstimado')), homologado=_num(c.get('valorTotalHomologado')),
                             abertura=_br(c.get('dataAberturaProposta')), encerramento=_br(c.get('dataEncerramentoProposta')),
                             amparo=((c.get('amparoLegal') or {}).get('nome') or ''), processo=c.get('processo') or ''),
                 itens=itens, atas=atas, contratos=contratos, vencedores=sorted(venc.values(), key=lambda v: -v['total']),
                 resumo=dict(itens=len(itens), com_resultado=sum(1 for i in itens if i['resultados']), atas=len(atas), contratos=len(contratos),
                             contratado=round(sum(x['valor'] or 0 for x in contratos), 2),
                             empenhos=sum(1 for x in contratos if 'empenho' in x['tipo'].lower())))
    return dados


def pncp_dados(x):
    """O retrato guardado do PNCP (dict) de uma licitação."""
    import json
    d = (x or {}).get('pncp_dados')
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = None
    return d or None


_EM_LEITURA = set()


def pncp_sincronizar_logo(b, lid, espera=25):
    """11/12/2026: leitura pedida no painel. A primeira leitura de uma contratação grande leva minutos (um pedido por item):
    roda em segundo plano e, se não acabar em alguns segundos, o painel avisa e a tela mostra o resultado depois."""
    import threading
    ch = (b, lid)
    if ch in _EM_LEITURA:
        return 'leitura do PNCP já em andamento; recarregue a página em alguns minutos'
    out = {}
    def roda():
        _EM_LEITURA.add(ch)
        try:
            out['r'] = pncp_sincronizar(b, lid)
        except Exception as e:
            out['r'] = f'falha ao ler o PNCP ({type(e).__name__})'
        finally:
            _EM_LEITURA.discard(ch)
    t = threading.Thread(target=roda, daemon=True)
    t.start(); t.join(espera)
    return out.get('r') or 'leitura em andamento (contratação grande: itens, resultados, atas e contratos); recarregue a página em alguns minutos'
