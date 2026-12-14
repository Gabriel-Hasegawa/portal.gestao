# Prestação de contas da Câmara num card principal (14/12/2026). Só contra banco de TESTE.
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, config, sistemas as SIS, painel as PN
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
from psycopg.types.json import Jsonb
erros = []
def checa(c, n):
    if not c: erros.append(n)
CM = orgaos.por_slug('cm-bora'); B = CM['banco']; A = str(config.hoje().year)
db.exe(db.PLATAFORMA, "UPDATE orgao_modulos SET contratado=TRUE WHERE orgao_id=%s AND chave='bi'", (CM['id'],))
ant = db.cfg(B, 'home_prestacao', None); ant_sis = db.cfg(B, SIS.CHAVE, {})
vis0 = db.todos(B, "SELECT id, visivel FROM blocos WHERE pagina='home' AND chave IN ('contas','emendas','numeros')")
db.exe(B, "UPDATE blocos SET visivel=TRUE WHERE pagina='home' AND chave IN ('contas','emendas','numeros')")
guard = db.todos(B, "SELECT * FROM emendas WHERE split_part(numero, '/', 2)=%s", (A,))
c = TestClient(app, base_url='http://cmbora.localhost')
def secao(h):
    i = h.find('prest-grupo')
    return h[i:h.find('</section>', h.find('prest-barra', i))] if i >= 0 else ''
try:
    db.set_cfg(B, 'home_prestacao', {'agrupar': False})
    h = c.get('/').text
    checa('prest-grupo' not in h, 'sem a opção: blocos separados')
    a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
    checa('name="agrupar"' in a.get('/admin/pagina-inicial').text, 'painel da Câmara mostra a opção')
    a.post('/admin/pagina-inicial/prestacao', data={'csrf': tok(a, '/admin/pagina-inicial'), 'agrupar': '1'})
    checa((db.cfg(B, 'home_prestacao', {}) or {}).get('agrupar'), 'opção gravada')
    db.set_cfg(B, SIS.CHAVE, {})
    tem_ind = bool(PN.destaques(B))
    # com emendas no exercício
    db.exe(B, "INSERT INTO emendas (numero, autor, objeto, valor, fonte, esfera) VALUES (%s, 'X', 'Y', 1000, 'teste', 'MUNICIPAL') ON CONFLICT DO NOTHING", (f'901/{A}',))
    h = c.get('/').text; sec = secao(h)
    n = 3 if tem_ind else 2
    checa(h.count('prest-grupo') == 1 and f'prest-cards n{n}' in sec, f'card principal com {n} cartões')
    checa('pc-contas' in sec and 'pc-emendas' in sec and ('pc-gestao' in sec) == tem_ind, 'cartões dentro do card principal')
    checa('emendas-dest' not in h and 'class="painel contas"' not in h, 'blocos soltos não repetem')
    checa('Detalhar as emendas' in sec and sec.count('href="/emendas"') == 1, 'botão de detalhar as emendas')
    checa(sec.count('href="/transparencia"') == 1 and 'href="/transparencia"' in sec[sec.find('prest-barra'):], 'só a barra leva à transparência')
    checa('Painel de indicadores' not in sec and 'href="/dados-abertos"' not in sec, 'sem outros botões no card principal')
    # sem emendas no exercício: um cartão a menos e nenhum botão de emendas
    db.exe(B, "DELETE FROM emendas WHERE split_part(numero, '/', 2)=%s", (A,))
    h = c.get('/').text; sec = secao(h)
    checa(f'prest-cards n{n - 1}' in sec and 'pc-emendas' not in sec and 'Detalhar' not in sec, 'sem emendas: cartões se ajustam')
    checa('Quanto custa a Câmara' in sec, 'o resto continua')
    U = 'https://transp.exemplo.test/cm/'
    SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova'})
    sec = secao(c.get('/').text)
    checa(f'href="{U}"' in sec[sec.find('prest-barra'):], 'barra para a transparência da empresa')
    # rodapé: Dados abertos em Privacidade e acessibilidade
    h = c.get('/').text
    i = h.find('id="f-priv"'); priv = h[i:h.find('</nav>', i)]
    j = h.find('id="f-ai"'); ai = h[j:h.find('</nav>', j)]
    checa('Dados abertos' in priv and 'Dados abertos' not in ai, 'rodapé: Dados abertos em Privacidade e acessibilidade')
    SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova', 'so_transp': '1'})
    h = c.get('/').text; i = h.find('id="f-priv"'); priv = h[i:h.find('</nav>', i)]
    checa(f'href="{U}"' in priv and 'Dados abertos' in priv, 'rodapé com transparência só externa: Dados abertos no portal externo')
    # virada do ano: duodécimo do exercício anterior
    from app.coletores import financas_camara as FC
    c0 = db.cfg(B, FC.CFG, None)
    db.set_cfg(B, FC.CFG, {'resumo': {'ano': int(A), 'despesa': {'paga': 1}, 'duodecimo': None, 'periodo': 'até hoje'},
                           'anterior': {'ano': int(A) - 1, 'despesa': {'paga': 1}, 'duodecimo': {'recebido': 1234567.0, 'previsto': None}, 'periodo': 'até 31/12'}})
    sec = secao(c.get('/').text)
    checa(f'Duodécimo {int(A) - 1}' in sec and 'Exercício encerrado' in sec and 'R$ 1.234.567' in sec, 'virada do ano: duodécimo do exercício anterior')
    db.set_cfg(B, FC.CFG, c0 or {})
    checa('prest-grupo' not in TestClient(app, base_url='http://pmbora.localhost').get('/').text, 'Prefeitura não muda')
finally:
    db.set_cfg(B, 'home_prestacao', ant or {}); db.set_cfg(B, SIS.CHAVE, ant_sis)
    db.exe(B, "DELETE FROM emendas WHERE numero=%s", (f'901/{A}',))
    for g in guard:
        cols = list(g.keys())
        db.exe(B, f"INSERT INTO emendas ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING", tuple(Jsonb(v) if isinstance(v, (dict, list)) else v for v in g.values()))
    for x in vis0:
        db.exe(B, 'UPDATE blocos SET visivel=%s WHERE id=%s', (x['visivel'], x['id']))
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
