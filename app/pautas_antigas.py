"""Pautas das sessões trazidas do site antigo da Câmara (sistema Webline) — 15/12/2026.

No site antigo, a pauta de cada sessão lista os documentos por grupo (Requerimentos, Indicações, Moções, Documentos que
serão apresentados, Proposituras que serão deliberadas, Denúncias), cada um com número, data, situação, autor, ementa e o
PDF. Aqui cada documento vira um item da pauta da sessão do portal, ligado à proposição (criada se ainda não existir) com o
PDF anexado, para que a página da sessão liste os documentos e o cidadão abra o teor de cada um.

O pedido é feito no painel (Sessões → "Trazer as pautas do site antigo", com o endereço da lista de pautas); o worker lê a
lista de sessões do site antigo, casa com as sessões do portal (tipo e data; depois tipo, número e ano) e importa uma
sessão por vez, sem pressa (PAUSA entre pedidos). Sessões que já têm itens na pauta não são tocadas."""
import html as H, re, secrets, time, unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, parse_qs
import httpx
from . import config, db

CFG = 'pautas_antigas'
PAUSA = 0.5          # segundos entre pedidos ao site antigo (0 nos testes)
LIMITE_HTML = 3 * 1024 * 1024
MAX_PAGINAS = 80
# grupos da pauta, na ordem em que aparecem na página da sessão
GRUPOS = ('Requerimentos', 'Indicações', 'Moções', 'Documentos apresentados', 'Proposituras deliberadas', 'Denúncias')
_CURTO = {'documentos que serao apresentados': 'Documentos apresentados', 'proposituras que serao deliberadas': 'Proposituras deliberadas',
          'requerimentos': 'Requerimentos', 'indicacoes': 'Indicações', 'mocoes': 'Moções', 'denuncias': 'Denúncias'}


def sem_acento(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()).strip()


def _texto(s):
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def href(s):
    """Endereço de um atributo href: só &amp; vira & (html.unescape estragaria '&notid=' e '&copy=')."""
    return (s or '').replace('&amp;', '&')


def grupo_curto(rotulo):
    return _CURTO.get(sem_acento(_texto(rotulo)), _texto(rotulo)[:60])


# ---------------- acesso ao site antigo (só https público) ----------------
def _cliente():
    from . import legis_arquivos as LA
    return httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False, transport=LA.TRANSPORTE,
                        headers={'User-Agent': UA})


# 15/12/2026: o site antigo (Webline) não entrega o PDF a quem não se apresenta como navegador ("Mozilla/5.0"):
# devolve uma página do site no lugar do script com o endereço do arquivo
UA = 'Mozilla/5.0 (compatible; ' + config.USER_AGENT + '; acervo do proprio orgao)'


def _conferir(url):
    from . import legis_arquivos as LA
    p = urlsplit(url)
    if p.scheme != 'https' or p.port not in (None, 443):
        raise ValueError('endereço que não é https')
    if not LA._publico((p.hostname or '').lower()):
        raise ValueError('endereço que não é da internet pública')


def _pedir(metodo, url, dados=None):
    _conferir(url)
    with _cliente() as c:
        for _ in range(6):
            r = c.request(metodo, url, data=dados) if metodo == 'POST' else c.get(url)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location'):
                url = urljoin(url, r.headers['location']); _conferir(url); metodo, dados = 'GET', None
                continue
            if r.status_code != 200:
                raise ValueError(f'o site respondeu HTTP {r.status_code}')
            if len(r.content) > LIMITE_HTML:
                raise ValueError('página grande demais')
            return r.text, url
    raise ValueError('redirecionamentos demais')


def get_html(url):
    time.sleep(PAUSA)
    return _pedir('GET', url)[0]


def baixar_pdf(base, form):
    """O arquivo sai de um POST (indexAjax.php) que responde um script com location.href para a cópia temporária do PDF."""
    from . import legis_arquivos as LA
    time.sleep(PAUSA)
    txt, url = _pedir('POST', urljoin(base, form['action']), form['campos'])
    m = re.search(r"""location\.href\s*=\s*['"]([^'"]+)['"]""", txt)
    if not m:
        raise ValueError('o site não devolveu o arquivo')
    dados = LA.baixar(urljoin(url, m.group(1).replace(' ', '%20')))
    if not dados.startswith(b'%PDF-'):
        raise ValueError('o arquivo não é PDF')
    return dados


# ---------------- leitura das páginas ----------------
_SESSAO = re.compile(r'Sess[aã]o\s+(Ordin[aá]ria|Extraordin[aá]ria|Solene|Especial)\s+0*(\d+)\s*[-/]\s*(\d{4})', re.I)
TIPOS_SES = {'ordinaria': 'Ordinária', 'extraordinaria': 'Extraordinária', 'solene': 'Solene', 'especial': 'Especial'}


def ler_lista_sessoes(html, base):
    """Lista de pautas: [{id, tipo, numero, ano, data, url}] (o id é o da sessão no site antigo)."""
    out, vistos = [], set()
    for m in re.finditer(r'<a[^>]+href="([^"]*[?&]id=(\d+)[^"]*)"[^>]*>([\s\S]{0,400}?)</a>', html):
        href, sid, txt = globals()['href'](m.group(1)), m.group(2), _texto(m.group(3))
        s = _SESSAO.search(txt)
        if not s or sid in vistos:
            continue
        vistos.add(sid)
        # a data vem no link seguinte, com o mesmo id ("19/10/2026 19:00")
        d = re.search(r'id=' + sid + r'[^"]*"[^>]*>\s*(?:<[^>]+>\s*)*(\d{2})/(\d{2})/(\d{4})', html[m.end():m.end() + 1500])
        out.append({'id': int(sid), 'tipo': TIPOS_SES[sem_acento(s.group(1))], 'numero': int(s.group(2)), 'ano': int(s.group(3)),
                    'data': date(int(d.group(3)), int(d.group(2)), int(d.group(1))) if d else None, 'url': urljoin(base, href)})
    return out


def ler_grupos(html, base):
    """Página da sessão: [(grupo, url da lista)] na ordem das colunas das tabelas de pauta."""
    out = []
    for t in re.finditer(r'<table[^>]*>([\s\S]*?)</table>', html):
        corpo = t.group(1)
        ths = [_texto(x) for x in re.findall(r'<th[^>]*>([\s\S]*?)</th>', corpo)]
        tds = re.findall(r'<td[^>]*>([\s\S]*?)</td>', corpo)
        for i, td in enumerate(tds):
            a = re.search(r'href="([^"]*view=LIST-SES-DOC[^"]*)"', td)
            if a and i < len(ths):
                out.append((grupo_curto(ths[i]), urljoin(base, href(a.group(1)))))
    return out


_ITEM = re.compile(r'<h4>\s*([^<]*?)\s+N(?:&ordm;?|º|°|o\.?)\s*0*(\d+)\s*[-/]\s*(\d{4})\s*</h4>', re.I)


def _campo(bloco, nome):
    m = re.search(r'<h4>\s*' + nome + r'[^<]*</h4>([\s\S]*?)</div>', bloco, re.I)
    return _texto(m.group(1)) if m else ''


def ler_documentos(html):
    """Lista de documentos de um grupo: [{tipo, numero, ano, data, situacao, autor, ementa, form}]."""
    html = re.sub(r'<!--[\s\S]*?-->', '', html)
    ms = list(_ITEM.finditer(html))
    out = []
    for k, m in enumerate(ms):
        bloco = html[m.end(): ms[k + 1].start() if k + 1 < len(ms) else len(html)]
        f = re.search(r'<form[^>]+action="([^"]+)"[^>]*>([\s\S]*?)</form>', bloco)
        form = None
        if f:
            campos = {H.unescape(n): H.unescape(v) for n, v in re.findall(r'<input[^>]+type="hidden"[^>]+name="([^"]+)"[^>]+value="([^"]*)"', f.group(2))}
            if campos.get('id'):
                form = {'action': href(f.group(1)), 'campos': campos}
        det = re.search(r'href="([^"]*idprojeto=\d+[^"]*)"', bloco)
        d = re.search(r'(\d{2})/(\d{2})/(\d{4})', _campo(bloco, 'Data'))
        out.append({'tipo': _texto(m.group(1)), 'numero': int(m.group(2)), 'ano': int(m.group(3)),
                    'data': date(int(d.group(3)), int(d.group(2)), int(d.group(1))) if d else None,
                    'situacao': _campo(bloco, 'Situa'), 'autor': _campo(bloco, 'Autor'), 'ementa': _campo(bloco, 'Ementa'), 'form': form,
                    'detalhe': href(det.group(1)) if det else None})
    return out


def tipo_portal(nome):
    from . import legislativo as L
    n = sem_acento(nome)
    for t in sorted(L.TIPO_SIGLA, key=len, reverse=True):
        if sem_acento(t) == n:
            return t
    for t in sorted(L.TIPO_SIGLA, key=len, reverse=True):
        if n.startswith(sem_acento(t)):
            return t
    return None


def situacao_portal(s):
    from . import legislativo as L
    n = sem_acento(s)
    for x in L.SITUACOES_PROP:
        if sem_acento(x) == n:
            return x
    return (s or '').strip().capitalize()[:60] or 'Em tramitação'


# ---------------- gravação ----------------
def ler_forms(html):
    """Formulários de arquivo de uma página (POST indexAjax): [{action, campos}] na ordem da página."""
    html = re.sub(r'<!--[\s\S]*?-->', '', html)
    out = []
    for f in re.finditer(r'<form[^>]+action="([^"]*indexAjax[^"]+)"[^>]*>([\s\S]*?)</form>', html):
        campos = {H.unescape(n): H.unescape(v) for n, v in re.findall(r'<input[^>]+type="hidden"[^>]+name="([^"]+)"[^>]+value="([^"]*)"', f.group(2))}
        if campos.get('id') and campos.get('nome_tabela'):
            out.append({'action': href(f.group(1)), 'campos': campos})
    return out


# arquivo do site antigo (nome_tabela) -> tipo do documento no portal e rótulo
TABELAS = {'pdf_projeto': ('texto', 'íntegra'), 'pdf_autografo': ('autografo', 'autógrafo'), 'pdf_parecer': ('parecer', 'parecer'),
           'pdf_lei': ('lei', 'lei'), 'pdf_emenda': ('outro', 'emenda'), 'pdf_veto': ('outro', 'veto'), 'pdf_substitutivo': ('outro', 'substitutivo')}


def anexar_form(o, pid, rot, form, base, quem):
    """Anexa um arquivo do site antigo (marcado pela tabela e id de lá, para não repetir). Devolve True se anexou."""
    b = o['banco']
    tab, aid = form['campos'].get('nome_tabela', ''), form['campos'].get('id', '')
    tipo, nome = TABELAS.get(tab, ('outro', tab.replace('pdf_', '').replace('_', ' ') or 'anexo'))
    marca = f'[site antigo {tab} {aid}]'
    if db.um(b, 'SELECT 1 x FROM documentos WHERE proposicao_id=%s AND origem_ref=%s', (pid, marca)):
        return False
    if tab == 'pdf_projeto' and db.um(b, "SELECT 1 x FROM documentos WHERE proposicao_id=%s AND tipo='texto'", (pid,)):
        return False
    m = re.search(r'(\d+)-(\d{4})', form['campos'].get('nome_arquivo', ''))
    num = f' nº {int(m.group(1))}/{m.group(2)}' if (m and tab != 'pdf_projeto') else ''
    dados = baixar_pdf(base, form)
    pasta = Path(config.DADOS_DIR) / o['slug'] / 'docs'
    pasta.mkdir(parents=True, exist_ok=True)
    arq = f'{secrets.token_hex(16)}.pdf'
    (pasta / arq).write_bytes(dados)
    # 15/12/2026: sem dizer de onde veio (a marca fica em origem_ref, que não aparece para o público)
    db.exe(b, "INSERT INTO documentos (arquivo, tipo, titulo, descricao, bytes, enviado_por, proposicao_id, origem_ref) VALUES (%s,%s,%s,'',%s,%s,%s,%s)",
           (arq, tipo, f'{rot} — {nome}{num}'[:200], len(dados), quem, pid, marca))
    return True


def ementa_confere(a, b):
    """As duas ementas são do mesmo documento? (vazias contam como sim)"""
    import difflib
    n = lambda x: re.sub(r'[^a-z0-9]', '', sem_acento(x))
    a, b = n(a), n(b)
    if not a or not b or a[:40] == b[:40]:
        return True
    return difflib.SequenceMatcher(None, a[:300], b[:300]).ratio() >= 0.6


def _proposicao(o, d, quem):
    """Proposição do documento (cria se não existir); devolve (id, criada?)."""
    from . import legislativo as L
    b = o['banco']
    tipo = tipo_portal(d['tipo'])
    if not tipo:
        raise ValueError(f"tipo de documento desconhecido: {d['tipo']}")
    p = db.um(b, 'SELECT id, ementa FROM proposicoes WHERE tipo=%s AND numero=%s AND ano=%s', (tipo, d['numero'], d['ano']))
    if p:
        if not ementa_confere(p['ementa'], d.get('ementa')):
            # ex.: "Projeto de Lei do Executivo nº 5" e "Projeto de Lei nº 5" (de vereador) viram o mesmo tipo no portal
            raise ValueError(f"{tipo} nº {d['numero']}/{d['ano']} já existe no portal com outra ementa")
        return p['id'], False
    pid = db.exe(b, "INSERT INTO proposicoes (tipo, numero, ano, autor, ementa, situacao, apresentada, origem) VALUES (%s,%s,%s,'',%s,%s,%s,'portal_antigo') RETURNING id",
                 (tipo, d['numero'], d['ano'], (d['ementa'] or f"{tipo} nº {d['numero']}/{d['ano']}")[:2000], situacao_portal(d['situacao']), d['data']))['id']
    autores = [nome_autor(b, a) for a in re.split(r'[;,]| e ', d['autor'] or '') if a.strip()]
    if autores:
        L.definir_autores(b, pid, autores)
    return pid, True


def nome_autor(b, a):
    """Nome do autor como está no portal: vereador cadastrado (ignorando acentos e maiúsculas), Poder Executivo, ou o nome."""
    a = re.sub(r'\s+', ' ', a).strip()
    n = sem_acento(a)
    if n.startswith('prefeit') or n.startswith('poder executivo') or n.startswith('executivo'):
        return 'Poder Executivo'
    if n.startswith('mesa'):
        return 'Mesa Diretora'
    for v in db.todos(b, 'SELECT nome, apelido FROM vereadores ORDER BY legislatura DESC'):
        if sem_acento(v['nome']) == n or (v.get('apelido') and sem_acento(v['apelido']) == n):
            return v['nome']
    return a.title() if a.isupper() else a


def _anexar(o, pid, d, base, quem):
    """Anexa o PDF do site antigo à proposição, se ela ainda não tem o texto. Devolve True se anexou."""
    b = o['banco']
    if not d.get('form') or db.um(b, "SELECT 1 x FROM documentos WHERE proposicao_id=%s AND tipo<>'ata' LIMIT 1", (pid,)):
        return False
    dados = baixar_pdf(base, d['form'])
    pasta = Path(config.DADOS_DIR) / o['slug'] / 'docs'
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f'{secrets.token_hex(16)}.pdf'
    (pasta / nome).write_bytes(dados)
    rot = f"{tipo_portal(d['tipo'])} nº {d['numero']}/{d['ano']}"
    db.exe(b, "INSERT INTO documentos (arquivo, tipo, titulo, descricao, bytes, enviado_por, proposicao_id) VALUES (%s,'texto',%s,'',%s,%s,%s)",
           (nome, f'{rot} — íntegra', len(dados), quem, pid))
    return True


def importar_sessao(o, sid, url, quem='importação'):
    """Lê a pauta de uma sessão do site antigo e grava os itens. Devolve (itens novos, PDFs anexados, falhas, última falha)."""
    from . import legislativo as L
    b = o['banco']
    html = get_html(url)
    novos = pdfs = falhas = 0; ult = ''
    for grupo, lurl in ler_grupos(html, url):
        try:
            docs = ler_documentos(get_html(lurl))
        except Exception as e:
            falhas += 1; ult = f'{grupo}: {e if isinstance(e, ValueError) else type(e).__name__}'; continue
        for d in docs:
            try:
                pid, _ = _proposicao(o, d, quem)
                if not db.um(b, 'SELECT 1 x FROM pauta_itens WHERE sessao_id=%s AND proposicao_id=%s', (sid, pid)):
                    ordem = db.um(b, 'SELECT coalesce(max(ordem), 0) + 1 n FROM pauta_itens WHERE sessao_id=%s', (sid,))['n']
                    p = db.um(b, 'SELECT tipo, numero, ano, ementa FROM proposicoes WHERE id=%s', (pid,))
                    db.exe(b, 'INSERT INTO pauta_itens (sessao_id, ordem, proposicao_id, descricao, fase) VALUES (%s,%s,%s,%s,%s)',
                           (sid, ordem, pid, f"{L.rotulo(p)} — {(p['ementa'] or '')[:200]}", grupo))
                    novos += 1
                try:
                    pdfs += 1 if _anexar(o, pid, d, lurl, quem) else 0
                except Exception as e:
                    falhas += 1; ult = f"PDF de {d['tipo']} {d['numero']}/{d['ano']}: {e if isinstance(e, ValueError) else type(e).__name__}"
            except Exception as e:
                falhas += 1; ult = f"{d.get('tipo')} {d.get('numero')}/{d.get('ano')}: {e if isinstance(e, ValueError) else type(e).__name__}"
    if novos:
        db.exe(b, 'UPDATE sessoes SET pauta_publicada=TRUE WHERE id=%s', (sid,))
    return novos, pdfs, falhas, ult[:300]


def casar(b, antigas):
    """Sessões do portal sem itens na pauta → sessão do site antigo (mesmo tipo e data; senão mesmo tipo, número e ano)."""
    por_data = {(a['tipo'], a['data']): a for a in antigas if a['data']}
    por_num = {(a['tipo'], a['numero'], a['ano']): a for a in antigas}
    out = []
    for s in db.todos(b, 'SELECT id, nome, tipo, numero, data FROM sessoes s WHERE NOT EXISTS (SELECT 1 FROM pauta_itens i WHERE i.sessao_id=s.id) ORDER BY data DESC, id DESC'):
        a = por_data.get((s['tipo'], s['data']))
        if not a:
            n = s['numero']
            if not n:
                m = re.search(r'(\d{1,3})\s*(?:ª|º|/)', s['nome'] or '')
                n = int(m.group(1)) if m else None
            a = por_num.get((s['tipo'], n, s['data'].year)) if n else None
        if a:
            out.append([s['id'], a['url']])
    return out


# ---------------- pedido no painel e passo do worker ----------------
def situacao(b):
    return db.cfg(b, CFG, {}) or {}


def _gravar(b, c):
    db.set_cfg(b, CFG, c)


def pedir(b, url, quem):
    from . import legis_arquivos as LA
    url = LA.validar_link((url or '').strip())
    if 'pag=' not in url:
        raise ValueError('informe o endereço da página "Pautas" do site antigo (o que aparece no navegador ao abrir Sessão → Pautas)')
    c = situacao(b)
    c.update(url=url, estado='pedido', pedido_em=datetime.now().isoformat(timespec='seconds'), por=(quem or '')[:120], fila=[],
             sessoes=0, itens=0, pdfs=0, falhas=0, ult_falha='', msg='na fila: começa em até 1 minuto')
    _gravar(b, c)


def _paginas(url):
    """Lê as páginas da lista de pautas (pg=1, 2, …) até não aparecer sessão nova."""
    todas, vistos = [], set()
    base = re.sub(r'([?&])pg=\d*', r'\1', url).rstrip('&')
    for pg in range(1, MAX_PAGINAS + 1):
        u = f'{base}&pg={pg}'
        novas = [a for a in ler_lista_sessoes(get_html(u), u) if a['id'] not in vistos]
        if not novas:
            break
        for a in novas:
            vistos.add(a['id'])
        todas += novas
    return todas


def avancar(o, segundos=40):
    b = o['banco']; fim = time.monotonic() + segundos
    c = situacao(b)
    if c.get('estado') == 'pedido':
        try:
            antigas = _paginas(c['url'])
        except Exception as e:
            c.update(estado='erro', msg=f"não deu para ler a lista de pautas: {e if isinstance(e, ValueError) else type(e).__name__}")
            _gravar(b, c); return
        if not antigas:
            c.update(estado='erro', msg='a página não tem a lista de sessões esperada (confira o endereço da página "Pautas")')
            _gravar(b, c); return
        c['fila'] = casar(b, antigas)
        c.update(estado='rodando', total=len(c['fila']), msg=f"{len(antigas)} sessões no site antigo; {len(c['fila'])} do portal para completar")
        _gravar(b, c)
    while c.get('estado') == 'rodando' and c.get('fila') and time.monotonic() < fim:
        sid, url = c['fila'][0]
        try:
            n, p, f, ult = importar_sessao(o, sid, url, c.get('por') or 'importação')
            c['sessoes'] = c.get('sessoes', 0) + (1 if n else 0)
            c['itens'] = c.get('itens', 0) + n
            c['pdfs'] = c.get('pdfs', 0) + p
            c['falhas'] = c.get('falhas', 0) + f
            if ult:
                c['ult_falha'] = ult
        except Exception as e:
            c['falhas'] = c.get('falhas', 0) + 1
            c['ult_falha'] = f"sessão {sid}: {e if isinstance(e, ValueError) else type(e).__name__}"[:300]
        c['fila'] = c['fila'][1:]
        c['msg'] = f"lendo as pautas: faltam {len(c['fila'])} de {c.get('total', 0)} sessões"
        _gravar(b, c)
    if c.get('estado') == 'rodando' and not c.get('fila'):
        c.update(estado='ok', fim_em=datetime.now().isoformat(timespec='seconds'),
                 msg=f"concluída: {c.get('itens', 0)} documento(s) em {c.get('sessoes', 0)} sessão(ões), {c.get('pdfs', 0)} PDF(s) anexado(s)"
                     + (f"; {c['falhas']} falha(s)" if c.get('falhas') else ''))
        _gravar(b, c)


def tick(segundos=40):
    from . import orgaos
    fim = time.monotonic() + segundos
    for o in orgaos.todos():
        resta = fim - time.monotonic()
        if resta < 3:
            return
        if o['tipo'] != 'legislativo':
            continue
        try:
            if situacao(o['banco']).get('estado') in ('pedido', 'rodando'):
                avancar(o, resta)
        except Exception:
            import traceback; traceback.print_exc()


def grupos_da_pauta(itens):
    """Para a página da sessão: [(grupo, itens)] quando os itens vieram agrupados (Requerimentos, Indicações…); senão None."""
    if not itens or not all((it.get('fase') or '') in GRUPOS for it in itens):
        return None
    out = []
    for g in GRUPOS:
        xs = [it for it in itens if it['fase'] == g]
        if xs:
            out.append((g, xs))
    return out
