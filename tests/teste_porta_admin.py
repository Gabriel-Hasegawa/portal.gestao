# 17/12/2026: endereço de entrada do painel (/admin/<token>). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, porta_admin as PA, ordens
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
PA.LIGADA = True
db.exe(B, "DELETE FROM config WHERE chave='porta_admin'"); PA._CACHE.clear(); PA._ERROS.clear()
def novo():
    return TestClient(app, base_url='http://pmbora.localhost')
c = novo()
for p in ('/admin', '/admin/', '/admin/login', '/admin/obras', '/admin/esqueci', '/admin/govbr'):
    r = c.get(p, follow_redirects=False)
    checa(r.status_code == 302 and r.headers['location'] == '/', f'sem a entrada, {p} volta ao portal ({r.status_code} {r.headers.get("location")})')
r = c.post('/admin/login', data={'email': 'x', 'senha': 'y'}, follow_redirects=False)
checa(r.status_code == 302 and r.headers['location'] == '/', 'POST de login sem a entrada volta ao portal')
checa(c.get('/', follow_redirects=False).status_code in (200, 307, 302), 'portal segue aberto')
r = c.get('/admin/errado123', follow_redirects=False)
checa(r.status_code == 302 and r.headers['location'] == '/', 'token errado volta ao portal')
r = c.get('/admin/fggfgg', follow_redirects=False)
checa(r.status_code == 302 and r.headers['location'] == '/admin/login', f'token padrão abre a entrada ({r.headers.get("location")})')
checa(c.get('/admin/login', follow_redirects=False).status_code == 200, 'depois da entrada, a tela de login abre')
# convite: abre sem a entrada
r = novo().get('/admin/primeiro-acesso?t=qualquer', follow_redirects=False)
checa(r.status_code == 200, f'convite abre sem a entrada ({r.status_code})')
# painel completo depois da entrada
pm = novo(); pm.get('/admin/fggfgg', follow_redirects=False)
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/seguranca-acesso')
checa(t.status_code == 200 and 'padrão da instalação' in t.text, 'tela do endereço de entrada')
checa('/admin/seguranca-acesso' in pm.get('/admin/identidade?aba=dados').text, 'aba Endereço de entrada em Dados do órgão')
checa('Dados e textos' in t.text, 'tela com as abas de Dados do órgão')
r = pm.post('/admin/seguranca-acesso', data=dict(csrf=tok(pm, '/admin/seguranca-acesso'), token='obras', token2='obras', confirmo='1'), follow_redirects=True)
checa('Não salvo' in r.text, 'token curto/igual a uma tela recusado')
r = pm.post('/admin/seguranca-acesso', data=dict(csrf=tok(pm, '/admin/seguranca-acesso'), token='usuarios', token2='usuarios', confirmo='1'), follow_redirects=True)
checa('Não salvo' in r.text and 'coincide' in r.text, 'token igual a uma tela do painel recusado')
r = pm.post('/admin/seguranca-acesso', data=dict(csrf=tok(pm, '/admin/seguranca-acesso'), token='Borá-1', token2='Borá-1', confirmo='1'), follow_redirects=True)
checa('Não salvo' in r.text, 'token com acento recusado')
r = pm.post('/admin/seguranca-acesso', data=dict(csrf=tok(pm, '/admin/seguranca-acesso'), token='Entrada_DTIC-2026', token2='Entrada_DTIC-2026', confirmo='1'), follow_redirects=True)
checa('trocado' in r.text and 'personalizado' in r.text, 'token trocado')
checa('Entrada_DTIC-2026' not in str(db.cfg(B, 'porta_admin')), 'token guardado só como hash')
checa(db.um(B, "SELECT 1 x FROM auditoria WHERE acao LIKE 'Segurança: endereço de entrada%%'") is not None, 'registro de ações')
checa(pm.get('/admin/obras', follow_redirects=False).status_code == 200, 'quem está logado continua no painel')
c = novo()
checa(c.get('/admin/fggfgg', follow_redirects=False).headers['location'] == '/', 'token antigo deixa de valer')
checa(c.get('/admin/Entrada_DTIC-2026', follow_redirects=False).headers['location'] == '/admin/login', 'token novo abre')
checa(c.get('/admin/entrada_dtic-2026', follow_redirects=False).headers['location'] == '/', 'maiúsculas contam')
# logado entrando pela entrada vai direto ao painel
checa(pm.get('/admin/Entrada_DTIC-2026', follow_redirects=False).headers['location'] == '/admin/', 'logado: entrada leva ao painel')
# sair mantém a entrada aberta neste navegador
pm.get('/admin/sair', follow_redirects=False)
checa(pm.get('/admin/login', follow_redirects=False).status_code == 200, 'depois de sair, o login segue acessível neste navegador')
# limite de tentativas
PA._ERROS.clear(); c = novo()
for i in range(PA.MAX_ERROS):
    c.get(f'/admin/tentativa{i:03d}', follow_redirects=False)
checa(c.get('/admin/Entrada_DTIC-2026', follow_redirects=False).headers['location'] == '/', 'muitas tentativas: nem o token certo abre')
PA._ERROS.clear()
# recuperação pela gestão (ordem)
o = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
res = ordens.executar('porta_admin', {'orgao_id': o['id'], 'hash': PA.hash_token(o['slug'], 'recupera123'), 'quem': 'Gestor Teste'})
checa('redefinido' in res, f'ordem da gestão {res}')
c = novo()
checa(c.get('/admin/recupera123', follow_redirects=False).headers['location'] == '/admin/login', 'token redefinido pela gestão abre')
checa(PA.validar('fggfgg', app) == '' and PA.validar('login', app) and PA.validar('abc', app), 'validação')
db.exe(B, "DELETE FROM config WHERE chave='porta_admin'"); PA._CACHE.clear()
print('ERROS', erros)
