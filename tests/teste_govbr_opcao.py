# Login gov.br do painel: opção por órgão, desligada por padrão (05/12/2026).
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_govbr_opcao.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, acesso as AC
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)

config.GOVBR_CLIENT_ID = 'cliente-teste'; config.GOVBR_CLIENT_SECRET = 'segredo-teste'; config.CPF_HMAC_CHAVE = config.CPF_HMAC_CHAVE or 'chave-teste'
B = 'bd_pm_bora'
anon = TestClient(app, base_url='http://pmbora.localhost')
pm = TestClient(app, base_url='http://pmbora.localhost')
checa(entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123').status_code == 200, 'login do administrador')
pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Gov Teste', 'email': 'gov@pmbora.localhost', 'perfil': 'editor', 'senha': 'provisoria123'})
x = db.um(B, "SELECT id FROM usuarios WHERE email='gov@pmbora.localhost'")
U = f"/admin/usuarios?id={x['id']}"

# ---------- desligado por padrão ----------
checa(not AC.govbr_usar(B), 'nasce desligado')
checa('Entrar com gov.br' not in anon.get('/admin/login').text, 'desligado: login sem o botão do gov.br')
checa(anon.get('/admin/govbr', follow_redirects=False).status_code == 404, 'desligado: /admin/govbr não existe')
checa(anon.get('/admin/govbr/retorno?code=x&state=y', follow_redirects=False).status_code == 404, 'desligado: retorno do gov.br não existe')
checa('CPF (para o login gov.br' not in pm.get('/admin/usuarios?novo=1').text, 'desligado: cadastro sem campo de CPF')
checa('Vincular gov.br' not in pm.get(U).text, 'desligado: Gerenciar sem vincular gov.br')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, U), 'acao': 'cpf', 'id': x['id'], 'cpf': '52998224725'}, follow_redirects=True)
checa('login gov.br está desligado' in r.text and db.um(B, 'SELECT cpf_hash FROM usuarios WHERE id=%s', (x['id'],))['cpf_hash'] is None, 'desligado: vínculo do CPF recusado')
t = pm.get('/admin/acesso-govbr').text
checa('O órgão vai usar o login gov.br?' in t and 'value="0" checked' in t and 'Como pedir a integração' not in t, 'tela: opção “Não” marcada, sem instruções')
checa('/admin/acesso-govbr' in pm.get('/admin/identidade?aba=dados').text, 'Dados do órgão tem a aba Login gov.br')

# ---------- ligar ----------
r = pm.post('/admin/acesso-govbr', data={'csrf': tok(pm, '/admin/acesso-govbr'), 'usar': '1'}, follow_redirects=True)
checa(AC.govbr_usar(B) and 'Login gov.br ligado' in r.text, 'liga a opção')
checa('Como pedir a integração' in r.text and 'http://pmbora.localhost/admin/govbr/retorno' in r.text and 'Termo' not in r.text, 'ligado: mostra os passos e o endereço de retorno')
checa('Credenciais do gov.br no servidor' in r.text and 'visível' in r.text, 'ligado: situação mostra credenciais e botão')
checa('cliente-teste' not in r.text and 'segredo-teste' not in r.text, 'a tela nunca mostra as credenciais')
checa('Entrar com gov.br' in anon.get('/admin/login').text, 'ligado: login mostra o botão')
checa(anon.get('/admin/govbr', follow_redirects=False).status_code == 303, 'ligado: /admin/govbr leva ao gov.br')
checa('CPF (para o login gov.br' in pm.get('/admin/usuarios?novo=1').text and 'Vincular gov.br' in pm.get(U).text, 'ligado: CPF no cadastro e vínculo em Gerenciar')
pm.post('/admin/usuarios', data={'csrf': tok(pm, U), 'acao': 'cpf', 'id': x['id'], 'cpf': '52998224725'})
checa(db.um(B, 'SELECT cpf_hash FROM usuarios WHERE id=%s', (x['id'],))['cpf_hash'], 'ligado: vínculo do CPF gravado')

# ---------- sem credenciais: opção ligada, botão continua oculto ----------
config.GOVBR_CLIENT_ID = ''
t = pm.get('/admin/acesso-govbr').text
checa('aguardando' in t and 'oculto' in t, 'sem credenciais: situação “aguardando” e botão oculto')
checa('Entrar com gov.br' not in anon.get('/admin/login').text, 'sem credenciais: login sem o botão')
config.GOVBR_CLIENT_ID = 'cliente-teste'

# ---------- desligar de novo ----------
r = pm.post('/admin/acesso-govbr', data={'csrf': tok(pm, '/admin/acesso-govbr'), 'usar': '0'}, follow_redirects=True)
checa(not AC.govbr_usar(B) and 'Login gov.br desligado' in r.text, 'desliga a opção')
checa('Entrar com gov.br' not in anon.get('/admin/login').text and 'gov.br vinculado' not in pm.get('/admin/usuarios').text, 'desligado de novo: tudo oculto')

# ---------- só quem configura ----------
pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Editor Gov', 'email': 'edgov@pmbora.localhost', 'perfil': 'editor', 'senha': 'provisoria123'})
ed = TestClient(app, base_url='http://pmbora.localhost')
try:
    entrar(ed, 'edgov@pmbora.localhost', 'provisoria123', 'senhaforte123')
    checa(ed.get('/admin/acesso-govbr', follow_redirects=False).status_code in (302, 303, 403), 'editor não altera o login gov.br')
except Exception as e:
    erros.append(f'login do editor: {type(e).__name__}')

if erros:
    print('FALHAS:'); [print(' -', e) for e in erros]; sys.exit(1)
print('teste_govbr_opcao: ok')
