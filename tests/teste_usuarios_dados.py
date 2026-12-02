# Usuários do painel (02/12/2026): pílula do 2º fator, dados básicos em "Gerenciar", "Meus dados" e telefone.
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_usuarios_dados.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from html.parser import HTMLParser
from fastapi.testclient import TestClient
from app.main import app
from app import db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
class Aninhado(HTMLParser):
    def __init__(self):
        super().__init__(); self.n = 0; self.max = 0
    def handle_starttag(self, t, a):
        if t == 'form':
            self.n += 1; self.max = max(self.max, self.n)
    def handle_endtag(self, t):
        if t == 'form':
            self.n = max(0, self.n - 1)
def sem_aninhado(html, nome):
    p = Aninhado(); p.feed(html); checa(p.max <= 1, f'{nome}: formulário dentro de formulário')

pm = TestClient(app, base_url='http://pmbora.localhost')
checa(entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123').status_code == 200, 'login do administrador')
B = 'bd_pm_bora'
eu = db.um(B, "SELECT id FROM usuarios WHERE email='admin@pmbora.localhost'")['id']

# ---------- pílula do 2º fator ----------
checa('2º fator ativo' in pm.get('/admin/usuarios').text, 'lista mostra "2º fator ativo" para quem já cadastrou')

# ---------- novo usuário com telefone ----------
pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Fulano Teste', 'email': 'fulano@pmbora.localhost', 'telefone': '(14) 99999-0000',
                                 'setor': 'TI', 'perfil': 'editor', 'escopo': '', 'senha': 'provisoria123'}, follow_redirects=True)
o = db.um(B, "SELECT * FROM usuarios WHERE email='fulano@pmbora.localhost'")
checa(o and o['telefone'] == '(14) 99999-0000', 'novo usuário grava o telefone')
t = pm.get('/admin/usuarios').text
checa('(14) 99999-0000' in t, 'lista mostra o telefone')
checa('2º fator a cadastrar' in t, 'quem não cadastrou continua "a cadastrar"')

# ---------- dados básicos de outro usuário ----------
U = f"/admin/usuarios?id={o['id']}"
t = pm.get(U).text
checa('Dados básicos' in t and 'value="dados"' in t, 'Gerenciar mostra "Dados básicos"')
sem_aninhado(t, 'Gerenciar outro usuário')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, U), 'acao': 'dados', 'id': o['id'], 'nome': 'Fulano Corrigido', 'email': 'Fulano2@pmbora.localhost', 'telefone': '14 3333-1111<script>',
                                     'setor': 'Comunicação', 'escopo': 'Notícias', 'validade': '2030-01-31'}, follow_redirects=True)
o2 = db.um(B, 'SELECT * FROM usuarios WHERE id=%s', (o['id'],))
checa('Dados do usuário salvos' in r.text and o2['nome'] == 'Fulano Corrigido' and o2['email'] == 'fulano2@pmbora.localhost' and o2['setor'] == 'Comunicação'
      and o2['escopo'] == 'Notícias' and str(o2['validade']) == '2030-01-31', 'dados básicos salvos')
checa(o2['telefone'] == '14 3333-1111', 'telefone limpo (só dígitos e sinais)')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, U), 'acao': 'dados', 'id': o['id'], 'nome': 'X', 'email': 'admin@pmbora.localhost'}, follow_redirects=True)
checa('Já existe usuário com esse e-mail' in r.text and db.um(B, 'SELECT email FROM usuarios WHERE id=%s', (o['id'],))['email'] == 'fulano2@pmbora.localhost', 'e-mail repetido recusado')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, U), 'acao': 'dados', 'id': o['id'], 'nome': '', 'email': 'sem-arroba'}, follow_redirects=True)
checa('Preencha o nome e um e-mail válido' in r.text, 'nome vazio ou e-mail inválido recusados')

# ---------- o próprio usuário ----------
t = pm.get(f'/admin/usuarios?id={eu}').text
checa('value="dados"' not in t and 'href="/admin/meus-dados"' in t, 'no próprio usuário não há "Dados básicos", e sim o link para "Meus dados"')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios'), 'acao': 'dados', 'id': eu, 'nome': 'Outro', 'email': 'x@y.zz'}, follow_redirects=True)
checa('próprio acesso' in r.text, 'dados do próprio usuário não mudam por "Gerenciar"')
t = pm.get('/admin/meus-dados').text
checa('name="nome"' in t and 'disabled' in t and 'href="/admin/meus-dados"' in pm.get('/admin/').text, 'tela "Meus dados" e link no menu')
sem_aninhado(t, 'Meus dados')
r = pm.post('/admin/meus-dados', data={'csrf': tok(pm, '/admin/meus-dados'), 'nome': 'Administrador Teste', 'telefone': '(14) 3000-0000', 'setor': 'Gabinete', 'email': 'trocado@x.zz'}, follow_redirects=True)
eu2 = db.um(B, 'SELECT * FROM usuarios WHERE id=%s', (eu,))
checa('Dados salvos' in r.text and eu2['nome'] == 'Administrador Teste' and eu2['telefone'] == '(14) 3000-0000' and eu2['setor'] == 'Gabinete', 'Meus dados salva nome, telefone e setor')
checa(eu2['email'] == 'admin@pmbora.localhost', 'Meus dados não muda o e-mail')
r = pm.post('/admin/meus-dados', data={'csrf': tok(pm, '/admin/meus-dados'), 'nome': ' '}, follow_redirects=True)
checa('Informe o nome' in r.text, 'Meus dados recusa nome vazio')
checa(TestClient(app, base_url='http://pmbora.localhost').get('/admin/meus-dados', follow_redirects=False).status_code in (302, 303, 307), 'Meus dados exige login')

if erros:
    print('ERROS:', len(erros)); [print(e) for e in erros]; sys.exit(1)
print('usuários (dados básicos): tudo ok')
