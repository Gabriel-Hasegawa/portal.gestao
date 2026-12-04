# Integrações simplificadas (04/12/2026): YouTube sem chave (feed público) e canal pelo endereço; token da Meta que se
# identifica sozinho (página, Instagram, validade); "Coletar agora" e pendências claras nas fontes sem parâmetros.
# Sem rede: YouTube e Meta simulados. Só contra banco de TESTE:  PYTHONPATH=. python tests/teste_integracoes_simples.py
import io, os, re, sys, time
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, credenciais as CR, consultas as CS
from app.coletores import redes as RS, youtube as YTM
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
from cryptography.fernet import Fernet

erros = []
def checa(cond, nome):
    if not cond:
        erros.append(nome)
def png():
    from PIL import Image
    b = io.BytesIO(); Image.new('RGB', (320, 180), (14, 77, 100)).save(b, 'PNG'); return b.getvalue()

PM = 'bd_pm_bora'
o = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
pm = TestClient(app, base_url='http://pmbora.localhost', headers={'x-forwarded-for': '203.0.113.20'})
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
config.CHAVE_CREDENCIAIS = Fernet.generate_key().decode()   # chave de TESTE
UC = 'UC' + 'b' * 22

# ---------- simulação de rede (YouTube e Meta) ----------
RSS_XML = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" '
           'xmlns="http://www.w3.org/2005/Atom"><title>Canal</title>'
           '<entry><yt:videoId>aqz-KE-bpKQ</yt:videoId><title>Sessão ordinária</title><published>2026-12-01T12:00:00+00:00</published></entry>'
           '<entry><yt:videoId>M7lc1UVf-VE</yt:videoId><title>Vacinação</title><published>2026-12-02T12:00:00+00:00</published></entry></feed>').encode()
PAGINA_CANAL = f'<html><head><link rel="canonical" href="https://www.youtube.com/channel/{UC}"></head></html>'
pedidos = []
class R:
    def __init__(s, url, params):
        s.url, s.p = url, params or {}; s.status_code = 200
        if '@naoexiste' in url:
            s.status_code = 404
    @property
    def content(s):
        return RSS_XML if 'feeds/videos.xml' in s.url else png()
    @property
    def text(s):
        return PAGINA_CANAL
    def json(s):
        if s.url.endswith('/posts'):
            return {'data': [{'message': 'Post da Prefeitura', 'permalink_url': 'https://www.facebook.com/p/1', 'created_time': '2026-12-03T10:00:00+0000', 'full_picture': 'https://scontent.xx.fbcdn.net/a.jpg'}]}
        return {'data': []}
class C:
    def __init__(s, *a, **k): s.k = k
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def get(s, url, params=None):
        pedidos.append((url, dict(params or {}), dict(s.k.get('cookies') or {}))); return R(url, params)
import httpx
o_cli = httpx.Client
httpx.Client = C
RS.httpx.Client = C

try:
    # ---------- 1) YouTube: ID do canal pelo endereço ----------
    checa(YTM.canal_id(UC) == UC, 'ID UC… passa direto')
    checa(YTM.canal_id(f'https://www.youtube.com/channel/{UC}') == UC and not pedidos, 'endereço /channel/UC… sem consultar a rede')
    checa(YTM.canal_id('https://www.youtube.com/@prefeitura') == UC, 'endereço @nome → ID lido da página do canal')
    checa(pedidos and pedidos[-1][2].get('SOCS') == 'CAI', 'pede a página com o cookie de consentimento (servidor na Europa)')
    for ruim, txt in (('https://exemplo.test/@x', 'informe o endereço do canal'), ('https://www.youtube.com/@naoexiste', 'não encontrou')):
        try:
            YTM.canal_id(ruim); checa(False, f'canal inválido aceito: {ruim}')
        except ValueError as e:
            checa(txt in str(e), f'mensagem do canal inválido ({ruim}): {e}')
    # tela única do YouTube (04/12/2026): o canal informado uma vez vai para Transmissões e para a linha de Redes sociais
    t = pm.get('/admin/youtube').text
    checa('1. Canal oficial' in t and 'não configurado' in t and 'YouTube Data API' in t, 'tela YouTube com canal e chave')
    h_ = pm.get('/admin/').text
    checa('/admin/redes-sociais' in h_ and '/admin/youtube' not in h_ and '/admin/facebook-instagram' not in h_ and '/admin/credenciais-api' not in h_, 'menu com um item só: Redes sociais')
    t_ = pm.get('/admin/redes-sociais').text
    checa(all(x in t_ for x in ('aba=facebook', 'aba=youtube', 'aba=outras', 'Token da Meta')), 'Redes sociais com abas Facebook e Instagram, YouTube e Outras redes')
    checa('aba=redes' not in pm.get('/admin/identidade?aba=dados').text, 'Dados do órgão sem a aba Redes sociais')
    r = pm.post('/admin/youtube', data={'csrf': tok(pm, '/admin/youtube'), 'acao': 'canal', 'canal_url': 'https://www.youtube.com/@prefeitura', 'canal': '', 'mostrar': '1'}, follow_redirects=True)
    checa(f'Canal salvo (ID {UC})' in r.text, f'canal salvo pela tela única: {r.status_code}')
    tr = db.cfg(PM, 'transmissao') or {}
    linha_yt = next((x for x in (db.cfg(PM, 'identidade') or {}).get('redes_v2', []) if x['tipo'] == 'youtube'), {})
    checa(tr.get('canal') == UC and tr.get('canal_url') == 'https://www.youtube.com/@prefeitura', f'replicado em Transmissões: {tr}')
    checa(linha_yt.get('conta') == UC and linha_yt.get('url') == 'https://www.youtube.com/@prefeitura', f'replicado em Redes sociais: {linha_yt}')
    t = pm.get('/admin/identidade?aba=redes').text  # endereço antigo leva à aba Outras redes
    checa('Outras redes (só o link no rodapé)' in t and 'value="youtube"' not in t and 'Já no rodapé, pelas outras abas' in t, 'aba Outras redes não edita o YouTube e diz que ele já está no rodapé')
    r = pm.post('/admin/identidade/redes', data={'csrf': tok(pm, '/admin/redes-sociais?aba=outras'), 'tipo': ['youtube'], 'url': ['https://www.youtube.com/@outro'], 'ordem': ['10'], 'conta': ['']}, follow_redirects=True)
    checa('configure em Administração → Redes sociais → YouTube' in r.text, 'YouTube recusado na aba Redes sociais')
    r = pm.post('/admin/identidade/redes', data={'csrf': tok(pm, '/admin/redes-sociais?aba=outras'), 'tipo': ['x'], 'url': ['https://x.com/prefeitura'], 'ordem': ['50'], 'conta': ['']}, follow_redirects=True)
    checa('Redes sociais salvas' in r.text and [x['tipo'] for x in (db.cfg(PM, 'identidade') or {})['redes_v2']] == ['youtube', 'x'], 'salvar a aba Redes mantém o YouTube')
    r = pm.post('/admin/youtube', data={'csrf': tok(pm, '/admin/youtube'), 'acao': 'canal', 'canal_url': 'https://www.youtube.com/@naoexiste', 'canal': UC, 'mostrar': '1'}, follow_redirects=True)
    checa('Canal não salvo' in r.text and (db.cfg(PM, 'transmissao') or {}).get('canal') == UC, 'endereço novo inexistente não troca o canal salvo')
    pm.post('/admin/youtube', data={'csrf': tok(pm, '/admin/youtube'), 'acao': 'canal', 'canal_url': 'https://www.youtube.com/@prefeitura', 'canal': UC})
    checa(not any(x['tipo'] == 'youtube' for x in (db.cfg(PM, 'identidade') or {})['redes_v2']) and (db.cfg(PM, 'transmissao') or {}).get('canal') == UC,
          'sem "mostrar": sai do rodapé, continua nas Transmissões')
    pm.post('/admin/youtube', data={'csrf': tok(pm, '/admin/youtube'), 'acao': 'canal', 'canal_url': 'https://www.youtube.com/@prefeitura', 'canal': UC, 'mostrar': '1'})
    ident = db.cfg(PM, 'identidade') or {}; ident['redes_v2'] = [x for x in ident['redes_v2'] if x['tipo'] != 'x']; db.set_cfg(PM, 'identidade', ident)
    r = pm.post('/admin/facebook-instagram', data={'csrf': tok(pm, '/admin/facebook-instagram'), 'acao': 'links', 'facebook': 'https://www.facebook.com/prefeitura', 'instagram': ''}, follow_redirects=True)
    checa('Endereços salvos' in r.text and any(x['tipo'] == 'facebook' for x in (db.cfg(PM, 'identidade') or {})['redes_v2']), 'endereço do Facebook pela tela única')
    r = pm.post('/admin/facebook-instagram', data={'csrf': tok(pm, '/admin/facebook-instagram'), 'acao': 'links', 'facebook': 'https://exemplo.test/x', 'instagram': ''}, follow_redirects=True)
    checa('Não salvo' in r.text, 'endereço de outra rede recusado')
    # Transmissões: canal pelo endereço (só se o módulo estiver disponível no banco de teste)
    tem_transm = pm.get("/admin/transmissoes?aba=canal").status_code == 200
    if not tem_transm:
        print("aviso: módulo Transmissões indisponível no banco de teste; parte do canal em Transmissões pulada")
    if tem_transm: r = pm.post("/admin/transmissoes", data={'csrf': tok(pm, '/admin/transmissoes?aba=canal'), 'acao': 'config', 'canal': '', 'canal_url': 'https://www.youtube.com/@prefeitura'}, follow_redirects=True)
    if tem_transm:
        t = db.cfg(PM, 'transmissao') or {}
    if tem_transm:
        checa(t.get('canal') == UC and t.get('canal_url') == 'https://www.youtube.com/@prefeitura', f'Transmissões: canal pelo endereço ({r.status_code}, {t})')
    if tem_transm: r = pm.post("/admin/transmissoes", data={'csrf': tok(pm, '/admin/transmissoes?aba=canal'), 'acao': 'config', 'canal': 'https://www.youtube.com/@naoexiste', 'canal_url': ''}, follow_redirects=True)
    if tem_transm:
        checa('Canal não salvo' in r.text and (db.cfg(PM, 'transmissao') or {}).get('canal') == UC, 'Transmissões: canal inexistente não troca o salvo')

    # ---------- 2) Meta: o token se identifica ----------
    o_mp0 = CR.meta_preparar
    CR.meta_preparar = lambda tk, a='', s='': ('pagina', None)  # token de página (a preparação é testada em 2b)
    checa(any('token da Meta' in x for x in RS.pendencias(o)), 'sem token: pendência do Facebook')
    INFO = {'pagina_id': '1122334455', 'pagina_nome': 'Prefeitura de Teste', 'instagram_id': '178414000111', 'instagram_usuario': 'prefeituradeteste',
            'expira': 0, 'dados_expiram': int(time.time()) + 5 * 86400, 'escopos': ['pages_show_list', 'pages_read_engagement', 'instagram_basic']}
    o_mc = CR.meta_conta
    def mc_usuario(tk): raise ValueError('este é um token de USUÁRIO (Fulano), não de página')
    CR.meta_conta = mc_usuario
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'salvar', 'chave': 'TESTE-usuario-xyz'}, follow_redirects=True)
    checa('Não gravado' in r.text and 'token de USUÁRIO' in r.text and CR.obter_orgao(PM, 'meta') is None, 'token de usuário recusado com explicação')
    CR.meta_conta = lambda tk: dict(INFO)
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'salvar', 'chave': 'TESTE-pagina-abc'}, follow_redirects=True)
    checa('Credencial cadastrada' in r.text and 'Prefeitura de Teste' in r.text and 'Confira se é a página do órgão' in r.text, 'cadastro diz de qual página é o token')
    checa((db.cfg(PM, 'meta_conta') or {}).get('pagina_id') == '1122334455', 'metadados do token guardados')
    t = pm.get('/admin/facebook-instagram').text
    checa('Prefeitura de Teste' in t and '@prefeituradeteste' in t and 'nunca' in t and 'vence em' in t, 'tela mostra página, Instagram, validade e alerta de vencimento')
    checa('TESTE-pagina-abc' not in t, 'tela não devolve o token')
    checa(dict(RS.contas(o)).get('facebook') == '1122334455', 'Facebook sem conta usa a página do token')
    def mc_falha(tk): raise httpx.ConnectError('sem rede')
    CR.meta_conta = mc_falha
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'salvar', 'chave': 'TESTE-pagina-abc'}, follow_redirects=True)
    checa('Credencial trocada' in r.text and 'não consegui falar com a Meta' in r.text, 'sem conexão com a Meta: grava e avisa')
    CR.meta_conta = lambda tk: dict(INFO)
    checa(RS.pendencias(o) == [], f'nada pendente nas redes: {RS.pendencias(o)}')

    # ---------- 2b) Facebook mais fácil: token direto do Explorador + escolha da página no portal ----------
    SEG = 'a' * 32
    class MR:
        def __init__(s, st, d): s.status_code, s.d = st, d
        def json(s): return s.d
    class FM:
        def __init__(s, *a, **k): pass
        def __enter__(s): return s
        def __exit__(s, *a): pass
        def get(s, url, params=None):
            p = params or {}; tk = p.get('access_token', '')
            if url.endswith('/me') and tk == 'PAG':
                return MR(200, {'id': '9', 'name': 'Página', 'category': 'Governo'})
            if url.endswith('/me'):
                return MR(400, {'error': {'code': 100}})
            if url.endswith('/oauth/access_token'):
                return MR(200, {'access_token': 'USRLONGO'}) if p.get('client_secret') == SEG and p.get('fb_exchange_token') == 'USR' else MR(400, {'error': {'code': 101}})
            if url.endswith('/debug_token'):
                return MR(200, {'data': {'expires_at': int(time.time()) + (3600 if p.get('input_token') == 'USR' else 60 * 86400)}})
            if url.endswith('/me/accounts') and tk == 'USRLONGO':
                return MR(200, {'data': [{'id': '111', 'name': 'Agulha e Pincel', 'access_token': 'TK-AGULHA'},
                                         {'id': '222', 'name': 'Prefeitura de Teste', 'access_token': 'TK-PREF', 'instagram_business_account': {'id': '5', 'username': 'prefteste'}}]})
            return MR(400, {'error': {'code': 1}})
    httpx.Client = FM
    try:
        checa(o_mp0('PAG') == ('pagina', None), 'token de página aceito como veio')
        for args, txt in ((('USR',), 'dura só cerca de 1 hora'), (('USR', '123456', 'b' * 32), 'recusou o ID ou a chave'),
                          (('USR', 'abc', SEG), 'só números'), (('USR', '123456', ''), 'juntos')):
            try:
                o_mp0(*args); checa(False, f'meta_preparar aceitou {args[1:]}')
            except ValueError as e:
                checa(txt in str(e), f'meta_preparar {args[1:]}: {e}')
        tipo, pags = o_mp0('USR', '123456', SEG)
        checa(tipo == 'paginas' and [x['nome'] for x in pags] == ['Agulha e Pincel', 'Prefeitura de Teste'] and pags[1]['token'] == 'TK-PREF' and pags[1]['instagram'] == 'prefteste',
              f'token do Explorador vira permanente e lista as páginas: {tipo} {pags}')
        checa(o_mp0('USRLONGO')[0] == 'paginas', 'token de usuário já estendido também lista as páginas')
    finally:
        httpx.Client = C
    o_mp = CR.meta_preparar
    CR.meta_preparar = lambda tk, a='', s='': ('paginas', [dict(x) for x in pags])
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'salvar', 'chave': 'USR', 'app_id': '123456', 'app_secret': SEG}, follow_redirects=True)
    checa('Encontrei 2 páginas' in r.text and 'Qual destas páginas' in r.text and 'Prefeitura de Teste' in r.text and 'TK-PREF' not in r.text, 'várias páginas: portal pede a escolha (sem mostrar tokens)')
    checa(SEG not in str(db.cfg(PM, 'meta_escolha')) and 'TK-PREF' not in str(db.cfg(PM, 'meta_escolha')), 'lista guardada cifrada e sem a chave secreta')
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'escolher', 'pagina_id': '222'}, follow_redirects=True)
    checa('Credencial' in r.text and 'Prefeitura de Teste' in r.text and CR.obter_orgao(PM, 'meta')[1] == 'TK-PREF', 'página escolhida: grava o token dela')
    checa(CR.escolha_pendente(PM) is None and 'Qual destas páginas' not in pm.get('/admin/facebook-instagram').text, 'escolha some depois de usada')
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'escolher', 'pagina_id': '222'}, follow_redirects=True)
    checa('expirou' in r.text, 'escolha repetida/expirada é recusada')
    CR.meta_preparar = lambda tk, a='', s='': ('paginas', [dict(pags[1])])
    r = pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'salvar', 'chave': 'USR', 'app_id': '123456', 'app_secret': SEG}, follow_redirects=True)
    checa('Credencial trocada' in r.text and CR.obter_orgao(PM, 'meta')[1] == 'TK-PREF', 'uma página só: grava direto')
    checa(not db.um(PM, 'SELECT 1 FROM auditoria WHERE acao LIKE %s OR acao LIKE %s', (f'%{SEG}%', '%TK-PREF%')), 'auditoria sem chave secreta nem token')
    CR.meta_preparar = o_mp

    # ---------- 3) Coletar agora e mensagens ----------
    u = '/admin/integracoes?fonte=redes'
    t = pm.get(u).text
    checa('value="coletar"' in t and 'Para esta integração funcionar' not in t, 'redes: botão Coletar agora liberado')
    pedidos.clear()
    r = pm.post('/admin/integracoes/redes', data={'csrf': tok(pm, u), 'volta': u, 'acao': 'coletar'}, follow_redirects=True)
    checa('A coleta começou agora' in r.text, 'Coletar agora inicia a coleta')
    feed = (db.cfg(PM, 'redes_feed') or {}).get('itens', [])
    checa(sorted(x['rede'] for x in feed) == ['facebook', 'youtube', 'youtube'] and all(x['img'].startswith('/midia/') for x in feed), f'feed com YouTube (sem chave) e Facebook: {feed}')
    rss = [p for p in pedidos if 'feeds/videos.xml' in p[0]]
    checa(rss and rss[0][1] == {'channel_id': UC} and not any('googleapis' in p[0] for p in pedidos), 'YouTube pelo feed público, sem chave nem API')
    checa(any(p[0].endswith('/1122334455/posts') for p in pedidos), 'Facebook consultado pela página do token')
    checa(db.um(db.LOCAL, "SELECT 1 FROM coletas WHERE orgao_slug='pm-bora' AND fonte='redes:youtube' AND ok"), 'coleta registrada em Última execução')
    h = pm.get('/').text
    checa('Sessão ordinária' in h and 'Post da Prefeitura' in h and 'i.ytimg.com' not in h and 'fbcdn' not in h, 'bloco "Nas redes" com miniaturas do próprio portal')
    # pendências: sem token, o botão fica travado e o teste explica
    pm.post('/admin/credenciais-api', data={'csrf': tok(pm, '/admin/credenciais-api'), 'fonte': 'meta', 'acao': 'apagar'})
    checa(not (db.cfg(PM, 'meta_conta') or {}).get('pagina_id'), 'apagar o token apaga os metadados')
    t = pm.get(u).text
    checa('Para esta integração funcionar, falta' in t and 'falta o token da Meta' in t, 'tela lista o que falta')
    r = pm.post('/admin/integracoes/redes', data={'csrf': tok(pm, u), 'volta': u, 'acao': 'coletar'}, follow_redirects=True)
    checa('A coleta começou agora' in r.text, 'sem token, o YouTube ainda é coletado (Facebook só avisado)')
    rel = CS.ensaiar(o, 'redes', {})
    checa(rel.get('requisicoes') and 'feeds/videos.xml' in rel['requisicoes'][0]['url'], 'teste das redes consulta o YouTube mesmo sem token')
    ident = db.cfg(PM, 'identidade') or {}; ident['redes_v2'] = [x for x in ident.get('redes_v2', []) if x['tipo'] == 'facebook']; db.set_cfg(PM, 'identidade', ident)
    r = pm.post('/admin/integracoes/redes', data={'csrf': tok(pm, u), 'volta': u, 'acao': 'coletar'}, follow_redirects=True)
    checa('Coleta não iniciada' in r.text, 'nada coletável: Coletar agora recusa com o motivo')
    t = pm.get('/admin/facebook-instagram').text
    checa('falta o token da Meta' in t and 'value="coletar" disabled>Atualizar publicações agora' in t, 'tela Facebook e Instagram lista o que falta')
    rel = CS.ensaiar(o, 'redes', {})
    checa('Falta:' in rel.get('aviso', '') and 'token da Meta' in rel['aviso'], f'teste sem requisição diz o que falta: {rel.get("aviso")}')
    # YouTube (transmissões): pendências e "Coletar agora" travado sem chave
    pd = CS.pendencias(o, 'youtube')
    checa(any('chave da YouTube Data API' in x for x in pd), f'YouTube: falta a chave ({pd})')
    t = pm.get('/admin/integracoes?fonte=youtube').text
    checa('value="coletar"' in t and 'disabled aria-describedby="nota-col-youtube"' in t, 'YouTube: Coletar agora travado com pendência')
    # 04/12/2026: ID antigo digitado na linha do Facebook não vale mais; vale a página do token (era o HTTP 400 do pmbora)
    from app import canais as CA
    _mc0 = db.cfg(PM, 'meta_conta', {}) or {}
    db.set_cfg(PM, 'meta_conta', dict(_mc0, pagina_id='104322921618544', instagram_id='17841400000000001'))
    CA.gravar_linha(PM, 'facebook', 'https://www.facebook.com/prefeitura', '4762673447301131')
    checa(('facebook', '104322921618544') in RS.contas(o) and ('facebook', '4762673447301131') not in RS.contas(o), f'Facebook usa a página do token: {RS.contas(o)}')
    CA.sync_meta(PM, {'pagina_id': '104322921618544'})
    checa(CA.linha(PM, 'facebook').get('conta') == '' and CA.linha(PM, 'facebook').get('url') == 'https://www.facebook.com/prefeitura', 'recadastrar o token limpa o ID antigo e mantém o endereço')
    class _R400:
        status_code = 400
        def json(self): return {'error': {'message': "Unsupported get request. Object with ID '1' does not exist", 'code': 100}}
    class _C400:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, *a, **k): return _R400()
    _cli_atual = RS.httpx.Client; RS.httpx.Client = _C400
    try:
        RS._get('redes', 'https://graph.facebook.com/v21.0/1/posts', {'access_token': 'EAAxxxxxxxx'})
        checa(False, 'HTTP 400 deveria falhar')
    except RuntimeError as e:
        checa('does not exist' in str(e) and 'código 100' in str(e) and 'EAA' not in str(e), f'erro da Meta mostra o motivo: {e}')
    finally:
        RS.httpx.Client = _cli_atual
    db.set_cfg(PM, 'meta_conta', _mc0)
    CR.meta_conta = o_mc; CR.meta_preparar = o_mp0
finally:
    httpx.Client = o_cli; RS.httpx.Client = o_cli

print('\n'.join(erros) if erros else 'integrações simplificadas: tudo ok')
sys.exit(1 if erros else 0)
