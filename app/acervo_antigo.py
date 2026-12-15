"""Anexos dos projetos e proposições trazidos do site antigo da Câmara (sistema Webline): 15/12/2026.

As proposições importadas antes ficaram só com o registro, sem o PDF. No site antigo, cada tipo tem uma lista por ano
(Indicações, Moções e Requerimentos; Projetos tramitados e em tramitação, por tipo de projeto), com o PDF de cada documento.
O pedido é feito no painel (Proposições → "Trazer os anexos do site antigo", com o endereço da página inicial do site
antigo). O worker descobre as listas, lê página por página e, para cada documento:
- se a proposição existe no portal sem PDF (e a ementa confere), anexa o PDF;
- se não existe, cria a proposição com os dados do site antigo e anexa o PDF (como na importação das pautas).
Proposições que já têm PDF não são tocadas."""
import html as H, re, time
from datetime import datetime
from urllib.parse import urljoin
from . import db
from . import pautas_antigas as PA

CFG = 'acervo_antigo'
MAX_PAGINAS = 300          # por lista de ano (10 documentos por página)
_RAIZ = re.compile(r'^(indica|moc|requeriment|projetos tramitados|projetos em tramitacao)')


def _links(html, base):
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]{0,200}?)</a>', html):
        yield urljoin(base, PA.href(m.group(1))), PA.sem_acento(PA._texto(m.group(2)))


def descobrir(url):
    """Página inicial do site antigo → listas por ano a percorrer (sem o pg)."""
    home = PA.get_html(url)
    raizes, tipos = [], []
    for u, t in _links(home, url):
        if not _RAIZ.match(t) or u in raizes:
            continue
        raizes.append(u)
    listas = []
    vistos = set()
    def add(u):
        u = re.sub(r'([?&])pg=\d*', r'\1', u).rstrip('&')
        if u not in vistos:
            vistos.add(u); listas.append(u)
    fila = list(raizes)
    lidas = set()
    while fila:
        u = fila.pop(0)
        if u in lidas or len(lidas) > 120:
            continue
        lidas.add(u)
        h = PA.get_html(u)
        anos = [x for x, t in _links(h, u) if re.search(r'[?&]ano=\d{4}', x) and re.fullmatch(r'\d{4}', t)]
        tipos = [x for x, t in _links(h, u) if 'view=getTPT' in x and not re.search(r'[?&]ano=\d', x) and 'contas' not in t and 'tribunal' not in t]
        for x in tipos:
            if x not in lidas:
                fila.append(x)
        for x in anos:
            add(x)
    return listas


def _chave(d):
    return f"{PA.sem_acento(d['tipo'])}|{d['numero']}|{d['ano']}"


def processar_documento(o, d, base, quem):
    """Devolve 'anexado', 'criado', 'tem' (já tinha PDF), 'sem_pdf', 'ignorado' (tipo fora do portal) ou levanta ValueError."""
    if not PA.tipo_portal(d['tipo']):
        return 'ignorado'
    pid, criada = PA._proposicao(o, d, quem)
    anexou = bool(d.get('form')) and PA._anexar(o, pid, d, base, quem)
    if d.get('detalhe'):
        # projetos: a página de detalhes tem o arquivo do projeto e os anexos (autógrafo, pareceres…); na lista
        # o "Arquivo" costuma vir vazio (15/12/2026)
        url = urljoin(base, d['detalhe'])
        rot = f"{PA.tipo_portal(d['tipo'])} nº {d['numero']}/{d['ano']}"
        for f in PA.ler_forms(PA.get_html(url)):
            anexou = PA.anexar_form(o, pid, rot, f, url, quem) or anexou
    if criada:
        return 'criado'
    return 'anexado' if anexou else ('tem' if d.get('form') or d.get('detalhe') else 'sem_pdf')


# ---------------- pedido no painel e passo do worker ----------------
def situacao(b):
    return db.cfg(b, CFG, {}) or {}


def pedir(b, url, quem):
    from . import legis_arquivos as LA
    url = LA.validar_link((url or '').strip())
    c = situacao(b)
    c.update(url=url, estado='pedido', pedido_em=datetime.now().isoformat(timespec='seconds'), por=(quem or '')[:120], fila=[], vistos=[],
             listas=0, paginas=0, anexados=0, criados=0, falhas=0, ult_falha='', msg='na fila: começa em até 1 minuto')
    db.set_cfg(b, CFG, c)


def avancar(o, segundos=40):
    b = o['banco']; fim = time.monotonic() + segundos
    c = situacao(b)
    if c.get('estado') == 'pedido':
        try:
            listas = descobrir(c['url'])
        except Exception as e:
            c.update(estado='erro', msg=f"não deu para ler o site antigo: {e if isinstance(e, ValueError) else type(e).__name__}")
            db.set_cfg(b, CFG, c); return
        if not listas:
            c.update(estado='erro', msg='não encontrei as listas de indicações, requerimentos e projetos (confira o endereço da página inicial do site antigo)')
            db.set_cfg(b, CFG, c); return
        c.update(estado='rodando', fila=[[u, 1] for u in listas], listas=len(listas), msg=f'{len(listas)} listas por ano encontradas no site antigo')
        db.set_cfg(b, CFG, c)
    vistos = set(c.get('vistos') or [])
    while c.get('estado') == 'rodando' and c.get('fila') and time.monotonic() < fim:
        u, pg = c['fila'][0]
        url = f'{u}&pg={pg}'
        try:
            docs = PA.ler_documentos(PA.get_html(url))
        except Exception as e:
            docs = None
            c['falhas'] = c.get('falhas', 0) + 1
            c['ult_falha'] = f"página {url[-60:]}: {e if isinstance(e, ValueError) else type(e).__name__}"[:300]
        novos = [d for d in (docs or []) if _chave(d) not in vistos]
        for d in novos:
            vistos.add(_chave(d))
            try:
                r = processar_documento(o, d, url, c.get('por') or 'importação')
                if r == 'anexado':
                    c['anexados'] = c.get('anexados', 0) + 1
                elif r == 'criado':
                    c['criados'] = c.get('criados', 0) + 1
            except Exception as e:
                c['falhas'] = c.get('falhas', 0) + 1
                c['ult_falha'] = f"{d.get('tipo')} {d.get('numero')}/{d.get('ano')}: {e if isinstance(e, ValueError) else type(e).__name__}"[:300]
        c['paginas'] = c.get('paginas', 0) + 1
        if novos and pg < MAX_PAGINAS:
            c['fila'][0] = [u, pg + 1]
        else:
            c['fila'] = c['fila'][1:]
        c['vistos'] = sorted(vistos)
        c['msg'] = f"lendo o site antigo: faltam {len(c['fila'])} de {c.get('listas', 0)} listas · {c.get('anexados', 0)} PDF(s) anexado(s), {c.get('criados', 0)} proposição(ões) criada(s)"
        db.set_cfg(b, CFG, c)
    if c.get('estado') == 'rodando' and not c.get('fila'):
        c.update(estado='ok', fim_em=datetime.now().isoformat(timespec='seconds'), vistos=[],
                 msg=f"concluída: {c.get('anexados', 0)} PDF(s) anexado(s) a proposições que estavam sem anexo e {c.get('criados', 0)} proposição(ões) criada(s), em {c.get('paginas', 0)} páginas"
                     + (f"; {c['falhas']} falha(s)" if c.get('falhas') else ''))
        db.set_cfg(b, CFG, c)


def tick(segundos=30):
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
