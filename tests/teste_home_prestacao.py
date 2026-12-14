# Prestação de contas da Câmara numa seção só (14/12/2026). Só contra banco de TESTE.
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, sistemas as SIS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
from psycopg.types.json import Jsonb
comum_json = lambda v: Jsonb(v) if isinstance(v, (dict, list)) else v
erros = []
def checa(c, n):
    if not c: erros.append(n)
CM = orgaos.por_slug('cm-bora'); B = CM['banco']
db.exe(db.PLATAFORMA, "UPDATE orgao_modulos SET contratado=TRUE WHERE orgao_id=%s AND chave='bi'", (CM['id'],))
ant = db.cfg(B, 'home_prestacao', None); ant_sis = db.cfg(B, SIS.CHAVE, {})
vis0 = db.todos(B, "SELECT id, visivel FROM blocos WHERE pagina='home' AND chave IN ('contas','emendas','numeros')")
db.exe(B, "UPDATE blocos SET visivel=TRUE WHERE pagina='home' AND chave IN ('contas','emendas','numeros')")
c = TestClient(app, base_url='http://cmbora.localhost')
try:
    db.set_cfg(B, 'home_prestacao', {'agrupar': False})
    h = c.get('/').text
    checa('prest-grupo' not in h, 'sem a opção: blocos separados')
    a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
    t = a.get('/admin/pagina-inicial').text
    checa('name="agrupar"' in t, 'painel da Câmara mostra a opção')
    a.post('/admin/pagina-inicial/prestacao', data={'csrf': tok(a, '/admin/pagina-inicial'), 'agrupar': '1'})
    checa((db.cfg(B, 'home_prestacao', {}) or {}).get('agrupar'), 'opção gravada')
    db.set_cfg(B, SIS.CHAVE, {})
    h = c.get('/').text
    checa(h.count('prest-grupo') == 1, 'uma seção só')
    i = h.find('class="prest-grupo"'); sec = h[i:h.find('</section>\n', h.find('prest-barra', i))] if i >= 0 else ''
    for t_, cl in (('Quanto custa a Câmara', 'painel contas'), ('Emendas impositivas', 'emendas-dest')):
        checa(t_ in sec and h.count(cl) == 1 and cl in sec, f'{t_} dentro da seção (uma vez)')
    if 'Acompanhe a gestão' in h:
        checa('Acompanhe a gestão' in sec, 'Acompanhe a gestão dentro da seção')
    checa('prest-barra' in sec and 'href="/transparencia"' in sec[sec.find('prest-barra'):], 'barra para a transparência do portal')
    checa(sec.count('href="/transparencia"') == 1, f'só a barra leva à transparência ({sec.count(chr(34) + "/transparencia")})')
    U = 'https://transp.exemplo.test/cm/'
    SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova'})
    h = c.get('/').text; i = h.find('class="prest-grupo"')
    barra = h[h.find('prest-barra', i):h.find('prest-barra', i) + 600]
    checa(f'href="{U}"' in barra, 'barra para a transparência da empresa')
    # 14/12/2026: sem emenda impositiva no exercício, o bloco sai (a seção fica com o resto)
    from app import config as _cfg
    A = str(_cfg.hoje().year)
    guard = db.todos(B, "SELECT * FROM emendas WHERE split_part(numero, '/', 2)=%s", (A,))
    db.exe(B, "DELETE FROM emendas WHERE split_part(numero, '/', 2)=%s", (A,))
    db.exe(B, "INSERT INTO emendas (numero, autor, objeto, valor, fonte, esfera) VALUES (%s, 'X', 'Y', 10, 'teste', 'MUNICIPAL') ON CONFLICT DO NOTHING", (f'1/{int(A) - 1}',))
    h = c.get('/').text
    checa('emendas-dest' not in h, 'sem emenda no exercício: bloco oculto (emenda de ano anterior não conta)')
    checa('Quanto custa a Câmara' in h, 'o resto continua')
    db.exe(B, "DELETE FROM emendas WHERE numero=%s", (f'1/{int(A) - 1}',))
    db.exe(B, "INSERT INTO emendas (numero, autor, objeto, valor, fonte, esfera) VALUES (%s, 'X', 'Y', 10, 'teste', 'MUNICIPAL')", (f'1/{A}',))
    checa('emendas-dest' in c.get('/').text, 'com emenda no exercício: bloco aparece')
    db.exe(B, "DELETE FROM emendas WHERE numero=%s", (f'1/{A}',))
    for g in guard:
        cols = list(g.keys())
        db.exe(B, f"INSERT INTO emendas ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING", tuple(comum_json(v) for v in g.values()))
    # virada do ano: resumo novo sem repasse mantém o duodécimo do exercício anterior, com o ano dele
    from app.coletores import financas_camara as FC
    c0 = db.cfg(B, FC.CFG, None)
    db.set_cfg(B, FC.CFG, {'resumo': {'ano': int(A), 'despesa': {'paga': 1}, 'duodecimo': None, 'periodo': 'até hoje'},
                           'anterior': {'ano': int(A) - 1, 'despesa': {'paga': 1}, 'duodecimo': {'recebido': 1234567.0, 'previsto': None}, 'periodo': 'até 31/12'}})
    h = c.get('/').text
    checa(f'Duodécimo {int(A) - 1}' in h and 'Exercício encerrado' in h and 'R$ 1.234.567' in h, 'virada do ano: duodécimo do exercício anterior')
    db.set_cfg(B, FC.CFG, c0 or {})
    pm = TestClient(app, base_url='http://pmbora.localhost')
    checa('prest-grupo' not in pm.get('/').text, 'Prefeitura não muda')
finally:
    db.set_cfg(B, 'home_prestacao', ant or {}); db.set_cfg(B, SIS.CHAVE, ant_sis)
    for x in vis0:
        db.exe(B, 'UPDATE blocos SET visivel=%s WHERE id=%s', (x['visivel'], x['id']))
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
