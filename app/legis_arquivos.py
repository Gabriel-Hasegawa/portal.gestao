"""Legislação: cadastro manual e repositório próprio dos documentos (04/12/2026).

Pedido do órgão: quando o Diário Oficial fica numa plataforma de terceiros, os atos não chegam sozinhos à Legislação; por
isso o painel cadastra ato por ato. E o documento de cada ato fica guardado NA VPS (DADOS_DIR/<órgão>/legislacao), com o
link do portal (/legislacao/arquivo/<32 hex>.<ext>); o endereço de onde veio (importação ou cadastro) fica só registrado
em `link_origem`.
O mesmo repositório guarda os editais das licitações cadastradas no painel (admin_licitacoes, 04/12/2026).

Download de endereço externo (importação ou link informado no cadastro):
- só https, só nome (sem IP, sem usuário/senha, sem porta especial) e só endereço público da internet, conferido em cada
  redirecionamento (até 5);
- limite de tamanho; tipo conferido pelo conteúdo (PDF, DOCX, ODT, PNG, JPG ou WEBP);
- 30/12/2026: os documentos de LICITAÇÃO aceitam também planilhas (XLSX, ODS), os formatos antigos do Office (DOC, XLS) e
  ZIP (projetos, planilhas orçamentárias): `extras=EXTRAS_LICITACAO`. Conferido pelo conteúdo; recusa Office com macro
  (vbaProject / _VBA_PROJECT / Macros) e ZIP com executável dentro; esses formatos são sempre entregues para baixar.
- roda no worker, aos poucos (a cada minuto, por até 30 s), e pelo botão "Baixar agora" do painel; até 3 tentativas.
"""
import re, secrets, time
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import httpx
from . import config, db

LIMITE = 40 * 1024 * 1024
TIPOS = {'pdf': 'application/pdf', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         'odt': 'application/vnd.oasis.opendocument.text', 'png': 'image/png', 'jpg': 'image/jpeg', 'webp': 'image/webp'}
BASE = tuple(TIPOS)  # o que todo cadastro aceita
TIPOS.update({'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'ods': 'application/vnd.oasis.opendocument.spreadsheet',
              'doc': 'application/msword', 'xls': 'application/vnd.ms-excel', 'zip': 'application/zip'})
ROTULO = {'pdf': 'PDF', 'docx': 'Word (DOCX)', 'odt': 'ODT', 'png': 'imagem', 'jpg': 'imagem', 'webp': 'imagem',
          'xlsx': 'planilha (XLSX)', 'ods': 'planilha (ODS)', 'doc': 'Word (DOC)', 'xls': 'planilha (XLS)', 'zip': 'arquivo compactado (ZIP)'}
ACEITOS = 'PDF, DOCX, ODT, PNG, JPG ou WEBP'
EXTRAS_LICITACAO = ('xlsx', 'ods', 'doc', 'xls', 'zip')
ACEITOS_LICITACAO = 'PDF, DOCX, ODT, XLSX, ODS, DOC, XLS, ZIP, PNG, JPG ou WEBP'
SO_BAIXAR = {'doc', 'xls', 'xlsx', 'ods', 'zip'}  # nunca abrem no navegador
PERIGOSOS = re.compile(r'\.(exe|com|bat|cmd|scr|pif|msi|msp|vbs|vbe|js|jse|wsf|wsh|ps1|psm1|lnk|jar|hta|dll|reg|cpl|sh|apk|app|iso|img)$', re.I)
ARQ_OK = re.compile(r'^[0-9a-f]{32}\.(' + '|'.join(TIPOS) + r')$')
PREFIXO = '/legislacao/arquivo/'
TENTATIVAS = 3
TRANSPORTE = None   # nos testes: httpx.MockTransport
PUBLICO = None      # nos testes: função host -> bool

def pasta(o):
    p = Path(config.DADOS_DIR) / o['slug'] / 'legislacao'
    p.mkdir(parents=True, exist_ok=True)
    return p

def _nomes_ole(dados: bytes):
    """Nomes das entradas de um arquivo do Office antigo (formato OLE/CFB): só o diretório, sem abrir o conteúdo."""
    import struct
    ss = 1 << struct.unpack_from('<H', dados, 0x1E)[0]
    if ss not in (512, 4096):
        raise ValueError('arquivo do Office inválido')
    nfat, dir1 = struct.unpack_from('<I', dados, 0x2C)[0], struct.unpack_from('<I', dados, 0x30)[0]
    difat = list(struct.unpack_from('<109I', dados, 0x4C))[:min(nfat, 109)]
    sec = lambda n: dados[512 + n * ss: 512 + (n + 1) * ss] if ss == 512 else dados[(n + 1) * ss: (n + 2) * ss]
    fat = []
    for n in difat:
        fat += struct.unpack(f'<{ss // 4}I', sec(n).ljust(ss, b'\0'))
    nomes, n, vistos = [], dir1, set()
    while n < 0xFFFFFFFA and n not in vistos and len(vistos) < 4096:
        vistos.add(n); s = sec(n)
        for i in range(0, len(s) - 127, 128):
            t = struct.unpack_from('<H', s, i + 64)[0]
            if 2 <= t <= 64:
                nomes.append(s[i:i + t - 2].decode('utf-16-le', 'replace'))
        n = fat[n] if n < len(fat) else 0xFFFFFFFE
    return nomes

def _extra(dados: bytes, extras) -> str:
    """Planilhas, Office antigo e ZIP (só onde o cadastro aceita: `extras`). Devolve a extensão ou '' se não for desses."""
    import io, zipfile
    if dados[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        nomes = {x.lower() for x in _nomes_ole(dados)}
        if nomes & {'_vba_project', '_vba_project_cur', 'macros', 'vba'}:
            raise ValueError('documento com macro não é aceito: salve sem macro ou envie em PDF')
        ext = 'doc' if 'worddocument' in nomes else 'xls' if nomes & {'workbook', 'book'} else ''
        if ext in extras:
            return ext
        raise ValueError(f'formato não aceito: envie {ACEITOS_LICITACAO}')
    if dados[:4] != b'PK\x03\x04':
        return ''
    try:
        z = zipfile.ZipFile(io.BytesIO(dados)); nomes = z.namelist()
    except zipfile.BadZipFile:
        raise ValueError('arquivo compactado inválido')
    if any(n.lower().endswith('vbaproject.bin') or n.lower().startswith('basic/') or '/basic/' in n.lower() for n in nomes):
        raise ValueError('documento com macro não é aceito: salve sem macro ou envie em PDF')
    if 'word/document.xml' in nomes:
        return 'docx'
    if 'xl/workbook.xml' in nomes:
        return 'xlsx' if 'xlsx' in extras else ''
    if 'mimetype' in nomes:
        mt = z.read('mimetype').decode('ascii', 'ignore').strip()
        if mt == 'application/vnd.oasis.opendocument.text':
            return 'odt'
        if mt == 'application/vnd.oasis.opendocument.spreadsheet':
            return 'ods' if 'ods' in extras else ''
    if 'zip' not in extras:
        return ''
    ruins = [n for n in nomes if PERIGOSOS.search(n.rstrip('/'))]
    if ruins:
        raise ValueError(f'o ZIP tem programa executável dentro ({ruins[0].rsplit("/", 1)[-1][:60]}): não é aceito')
    return 'zip'

def detectar(dados: bytes, extras=()) -> str:
    if not dados:
        raise ValueError('o arquivo está vazio')
    if len(dados) > LIMITE:
        raise ValueError(f'arquivo maior que {LIMITE // 1048576} MB')
    if dados.startswith(b'%PDF-'):
        return 'pdf'
    if extras:
        ext = _extra(dados, extras)
        if ext:
            return ext
    from . import anexos as AX
    if len(dados) > AX.LIMITE:
        raise ValueError(f'só PDF pode passar de {AX.LIMITE // 1048576} MB')
    try:
        ext = AX.detectar(dados)
    except ValueError:
        if extras:
            raise ValueError(f'formato não aceito: envie {ACEITOS_LICITACAO}')
        raise
    if ext not in BASE + tuple(extras):
        raise ValueError(f'formato não aceito: envie {ACEITOS_LICITACAO if extras else ACEITOS}')
    return ext

def guardar(o, dados: bytes, extras=()):
    """Grava no repositório; devolve (url local, tamanho). `extras`: formatos a mais que o cadastro aceita (licitações)."""
    ext = detectar(dados, extras)
    nome = f'{secrets.token_hex(16)}.{ext}'
    (pasta(o) / nome).write_bytes(dados)
    return PREFIXO + nome, len(dados)

def local(url) -> bool:
    return bool(url) and url.startswith(PREFIXO) and bool(ARQ_OK.match(url[len(PREFIXO):]))

def apagar(o, url):
    if local(url):
        (pasta(o) / url[len(PREFIXO):]).unlink(missing_ok=True)

def caminho(o, nome):
    if not ARQ_OK.match(nome or ''):
        return None
    f = pasta(o) / nome
    return f if f.is_file() else None

def tamanho_txt(n):
    if not n:
        return ''
    return f'{n / 1048576:.1f} MB'.replace('.', ',') if n >= 1048576 else f'{max(1, n // 1024)} KB'

def ext_de(url):
    m = re.search(r'\.([a-z0-9]{2,5})$', url or '')
    return m.group(1) if m else ''

# ---------- download seguro ----------
def _publico(host):
    if PUBLICO:
        return PUBLICO(host)
    from .portal_antigo import publico
    return publico(host)

def validar_link(url: str) -> str:
    url = (url or '').strip()
    p = urlsplit(url)
    host = (p.hostname or '').lower()
    if p.scheme != 'https' or not host or p.username or p.password or p.port not in (None, 443):
        raise ValueError('o link deve começar com https:// (sem porta, usuário ou senha)')
    if re.fullmatch(r'[\d.]+|\[?[0-9a-f:]+\]?', host):
        raise ValueError('use o endereço pelo nome, não por número IP')
    return url

def baixar(url: str) -> bytes:
    url = validar_link(url)
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False, transport=TRANSPORTE,
                      headers={'User-Agent': config.USER_AGENT + ' (acervo de legislacao do proprio orgao)'}) as c:
        for _ in range(6):
            p = urlsplit(url)
            host = (p.hostname or '').lower()
            if p.scheme != 'https' or p.port not in (None, 443):
                raise ValueError('redirecionado para endereço que não é https')
            if not _publico(host):
                raise ValueError('endereço que não é da internet pública')
            with c.stream('GET', url) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location'):
                    url = urljoin(url, r.headers['location'])
                    continue
                if r.status_code != 200:
                    raise ValueError(f'o site respondeu HTTP {r.status_code}')
                n = r.headers.get('content-length')
                if n and n.isdigit() and int(n) > LIMITE:
                    raise ValueError(f'arquivo maior que {LIMITE // 1048576} MB')
                buf = bytearray()
                for parte in r.iter_bytes():
                    buf += parte
                    if len(buf) > LIMITE:
                        raise ValueError(f'arquivo maior que {LIMITE // 1048576} MB')
                html = 'html' in r.headers.get('content-type', '').lower() or bytes(buf[:200]).lstrip().startswith(b'<')
            if html and not bytes(buf[:8]).startswith(b'%PDF-'):
                # portais antigos (ex.: /portal/download/legislacao/<código>/) respondem uma página que redireciona por
                # <meta http-equiv="refresh"> ou por script para o arquivo de verdade: segue esse endereço (04/12/2026)
                destino = redirecionamento_html(bytes(buf[:300000]))
                if not destino:
                    raise ValueError('o link abre uma página do site, não o documento')
                url = urljoin(url, destino)
                continue
            return bytes(buf)
    raise ValueError('redirecionamentos demais')

_META = re.compile(r'''<meta[^>]+http-equiv\s*=\s*["']?refresh["']?[^>]*content\s*=\s*["']?\s*\d*\s*[;,]?\s*url\s*=\s*['"]?([^"'>\s]+)''', re.I)
_META2 = re.compile(r'''<meta[^>]+content\s*=\s*["']?\s*\d*\s*[;,]\s*url\s*=\s*['"]?([^"'>\s]+)[^>]*http-equiv\s*=\s*["']?refresh''', re.I)
_JS = re.compile(r'''(?:window\.|document\.)?location(?:\.href)?\s*(?:=|\.replace\(|\.assign\()\s*["']([^"']+)["']''', re.I)

def redirecionamento_html(dados: bytes) -> str:
    """Endereço de destino de uma página de redirecionamento (meta refresh ou location em script); '' se não houver."""
    import html as H
    t = dados.decode('utf-8', 'replace')
    for rx in (_META, _META2, _JS):
        m = rx.search(t)
        if m:
            return H.unescape(m.group(1)).strip()
    return ''

def marcar_externos(banco):
    """Põe na fila de download todo ato (importado ou cadastrado) cujo documento ainda é um link externo."""
    r = db.exe(banco, """WITH u AS (UPDATE legislacao SET baixar=TRUE, baixar_erro='', baixar_tentativas=0
                            WHERE origem IN ('importado','cadastro') AND pdf_url LIKE 'https://%%' AND NOT baixar RETURNING 1) SELECT count(*) n FROM u""")
    return r['n'] if r else 0

def pendentes(banco):
    return db.um(banco, 'SELECT count(*) n FROM legislacao WHERE baixar')['n']

def processar(o, segundos=30):
    """Baixa os documentos da fila por até `segundos`. Devolve (baixados, falhas)."""
    b = o['banco']; fim = time.monotonic() + segundos; ok = falhas = 0
    while time.monotonic() < fim:
        x = db.um(b, 'SELECT id, pdf_url, baixar_tentativas FROM legislacao WHERE baixar ORDER BY baixar_tentativas, id LIMIT 1')
        if not x:
            break
        try:
            if not x['pdf_url'].startswith('https://'):
                db.exe(b, "UPDATE legislacao SET baixar=FALSE WHERE id=%s", (x['id'],))
                continue
            url, tam = guardar(o, baixar(x['pdf_url']))
            db.exe(b, """UPDATE legislacao SET link_origem=pdf_url, pdf_url=%s, arquivo_tamanho=%s, baixar=FALSE, baixar_erro='', atualizado_em=now()
                         WHERE id=%s""", (url, tam, x['id']))
            ok += 1
        except Exception as e:
            t = x['baixar_tentativas'] + 1
            msg = str(e) if isinstance(e, ValueError) else f'falha de conexão ({type(e).__name__})'
            db.exe(b, 'UPDATE legislacao SET baixar_tentativas=%s, baixar=%s, baixar_erro=%s WHERE id=%s', (t, t < TENTATIVAS, msg[:200], x['id']))
            falhas += 1
    return ok, falhas

def tick(segundos=30):
    """Worker: a cada minuto, avança a fila de downloads dos órgãos desta instalação."""
    from . import orgaos
    fim = time.monotonic() + segundos
    for o in orgaos.todos():
        resta = fim - time.monotonic()
        if resta < 3:
            return
        try:
            if db.um(o['banco'], 'SELECT 1 FROM legislacao WHERE baixar LIMIT 1'):
                processar(o, resta)
        except Exception:
            import traceback; traceback.print_exc()
