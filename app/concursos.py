"""Concursos públicos e processos seletivos (09/12/2026, PNTP 6.6 e 6.7; Prefeitura e Câmara).

Cada concurso (ou processo seletivo, ou outra seleção pública) tem os dados gerais e a lista de ATOS em ordem de data:
edital de abertura, retificações, inscrições deferidas, convocação para as provas, gabaritos, resultado e classificação,
homologação, convocação e nomeação, atribuição de aulas, anexos. Cada ato tem o documento (guardado no repositório do
portal, o mesmo da Legislação), um link ou o texto.

Importação do site antigo (Painel → Concursos e seleções → Importar): o órgão informa o endereço da lista de editais de
concursos do site antigo (plataforma comum dos sites de prefeituras, /portal/editais/<categoria>). O worker lê a lista,
abre cada publicação (1 pedido por segundo), agrupa as publicações pelo tipo e pelo número/ano do concurso, cria os
atos a partir dos arquivos e copia os documentos para o portal. Reimportar só lê o que mudou e não apaga nada do que foi
editado no painel.

PNTP: 6.6 (íntegra dos editais) pelo edital de abertura com documento; 6.7 (demais atos, no mínimo a lista de aprovados
com a classificação e as nomeações) pelo resultado/homologação e pelas convocações/nomeações. Atualidade pela
conferência da lista (botão "A lista está em dia") ou pela última alteração, em até 30 dias."""
import hashlib, html as H, re, time, unicodedata
from datetime import date, datetime, timedelta
from urllib.parse import quote, urljoin, urlsplit
import httpx
from . import db, config

TIPOS = {'concurso': 'Concurso público', 'seletivo': 'Processo seletivo', 'outro': 'Outra seleção pública'}
SITUACOES = ['Inscrições abertas', 'Em andamento', 'Homologado', 'Encerrado', 'Suspenso', 'Anulado', 'Revogado']
ATOS = ['Edital de abertura', 'Retificação', 'Inscrições', 'Convocação para provas', 'Gabarito', 'Resultado e classificação',
        'Homologação', 'Convocação e nomeação', 'Atribuição de aulas', 'Anexo', 'Outro']
A_EDITAL = ('Edital de abertura',)
A_RESULTADO = ('Resultado e classificação', 'Homologação')
A_NOMEACAO = ('Convocação e nomeação', 'Atribuição de aulas')
JANELA = 30
PAUSA = 1.0   # segundos entre pedidos ao site antigo (0 nos testes)
LIMITE_HTML = 3 * 1024 * 1024
TENTATIVAS = 3


def hoje():
    return config.hoje()


def sem_acento(s):
    return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()


def data_br(v, hora=False):
    if not v:
        return ''
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v)
        except ValueError:
            return v
    if hora and isinstance(v, datetime) and (v.hour or v.minute):
        return f'{v:%d/%m/%Y} às {v:%Hh%M}'
    return f'{v:%d/%m/%Y}'


def tamanho_txt(n):
    from .legis_arquivos import tamanho_txt as t
    return t(n)


# ---------------- consulta ----------------
def anos(b, publicos=False):
    a = [r['ano'] for r in db.todos(b, 'SELECT DISTINCT ano FROM concursos' + (' WHERE publicado' if publicos else '') + ' ORDER BY ano DESC')]
    return a or [hoje().year]


def situacao(x, agora=None):
    """Situação mostrada: "Inscrições abertas" no período de inscrição, mesmo que o cadastro diga "Em andamento"."""
    agora = agora or datetime.combine(hoje(), datetime.now().time())
    s = x.get('situacao') or 'Em andamento'
    if s in ('Em andamento', 'Inscrições abertas') and x.get('inscricoes_fim'):
        ini = x.get('inscricoes_inicio') or datetime.min
        if ini <= agora <= x['inscricoes_fim']:
            return 'Inscrições abertas'
        if s == 'Inscrições abertas' and agora > x['inscricoes_fim']:
            return 'Em andamento'
    return s


def lista(b, ano=None, tipo=None, sit=None, q=None, publicos=False):
    w, p = ['TRUE'], []
    if ano:
        w.append('c.ano=%s'); p.append(ano)
    if tipo in TIPOS:
        w.append('c.tipo=%s'); p.append(tipo)
    if q:
        w.append('(c.titulo ILIKE %s OR c.cargos ILIKE %s OR c.descricao ILIKE %s)'); p += [f'%{q}%'] * 3
    if publicos:
        w.append('c.publicado')
    xs = db.todos(b, f"""SELECT c.*, count(a.id) n_atos, max(a.data) ultimo,
                           coalesce(bool_or(a.tipo = ANY(%s) AND (a.url<>'' OR a.texto<>'')), FALSE) tem_edital,
                           coalesce(bool_or(a.tipo = ANY(%s) AND (a.url<>'' OR a.texto<>'')), FALSE) tem_resultado,
                           coalesce(bool_or(a.tipo = ANY(%s) AND (a.url<>'' OR a.texto<>'')), FALSE) tem_nomeacao,
                           count(a.id) FILTER (WHERE a.baixar) n_baixar
                         FROM concursos c LEFT JOIN concurso_atos a ON a.concurso_id=c.id
                         WHERE {' AND '.join(w)} GROUP BY c.id
                         ORDER BY c.ano DESC, c.tipo, c.numero DESC NULLS LAST, c.id DESC""", [list(A_EDITAL), list(A_RESULTADO), list(A_NOMEACAO)] + p)
    for x in xs:
        x['sit'] = situacao(x)
    if sit:
        xs = [x for x in xs if x['sit'] == sit]
    return xs


def um(b, cid, publicos=False):
    x = db.um(b, 'SELECT * FROM concursos WHERE id=%s' + (' AND publicado' if publicos else ''), (cid,))
    if not x:
        return None
    x['sit'] = situacao(x)
    x['atos'] = db.todos(b, 'SELECT * FROM concurso_atos WHERE concurso_id=%s ORDER BY data DESC NULLS LAST, id DESC', (cid,))
    return x


# ---------------- conferência ----------------
def conferir(b):
    c = db.cfg(b, 'concursos', {}) or {}
    c['conferido'] = hoje().isoformat()
    db.set_cfg(b, 'concursos', c)


def conferido(b):
    datas = []
    try:
        datas.append(date.fromisoformat(str((db.cfg(b, 'concursos', {}) or {}).get('conferido'))[:10]))
    except (TypeError, ValueError):
        pass
    r = db.um(b, 'SELECT (SELECT max(alterado_em) FROM concursos) c, (SELECT max(criado_em) FROM concurso_atos) a')
    datas += [v.date() for v in (r['c'], r['a']) if v]
    return max(datas) if datas else None


# ---------------- PNTP 6.6 e 6.7 ----------------
def pntp(b, h=None):
    h = h or hoje()
    link = '/transparencia/concursos'
    xs = lista(b, publicos=True)
    sel = [x for x in xs if x['tipo'] in ('concurso', 'seletivo')] or xs
    rec = conferido(b)
    atual = bool(rec) and rec >= h - timedelta(days=JANELA)
    m_atual = (f'lista conferida ou alterada em {rec:%d/%m/%Y} (até {JANELA} dias)' if atual else
               f'última conferência em {rec:%d/%m/%Y}: confira a lista (botão “A lista está em dia”) a cada mês' if rec else
               'a lista nunca foi conferida: use o botão “A lista está em dia” no painel')
    R = {}
    # 6.6: íntegra dos editais
    com = [x for x in sel if x['tem_edital']]
    recentes_sem = [x for x in sel if x['ano'] >= h.year - 1 and not x['tem_edital']]
    if not xs:
        d66, t66 = False, 'nenhum concurso ou processo seletivo cadastrado (Painel → Concursos e seleções)'
    elif not com:
        d66, t66 = False, 'nenhum concurso com o edital de abertura anexado'
    elif recentes_sem:
        d66, t66 = False, f"{len(recentes_sem)} concurso(s) de {h.year - 1} ou {h.year} sem o edital de abertura: " + ', '.join(x['titulo'] for x in recentes_sem[:3])
    else:
        d66, t66 = True, f'{len(com)} concurso(s) e seleção(ões) com a íntegra do edital'
    anteriores = [x for x in com if x['ano'] < h.year]
    R['6.6'] = dict(itens=dict(disponibilidade=d66, atualidade=d66 and atual, serie=bool(anteriores), gravacao=True, filtro=True),
                    det=f'Concursos e seleções: {t66}.', link=link, em_dia=atual,
                    motivos={'disponibilidade': t66, 'atualidade': m_atual,
                             'serie': f'editais desde {min(x["ano"] for x in anteriores)}' if anteriores else 'nenhum edital de anos anteriores cadastrado',
                             'gravacao': 'documentos e CSV na página', 'filtro': 'filtros de ano, tipo e situação'})
    # 6.7: demais atos (aprovados com classificação e nomeações)
    res = [x for x in sel if x['tem_resultado']]
    nom = [x for x in sel if x['tem_nomeacao']]
    if not res and not nom:
        d67, t67 = False, 'nenhum concurso com o resultado/classificação nem com as convocações e nomeações'
    elif not res:
        d67, t67 = False, 'falta a lista de aprovados com a classificação (ato “Resultado e classificação” ou “Homologação”)'
    elif not nom:
        d67, t67 = False, 'faltam as convocações e nomeações dos aprovados (ato “Convocação e nomeação”)'
    else:
        d67, t67 = True, f'resultado/classificação em {len(res)} e convocações/nomeações em {len(nom)} concurso(s) e seleção(ões)'
    R['6.7'] = dict(itens=dict(disponibilidade=d67, atualidade=d67 and atual, serie=True, gravacao=True, filtro=True),
                    det=f'Concursos e seleções: {t67}.', link=link, em_dia=atual,
                    motivos={'disponibilidade': t67, 'atualidade': m_atual, 'serie': 'não exigida', 'gravacao': 'documentos e CSV na página',
                             'filtro': 'filtros de ano, tipo e situação'})
    return R


# ---------------- classificação dos atos importados ----------------
def classificar(categoria, titulo, principal=False):
    """Tipo do ato pelo tipo de arquivo e pelo nome. `principal`: o arquivo principal da publicação (o "EDITAL" dela),
    classificado pelo título da publicação; se nada indicar outra coisa, é o edital de abertura."""
    t = sem_acento(f'{categoria} {titulo}')
    c = sem_acento(categoria).strip()
    if 'retifica' in t or 'errata' in t or 'cronograma' in t:
        return 'Retificação'
    if 'abertura' in t or 'normativo' in t:
        return 'Edital de abertura'
    if 'inscri' in t or 'deferi' in t:
        return 'Inscrições'
    if 'homolog' in t:
        return 'Homologação'
    if 'nomea' in t or 'posse' in t:
        return 'Convocação e nomeação'
    if 'gabarito' in t:
        return 'Gabarito'
    if 'atribui' in t:
        return 'Atribuição de aulas'
    if 'convoca' in t and any(k in t for k in ('prova', 'local', 'avalia')):
        return 'Convocação para provas'
    if 'classifica' in t or 'resultado' in t or 'aprovad' in t:
        return 'Resultado e classificação'
    if 'convoca' in t:
        return 'Convocação e nomeação'
    if 'anexo' in c:
        return 'Anexo'
    if principal or re.match(r'\s*(edital\s+(de\s+|do\s+)?)?(concurso|processo seletivo)', sem_acento(titulo)):
        return 'Edital de abertura'
    return 'Outro'


_NUM = re.compile(r'(?:n\s*[oº°.]?\s*)?0*(\d{1,3})\s*[/-]\s*((?:19|20)\d\d)')


def identificar(d):
    """(tipo, número, ano, título) do concurso a que pertence uma publicação do site antigo."""
    mod, tit = d.get('modalidade') or '', d.get('titulo') or ''
    m_, t_ = sem_acento(mod), sem_acento(tit)
    tipo = ('seletivo' if 'seletiv' in t_ else 'concurso' if 'concurso' in t_ else   # o título vence a modalidade (cadastrada errada às vezes)
            'seletivo' if 'seletiv' in m_ else 'concurso' if 'concurso' in m_ else 'outro')
    num = ano = None
    if tipo != 'outro':
        for txt in (t_, m_):
            k = txt.find('seletiv' if tipo == 'seletivo' else 'concurso')
            mm = _NUM.search(txt[k:]) if k >= 0 else None
            if mm:
                num, ano = int(mm.group(1)), int(mm.group(2))
                break
    if not ano:
        mm = re.match(r'\s*(\d+)\s*/\s*(\d{4})', d.get('processo') or '')
        if mm:
            num, ano = int(mm.group(1)), int(mm.group(2))
    if not ano:
        dt = d.get('publicado') or d.get('realizacao')
        ano = dt.year if dt else hoje().year
    if tipo != 'outro' and not num:
        num = 1
    if tipo == 'concurso':
        titulo = f'Concurso Público nº {num or 1:02d}/{ano}'
    elif tipo == 'seletivo':
        titulo = f'Processo Seletivo nº {num or 1:02d}/{ano}'
    else:
        base = (mod or tit).strip()
        base = base.capitalize() if base.isupper() else base
        titulo = base if str(ano) in base else (f'{base} ({num}/{ano})' if num else f'{base} ({ano})')
    return tipo, num, ano, titulo[:300]


def situacao_importada(s):
    s = sem_acento(s)
    return ('Homologado' if 'homolog' in s else 'Encerrado' if any(k in s for k in ('encerr', 'conclu')) else
            'Suspenso' if any(k in s for k in ('suspen', 'adiad')) else 'Anulado' if 'anulad' in s else 'Revogado' if 'revogad' in s else 'Em andamento')


# ---------------- leitura das páginas do site antigo ----------------
def _texto(s):
    s = re.sub(r'(?i)<br\s*/?>|</p>|</div>', '\n', s or '')
    s = H.unescape(re.sub(r'<[^>]+>', ' ', s)).replace('\xa0', ' ')
    linhas = [' '.join(l.split()) for l in s.split('\n')]
    return '\n'.join(l for l in linhas if l).strip()


def _dt(s):
    m = re.search(r'(\d{2})/(\d{2})/(\d{4})(?:\D+(\d{1,2})h(\d{2}))?', s or '')
    if not m:
        return None
    try:
        return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), int(m.group(4) or 0), int(m.group(5) or 0))
    except ValueError:
        return None


def ler_lista(html, base):
    """[(id, url, atualizado)] das publicações da lista de editais (mesma categoria e mesmo site do endereço informado)."""
    p = urlsplit(base)
    mcat = re.search(r'/portal/editais/(\d+)', p.path)
    cat = mcat.group(1) if mcat else r'\d+'
    rx = re.compile(rf'href="((?:https?://[^/"]+)?/portal/editais/\d+/{cat}/(\d+)/?)"')
    vistos, out = set(), []
    for m in re.finditer(r'<div class="ed_edital"[^>]*>(.*?)(?=<div class="ed_edital"|$)', html, re.S):
        bloco = m.group(1)
        h = rx.search(bloco)
        if not h:
            continue
        url = urljoin(base, h.group(1))
        if urlsplit(url).hostname != p.hostname or h.group(2) in vistos:
            continue
        vistos.add(h.group(2))
        at = re.search(r'Atualizado em:\s*([^<]+)<', bloco)
        out.append((h.group(2), url, ' '.join(at.group(1).split()) if at else ''))
    if not out:  # outra marcação: só os links
        for h in rx.finditer(html):
            url = urljoin(base, h.group(1))
            if urlsplit(url).hostname == p.hostname and h.group(2) not in vistos:
                vistos.add(h.group(2)); out.append((h.group(2), url, ''))
    return out


def ler_detalhe(html, url):
    d = {'url': url}
    t = re.search(r'class="ed_titulo_edital[^"]*">\s*(?:<span[^>]*>)?(.*?)<(?:/span|div|a|button|span)\b', html, re.S)
    if not t:
        t = re.search(r'<title>[^<]*?-\s*([^<]+)</title>', html)
    d['titulo'] = _texto(t.group(1))[:400] if t else ''
    campos = {}
    for n, v in re.findall(r'class="ed_nome_detalhe[^"]*">(.*?)</div>\s*<div class="ed_descricao_detalhe[^"]*">(.*?)</div>', html, re.S):
        campos[sem_acento(_texto(n))] = _texto(v)
    d['situacao'] = campos.get('situacao', '')
    d['modalidade'] = campos.get('modalidade', '')
    d['processo'] = next((v for k, v in campos.items() if 'processo' in k), '')
    d['publicado'] = _dt(campos.get('publicado em', ''))
    d['realizacao'] = _dt(next((v for k, v in campos.items() if k.startswith('realiza')), ''))
    d['ins_ini'] = _dt(next((v for k, v in campos.items() if 'inicio das inscri' in k), ''))
    d['ins_fim'] = _dt(next((v for k, v in campos.items() if 'fim das inscri' in k), ''))
    m = re.search(r'class="ed_descricao_edital[^"]*"[^>]*>(.*?)(?:<!--\s*FIM DESCRI|<div class="ed_navegacao_edital)', html, re.S)
    d['descricao'] = _texto(m.group(1))[:20000] if m else ''
    arqs = []
    for m in re.finditer(r'<div class="ed_arquivo_edital[^"]*"(?:\s+data-categoria="([^"]*)")?\s*>\s*<a href="([^"]+)"(.*?)</a>', html, re.S):
        cat_id, href, dentro = m.group(1) or '', m.group(2), m.group(3)
        dh = re.search(r'class="ed_data_hora_arquivo[^"]*">(.*?)</div>', dentro, re.S)
        tp = re.search(r'class="ed_descricao_tipo_arquivo[^"]*">(.*?)</span>', dentro, re.S)
        nm = re.search(r'class="ed_nome_arquivo[^"]*">(.*?)(?:<span class="ed_info_tamanho_arquivo|</div>)', dentro, re.S)
        tm = re.search(r'class="ed_info_tamanho_arquivo[^"]*">(.*?)</span>', dentro, re.S)
        arqs.append(dict(url=urljoin(url, H.unescape(href)), data=_dt(_texto(dh.group(1)) if dh else ''),
                         categoria=_texto(tp.group(1)) if tp else '', nome=(_texto(nm.group(1)) if nm else '')[:400],
                         tamanho=_texto(tm.group(1)) if tm else '', principal=cat_id == 'e'))
    d['arquivos'] = arqs
    return d


# ---------------- leitura segura (mesmas regras do download da Legislação) ----------------
def _get_html(url):
    from . import legis_arquivos as LA
    url = LA.validar_link(url)
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False, transport=LA.TRANSPORTE,
                      headers={'User-Agent': config.USER_AGENT + ' (importacao de concursos do proprio orgao)'}) as c:
        for _ in range(6):
            p = urlsplit(url)
            if p.scheme != 'https' or p.port not in (None, 443):
                raise ValueError('redirecionado para endereço que não é https')
            if not LA._publico((p.hostname or '').lower()):
                raise ValueError('endereço que não é da internet pública')
            r = c.get(url)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location'):
                url = urljoin(url, r.headers['location']); continue
            if r.status_code != 200:
                raise ValueError(f'o site respondeu HTTP {r.status_code}')
            if len(r.content) > LIMITE_HTML:
                raise ValueError('página grande demais')
            return r.text
    raise ValueError('redirecionamentos demais')


def baixar(url):
    """Download do documento. O site antigo responde uma página que redireciona (meta refresh) para o arquivo, cujo
    nome às vezes tem espaços e acentos: a leitura comum corta o nome no primeiro espaço; aqui o endereço é refeito inteiro."""
    from . import legis_arquivos as LA
    try:
        return LA.baixar(url)
    except ValueError as e:
        if 'HTTP 404' not in str(e) and 'página do site' not in str(e):
            raise
        erro = e
    m = re.search(r"""http-equiv=["']?refresh["']?[^>]*content=["']\s*\d*\s*[;,]\s*url=([^"']+)["']""", _get_html(url), re.I)
    if not m:
        raise erro
    return LA.baixar(urljoin(url, quote(H.unescape(m.group(1)).strip(), safe='/:%?=&')))


# ---------------- importação (roda no worker) ----------------
def _imp(b):
    return db.cfg(b, 'concursos_importacao', {}) or {}


def _imp_gravar(b, c):
    db.set_cfg(b, 'concursos_importacao', c)


def pedir_importacao(b, url, quem):
    from . import legis_arquivos as LA
    url = LA.validar_link(url)
    if not re.search(r'/portal/editais/\d+', urlsplit(url).path):
        raise ValueError('informe o endereço da lista de editais de concursos do site antigo (…/portal/editais/<número>)')
    c = _imp(b)
    c.update(url=url, estado='pedido', pedido_em=datetime.now().isoformat(timespec='seconds'), por=(quem or '')[:120],
             msg='na fila: começa em até 1 minuto', fila=[], novos_concursos=0, novos_atos=0, falhas=0, ult_falha='')
    _imp_gravar(b, c)


def importacao(b):
    c = _imp(b)
    c['baixar'] = db.um(b, 'SELECT count(*) n FROM concurso_atos WHERE baixar')['n']
    c['erros_baixar'] = db.um(b, "SELECT count(*) n FROM concurso_atos WHERE NOT baixar AND baixar_erro<>'' AND url LIKE 'https://%%'")['n']
    return c


def _gravar_publicacao(b, d):
    """Cria ou completa o concurso e os atos de uma publicação lida do site antigo. Devolve (novo concurso?, atos novos)."""
    tipo, num, ano, titulo = identificar(d)
    chave = f'{tipo}:{num or 0}/{ano}' if tipo != 'outro' else f"outro:{re.sub(r'[^a-z0-9]+', '-', sem_acento(titulo))[:80]}:{num or 0}/{ano}"
    x = db.um(b, 'SELECT id FROM concursos WHERE origem_chave=%s', (chave,))
    sit = situacao_importada(d.get('situacao'))
    pub = d['publicado'].date() if d.get('publicado') else None
    novo = not x
    if novo:
        cid = db.um(b, """INSERT INTO concursos (tipo, numero, ano, titulo, situacao, publicado_em, inscricoes_inicio, inscricoes_fim, realizacao, origem_chave, origem_url, criado_por)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'importação') RETURNING id""",
                    (tipo, num, ano, titulo, sit, pub, d.get('ins_ini'), d.get('ins_fim'), d.get('realizacao'), chave, d['url']))['id']
    else:
        cid = x['id']
        db.exe(b, """UPDATE concursos SET publicado_em=LEAST(publicado_em, %s), inscricoes_inicio=COALESCE(inscricoes_inicio, %s), inscricoes_fim=COALESCE(inscricoes_fim, %s),
                     realizacao=COALESCE(realizacao, %s), situacao=CASE WHEN situacao='Em andamento' AND %s IN ('Homologado','Encerrado') THEN %s ELSE situacao END WHERE id=%s""",
               (pub, d.get('ins_ini'), d.get('ins_fim'), d.get('realizacao'), sit, sit, cid))
    n = 0
    for a in d['arquivos']:
        if a.get('principal'):
            nome = f"Edital: {d['titulo']}" if d.get('titulo') else (a['nome'] or 'Edital')
            tipo_ato = classificar('', d.get('titulo') or '', principal=True)
        else:
            nome = a['nome'] or a['categoria'] or d['titulo'] or 'Documento'
            tipo_ato = classificar(a['categoria'], nome)
        # o código do link de download muda a cada vez que a página abre: a chave é a publicação + o arquivo
        chave_a = d['url'] + '#' + hashlib.sha1(f"{a['categoria']}|{a['nome']}|{a['data']}|{a.get('tamanho', '')}".encode()).hexdigest()[:16]
        r = db.um(b, """INSERT INTO concurso_atos (concurso_id, tipo, titulo, data, url, origem_url, baixar) VALUES (%s,%s,%s,%s,%s,%s,TRUE)
                        ON CONFLICT (origem_url) DO NOTHING RETURNING id""",
                  (cid, tipo_ato, nome[:400], a['data'] or d.get('publicado'), a['url'], chave_a))
        n += 1 if r else 0
    if not d['arquivos'] and (d.get('descricao') or d.get('titulo')):
        r = db.um(b, """INSERT INTO concurso_atos (concurso_id, tipo, titulo, data, texto, origem_url) VALUES (%s,%s,%s,%s,%s,%s)
                        ON CONFLICT (origem_url) DO UPDATE SET texto=EXCLUDED.texto RETURNING (xmax = 0) novo""",
                  (cid, classificar('', d['titulo']), (d['titulo'] or 'Publicação')[:400], d.get('publicado'), d.get('descricao') or '', d['url']))
        n += 1 if r and r['novo'] else 0
    if n:
        db.exe(b, 'UPDATE concursos SET alterado_em=now() WHERE id=%s', (cid,))
    return novo, n


def avancar(o, segundos=40):
    """Um passo da importação pedida no painel: lê a lista e as publicações (1 por segundo), depois baixa os documentos."""
    b = o['banco']; fim = time.monotonic() + segundos
    c = _imp(b)
    if c.get('estado') == 'pedido':
        try:
            itens = ler_lista(_get_html(c['url']), c['url'])
        except Exception as e:
            c.update(estado='erro', msg=f"não deu para ler a lista: {e if isinstance(e, ValueError) else type(e).__name__}")
            _imp_gravar(b, c); return
        if not itens:
            c.update(estado='erro', msg='a página não tem a lista de editais esperada (confira o endereço)')
            _imp_gravar(b, c); return
        vistos = c.get('vistos') or {}
        c['fila'] = [[i, u, at] for i, u, at in itens if not at or vistos.get(i) != at]
        c.update(estado='rodando', total=len(itens), msg=f"{len(itens)} publicações na lista; {len(c['fila'])} para ler")
        _imp_gravar(b, c)
    while c.get('estado') == 'rodando' and c.get('fila') and time.monotonic() < fim:
        i, u, at = c['fila'][0]
        time.sleep(PAUSA)
        try:
            novo, n = _gravar_publicacao(b, ler_detalhe(_get_html(u), u))
            c['novos_concursos'] = c.get('novos_concursos', 0) + (1 if novo else 0)
            c['novos_atos'] = c.get('novos_atos', 0) + n
            v = c.get('vistos') or {}
            v[i] = at
            c['vistos'] = v
        except Exception as e:
            c['falhas'] = c.get('falhas', 0) + 1
            c['ult_falha'] = f"{u}: {e if isinstance(e, ValueError) else type(e).__name__}"[:300]
        c['fila'] = c['fila'][1:]
        c['msg'] = f"lendo as publicações: faltam {len(c['fila'])} de {c.get('total', 0)}"
        _imp_gravar(b, c)
    if c.get('estado') == 'rodando' and not c.get('fila'):
        resta = fim - time.monotonic()
        if resta > 2:
            processar(o, resta)
        c = _imp(b)
        falta = db.um(b, 'SELECT count(*) n FROM concurso_atos WHERE baixar')['n']
        if not falta:
            c.update(estado='ok', fim_em=datetime.now().isoformat(timespec='seconds'),
                     msg=f"concluída: {c.get('novos_concursos', 0)} concurso(s) e {c.get('novos_atos', 0)} ato(s) novos" + (f"; {c['falhas']} publicação(ões) não lida(s)" if c.get('falhas') else ''))
        else:
            c['msg'] = f'copiando os documentos para o portal: faltam {falta}'
        _imp_gravar(b, c)


def processar(o, segundos=30):
    """Baixa para o repositório do portal os documentos dos atos que ainda são link externo."""
    from . import legis_arquivos as LA
    b = o['banco']; fim = time.monotonic() + segundos; ok = falhas = 0
    while time.monotonic() < fim:
        x = db.um(b, 'SELECT id, url, baixar_tentativas FROM concurso_atos WHERE baixar ORDER BY baixar_tentativas, id LIMIT 1')
        if not x:
            break
        if not x['url'].startswith('https://'):
            db.exe(b, 'UPDATE concurso_atos SET baixar=FALSE WHERE id=%s', (x['id'],)); continue
        time.sleep(PAUSA)
        try:
            url, tam = LA.guardar(o, baixar(x['url']))
            db.exe(b, "UPDATE concurso_atos SET url=%s, tamanho=%s, baixar=FALSE, baixar_erro='' WHERE id=%s", (url, tam, x['id']))
            ok += 1
        except Exception as e:
            t = x['baixar_tentativas'] + 1
            msg = str(e) if isinstance(e, ValueError) else f'falha de conexão ({type(e).__name__})'
            db.exe(b, 'UPDATE concurso_atos SET baixar_tentativas=%s, baixar=%s, baixar_erro=%s WHERE id=%s', (t, t < TENTATIVAS, msg[:200], x['id']))
            falhas += 1
    return ok, falhas


def tick(segundos=40):
    """Worker, a cada minuto: importações pedidas no painel e documentos na fila."""
    from . import orgaos
    fim = time.monotonic() + segundos
    for o in orgaos.todos():
        resta = fim - time.monotonic()
        if resta < 3:
            return
        try:
            b = o['banco']
            if not db.um(b, "SELECT 1 x FROM information_schema.tables WHERE table_name='concursos'"):
                continue
            if _imp(b).get('estado') in ('pedido', 'rodando'):
                avancar(o, resta)
            elif db.um(b, 'SELECT 1 x FROM concurso_atos WHERE baixar LIMIT 1'):
                processar(o, resta)
        except Exception:
            import traceback; traceback.print_exc()
