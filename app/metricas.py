"""Métricas de acesso do portal (05/12/2026): quantas vezes cada página e cada seção do portal foram abertas, por dia.

Contagem própria, sem ferramenta de terceiros, sem cookie e sem guardar IP (LGPD):
  - portal_acessos (dia, seção, caminho, n): só GET com resposta 200, sem a query string; robôs de busca ficam de fora.
  - portal_visitantes (dia, chave): a chave é um hash de IP + navegador + dia com o SECRET_KEY, que muda todo dia e não
    volta ao IP. Serve só para estimar visitantes únicos por dia.
  - Os acessos ficam num buffer na memória e vão para o banco a cada INTERVALO segundos (ou LOTE caminhos), numa thread,
    para não atrasar a página. Uma reinicialização pode perder os últimos segundos de contagem.
  - Guarda RETENCAO_DIAS dias."""
import hashlib, re, threading, time
from collections import Counter
from datetime import timedelta
from . import config, db

INTERVALO, LOTE, RETENCAO_DIAS = 30, 300, 400
ROBOS = re.compile(r'bot|crawl|spider|slurp|monitor|uptime|curl|wget|python|httpx|go-http|java/|headless|lighthouse|preview|facebookexternalhit|whatsapp', re.I)
FORA = ('/static/', '/api/', '/_em_preparacao', '/midia/', '/painel/api/', '/favicon', '/robots.txt', '/sitemap', '/saude', '/.well-known/')

# (primeiro trecho do caminho, seção). A ordem importa só para os prefixos com mais de um trecho, que vêm antes.
SECOES = [
    ('transparencia/licitacoes', 'Licitações'), ('transparencia/contratos', 'Contratos'),
    ('', 'Página inicial'), ('noticias', 'Notícias'), ('conteudo', 'Notícias'), ('comunicados', 'Comunicados e editais'),
    ('legislacao', 'Legislação'), ('diario', 'Diário Oficial'), ('licitacao', 'Licitações'), ('contrato', 'Contratos'),
    ('transparencia', 'Transparência'), ('painel', 'Painel de indicadores'),
    ('servicos', 'Serviços'), ('carta-de-servicos', 'Serviços'), ('e-sic', 'e-SIC'), ('acesso', 'e-SIC'), ('ouvidoria', 'Ouvidoria'),
    ('fale-conosco', 'Fale conosco'), ('estrutura', 'Estrutura e governo'), ('governo', 'Estrutura e governo'),
    ('fotos', 'Fotos e vídeos'), ('videos', 'Fotos e vídeos'), ('cameras', 'Câmeras ao vivo'), ('cameras-ao-vivo', 'Câmeras ao vivo'),
    ('transmissoes', 'Transmissões'), ('conheca', 'Conheça a cidade'), ('agenda', 'Agenda'), ('busca', 'Busca'),
    ('perguntas-frequentes', 'Perguntas frequentes'),
    ('sessoes', 'Legislativo'), ('proposicoes', 'Legislativo'), ('vereadores', 'Legislativo'), ('vereador', 'Legislativo'),
    ('comissoes', 'Legislativo'), ('emendas', 'Legislativo'), ('contas', 'Legislativo'),
    ('anexo', 'Documentos baixados'), ('documento', 'Documentos baixados'),
    ('mapa-do-site', 'Institucional'), ('acessibilidade', 'Institucional'), ('privacidade', 'Institucional'), ('links-uteis', 'Institucional'),
    ('selos', 'Institucional'), ('tempo', 'Institucional'),
]
_MAPA = {k: v for k, v in SECOES}


def secao(caminho):
    """Seção do portal a que o caminho (já sem /_p) pertence."""
    c = caminho.strip('/')
    if c.endswith(('.csv', '.json', '.xml')) or c.startswith('dados-abertos'):
        return 'Dados abertos'
    if c.startswith('legislacao/arquivo/') or '/anexo' in '/' + c or c.startswith('documento/'):
        return 'Documentos baixados'
    partes = c.split('/')
    if len(partes) > 1 and '/'.join(partes[:2]) in _MAPA:
        return _MAPA['/'.join(partes[:2])]
    return _MAPA.get(partes[0], 'Outras páginas')


_trava = threading.Lock()
_acessos, _visitantes = Counter(), set()
_ultimo = [time.monotonic()]
_limpeza = {}


def _chave(ip, agente, dia):
    return hashlib.sha256(f'visita|{config.SECRET_KEY}|{dia}|{ip}|{agente}'.encode()).hexdigest()[:20]


def registrar(banco, caminho, ip, agente):
    """Conta um acesso (chamado pelo middleware depois da resposta). Não levanta erro: métrica nunca derruba página."""
    try:
        if not banco or ROBOS.search(agente or '') or not agente:
            return
        caminho = '/' + caminho.strip('/')
        if caminho.startswith(FORA) or len(caminho) > 200:
            return
        dia = config.hoje()
        with _trava:
            _acessos[(banco, dia, secao(caminho), caminho)] += 1
            _visitantes.add((banco, dia, _chave(ip, agente, dia)))
            cheio = len(_acessos) >= LOTE or time.monotonic() - _ultimo[0] >= INTERVALO
        if cheio:
            threading.Thread(target=descarregar, daemon=True).start()
    except Exception:
        pass


def descarregar():
    """Grava o buffer no banco (soma às contagens do dia)."""
    with _trava:
        if not _acessos and not _visitantes:
            return
        acessos, visitantes = dict(_acessos), set(_visitantes)
        _acessos.clear(); _visitantes.clear(); _ultimo[0] = time.monotonic()
    for (b, dia, sec, cam), n in acessos.items():
        try:
            db.exe(b, 'INSERT INTO portal_acessos (dia, secao, caminho, n) VALUES (%s,%s,%s,%s) ON CONFLICT (dia, secao, caminho) DO UPDATE SET n=portal_acessos.n+EXCLUDED.n',
                   (dia, sec, cam, n))
        except Exception:
            pass
    for b, dia, ch in visitantes:
        try:
            db.exe(b, 'INSERT INTO portal_visitantes (dia, chave) VALUES (%s,%s) ON CONFLICT DO NOTHING', (dia, ch))
        except Exception:
            pass
    hoje = config.hoje()
    for b in {k[0] for k in acessos}:
        if _limpeza.get(b) != hoje:
            _limpeza[b] = hoje
            try:
                corte = hoje - timedelta(days=RETENCAO_DIAS)
                db.exe(b, 'DELETE FROM portal_acessos WHERE dia < %s', (corte,))
                db.exe(b, 'DELETE FROM portal_visitantes WHERE dia < %s', (corte,))
            except Exception:
                pass


class Metricas:
    """Middleware (o mais interno): vê o caminho já em /_p/… e o órgão do domínio; conta depois de a resposta sair."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope.get('method') != 'GET' or not scope['path'].startswith('/_p/'):
            return await self.app(scope, receive, send)
        st = {'status': 0}
        async def enviar(msg):
            if msg['type'] == 'http.response.start':
                st['status'] = msg['status']
            await send(msg)
            if msg['type'] == 'http.response.body' and not msg.get('more_body') and st['status'] == 200:
                o = (scope.get('state') or {}).get('orgao') or {}
                h = {k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope.get('headers', [])}
                ip = h.get('cf-connecting-ip') or h.get('x-real-ip') or (h.get('x-forwarded-for') or '').split(',')[-1].strip() or (scope.get('client') or ('',))[0]
                registrar(o.get('banco'), scope['path'][3:], ip, h.get('user-agent', ''))
        return await self.app(scope, receive, enviar)


# ---------- relatório (tela do painel) ----------
PERIODOS = {'7': ('7 dias', 7), '30': ('30 dias', 30), '90': ('90 dias', 90), '365': ('12 meses', 365)}


def _titulos(b, caminhos):
    """Título legível das páginas mais vistas (notícia, comunicado, ato, licitação, contrato); sem título, o caminho."""
    t = {}
    consultas = [(r'^/conteudo/(\d+)', 'SELECT id, titulo t FROM conteudos WHERE id = ANY(%s)'),
                 (r'^/comunicados/(\d+)', 'SELECT id, titulo t FROM comunicados WHERE id = ANY(%s)'),
                 (r'^/legislacao/(\d+)', "SELECT id, tipo || CASE WHEN numero <> '' THEN ' nº ' || numero ELSE '' END || coalesce('/' || ano, '') || ' — ' || left(ementa, 90) t FROM legislacao WHERE id = ANY(%s)"),
                 (r'^/licitacao/(\d+)', "SELECT id, coalesce(modalidade, 'Licitação') || ' ' || numero || ' — ' || left(objeto, 90) t FROM licitacoes WHERE id = ANY(%s)"),
                 (r'^/contrato/(\d+)', "SELECT id, 'Contrato ' || numero || ' — ' || left(objeto, 90) t FROM contratos WHERE id = ANY(%s)")]
    for rx, sql in consultas:
        ids = {int(m.group(1)): c for c in caminhos for m in [re.match(rx, c)] if m}
        if not ids:
            continue
        try:
            for r in db.todos(b, sql, (list(ids),)):
                t[ids[r['id']]] = r['t']
        except Exception:
            pass
    fixos = {'/': 'Página inicial', '/noticias': 'Notícias (lista)', '/comunicados': 'Comunicados (lista)', '/legislacao': 'Legislação (busca)',
             '/transparencia': 'Portal da Transparência', '/servicos': 'Serviços', '/e-sic': 'e-SIC', '/ouvidoria': 'Ouvidoria',
             '/diario': 'Diário Oficial', '/painel': 'Painel de indicadores', '/estrutura': 'Estrutura organizacional', '/busca': 'Busca',
             '/transparencia/licitacoes': 'Licitações (lista)', '/transparencia/contratos': 'Contratos (lista)', '/fale-conosco': 'Fale conosco',
             '/conheca': 'Conheça a cidade', '/governo': 'Governo', '/carta-de-servicos': 'Carta de Serviços', '/mapa-do-site': 'Mapa do site'}
    for c in caminhos:
        t.setdefault(c, fixos.get(c, ''))
    return t


def relatorio(b, dias, secao_sel=''):
    hoje = config.hoje()
    ini = hoje - timedelta(days=dias - 1)
    descarregar()
    tot = db.um(b, 'SELECT coalesce(sum(n), 0) n FROM portal_acessos WHERE dia BETWEEN %s AND %s', (ini, hoje))['n']
    vis = db.um(b, 'SELECT count(*) n FROM portal_visitantes WHERE dia BETWEEN %s AND %s', (ini, hoje))['n']
    docs = db.um(b, "SELECT coalesce(sum(n), 0) n FROM portal_acessos WHERE secao='Documentos baixados' AND dia BETWEEN %s AND %s", (ini, hoje))['n']
    inicio = db.um(b, 'SELECT min(dia) d FROM portal_acessos')['d']
    por_dia = {r['dia']: r for r in db.todos(b, """SELECT a.dia, a.n, coalesce(v.n, 0) v FROM (SELECT dia, sum(n) n FROM portal_acessos WHERE dia BETWEEN %s AND %s GROUP BY dia) a
                                                 LEFT JOIN (SELECT dia, count(*) n FROM portal_visitantes WHERE dia BETWEEN %s AND %s GROUP BY dia) v ON v.dia=a.dia""", (ini, hoje, ini, hoje))}
    if dias > 90:  # por mês
        meses = {}
        for i in range(dias):
            d = ini + timedelta(days=i); k = d.strftime('%m/%Y')
            m = meses.setdefault(k, {'rotulo': k, 'n': 0, 'v': 0})
            if d in por_dia:
                m['n'] += por_dia[d]['n']; m['v'] += por_dia[d]['v']
        serie = list(meses.values())
    else:
        serie = [{'rotulo': (ini + timedelta(days=i)).strftime('%d/%m'), 'n': (por_dia.get(ini + timedelta(days=i)) or {}).get('n', 0),
                  'v': (por_dia.get(ini + timedelta(days=i)) or {}).get('v', 0)} for i in range(dias)]
    pico = max(serie, key=lambda s: s['n']) if serie and tot else None
    secoes = db.todos(b, 'SELECT secao, sum(n) n, count(DISTINCT caminho) paginas FROM portal_acessos WHERE dia BETWEEN %s AND %s GROUP BY secao ORDER BY n DESC', (ini, hoje))
    w, p = 'dia BETWEEN %s AND %s', [ini, hoje]
    if secao_sel:
        w += ' AND secao=%s'; p.append(secao_sel)
    paginas = db.todos(b, f'SELECT caminho, secao, sum(n) n FROM portal_acessos WHERE {w} GROUP BY caminho, secao ORDER BY n DESC, caminho LIMIT 25', p)
    tit = _titulos(b, [x['caminho'] for x in paginas])
    for x in paginas:
        x['titulo'] = tit.get(x['caminho'], '')
    return dict(total=tot, visitantes=vis, documentos=docs, media=round(tot / dias) if dias else 0, pico=pico, serie=serie,
                maior=max([s['n'] for s in serie] + [1]), secoes=secoes, maior_secao=max([s['n'] for s in secoes] + [1]),
                paginas=paginas, ini=ini, fim=hoje, inicio=inicio, mensal=dias > 90)
