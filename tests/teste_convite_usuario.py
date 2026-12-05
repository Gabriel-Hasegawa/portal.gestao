# Convite por e-mail para usuários do painel (05/12/2026): cadastro sem senha manda o link; pelo link a pessoa cria a senha.
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_convite_usuario.py
import os, re, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, email_orgao as EO
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)

enviados = []
def via_ok(b, nome=''):
    return (lambda para, assunto, texto, servico='': enviados.append((para, assunto, texto))), 'SMTP de teste'
def via_sem(b, nome=''):
    return None, 'aguardando: configure o SMTP em Administração → E-mail do portal'
def via_falha(b, nome=''):
    def f(para, assunto, texto, servico=''):
        raise RuntimeError('falha no SMTP do portal (SMTPRecipientsRefused)')
    return f, 'SMTP do portal'

pm = TestClient(app, base_url='http://pmbora.localhost')
checa(entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123').status_code == 200, 'login do administrador')
B = 'bd_pm_bora'

t = pm.get('/admin/usuarios?novo=1').text
checa('Cadastrar e enviar convite' in t and 'Defina uma senha provisória' in t, 'formulário novo explica o convite e deixa a senha provisória opcional')
checa(re.search(r'<input name="senha"[^>]*required', t) is None, 'senha provisória não é obrigatória')

# ---------- cadastro com convite ----------
EO.via = via_ok
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Convidada Teste', 'email': 'Convidada@Externo.example',
                                     'setor': 'TI', 'perfil': 'editor', 'escopo': '', 'senha': ''}, follow_redirects=True)
x = db.um(B, "SELECT * FROM usuarios WHERE email='convidada@externo.example'")
checa(x is not None, 'usuário cadastrado sem senha')
checa('Convite enviado para convidada@externo.example' in r.text, 'mensagem confirma o envio')
checa(len(enviados) == 1 and enviados[0][0] == 'convidada@externo.example', 'e-mail enviado ao endereço cadastrado')
m = re.search(r'http://pmbora\.localhost/admin/primeiro-acesso\?t=([\w-]+)', enviados[0][2] if enviados else '')
checa(m is not None, 'e-mail traz o link de primeiro acesso no domínio do portal')
checa(x and x['convite_hash'] and x['convite_expira'], 'convite gravado (só o hash)')
checa(m and m.group(1) not in str(db.todos(B, 'SELECT * FROM usuarios WHERE id=%s', (x['id'],))), 'o link em si não fica no banco')
checa('Reenviar convite' in r.text and 'convite enviado, vale até' in r.text, 'Gerenciar mostra o convite e o botão de reenviar')
checa('convite enviado, vale até' in pm.get('/admin/usuarios').text, 'lista mostra o convite pendente')
checa('Editor' in (enviados[0][2] if enviados else '') or 'perfil' in (enviados[0][2] if enviados else ''), 'e-mail informa o perfil')

# ---------- reenviar invalida o link anterior ----------
U = f"/admin/usuarios?id={x['id']}"
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, U), 'acao': 'convite', 'id': x['id']}, follow_redirects=True)
checa('O link anterior deixou de valer' in r.text and len(enviados) == 2, 'reenviar manda outro e-mail')
m2 = re.search(r'primeiro-acesso\?t=([\w-]+)', enviados[-1][2])
anon = TestClient(app, base_url='http://pmbora.localhost')
checa('name="nova"' not in anon.get(f'/admin/primeiro-acesso?t={m.group(1)}').text, 'link antigo não vale mais')
t = anon.get(f'/admin/primeiro-acesso?t={m2.group(1)}').text
checa('name="nova"' in t, 'link novo abre o primeiro acesso')

# ---------- primeiro acesso pelo link ----------
r = anon.post('/admin/primeiro-acesso', data={'csrf': tok(anon, f'/admin/primeiro-acesso?t={m2.group(1)}'), 't': m2.group(1), 'nova': 'MinhaSenhaNova#2026', 'conf': 'MinhaSenhaNova#2026'}, follow_redirects=False)
checa(r.status_code in (302, 303) and '/admin/2fa' in r.headers.get('location', ''), 'senha criada leva ao cadastro do segundo fator')
y = db.um(B, 'SELECT convite_hash, convite_expira FROM usuarios WHERE id=%s', (x['id'],))
checa(y['convite_hash'] is None and y['convite_expira'] is None, 'link usado deixa de valer')
checa('name="nova"' not in anon.get(f'/admin/primeiro-acesso?t={m2.group(1)}').text, 'link não pode ser usado duas vezes')

# ---------- sem SMTP: cadastra e avisa ----------
EO.via = via_sem
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Sem SMTP Teste', 'email': 'semsmtp@pmbora.localhost', 'perfil': 'editor'}, follow_redirects=True)
z = db.um(B, "SELECT * FROM usuarios WHERE email='semsmtp@pmbora.localhost'")
checa(z and z['convite_hash'] is None, 'sem SMTP: usuário cadastrado sem convite gravado')
checa('o convite não saiu' in r.text and 'E-mail do portal' in r.text and 'Enviar convite' in r.text, 'sem SMTP: avisa e oferece enviar depois')

# ---------- SMTP recusa: nada muda ----------
EO.via = via_falha
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, f"/admin/usuarios?id={z['id']}"), 'acao': 'convite', 'id': z['id']}, follow_redirects=True)
checa('Convite não enviado' in r.text and 'SMTPRecipientsRefused' in r.text, 'falha do SMTP aparece na tela')
checa(db.um(B, 'SELECT convite_hash FROM usuarios WHERE id=%s', (z['id'],))['convite_hash'] is None, 'falha no envio não grava link')

# ---------- senha provisória continua possível ----------
EO.via = via_ok; antes = len(enviados)
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Provisória Teste', 'email': 'prov@pmbora.localhost', 'perfil': 'editor', 'senha': 'provisoria123'}, follow_redirects=True)
checa('senha provisória' in r.text and len(enviados) == antes, 'com senha provisória, não manda convite')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Curta', 'email': 'curta@pmbora.localhost', 'perfil': 'editor', 'senha': 'curta'}, follow_redirects=True)
checa('10 caracteres' in r.text and not db.um(B, "SELECT 1 FROM usuarios WHERE email='curta@pmbora.localhost'"), 'senha provisória curta recusada')
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, '/admin/usuarios?novo=1'), 'acao': 'novo', 'nome': 'Sem email', 'email': 'sem-arroba', 'perfil': 'editor'}, follow_redirects=True)
checa('Preencha nome, e-mail e perfil' in r.text, 'e-mail inválido recusado')

# ---------- suspenso não recebe convite ----------
pm.post('/admin/usuarios', data={'csrf': tok(pm, f"/admin/usuarios?id={z['id']}"), 'acao': 'suspender', 'id': z['id']})
r = pm.post('/admin/usuarios', data={'csrf': tok(pm, f"/admin/usuarios?id={z['id']}"), 'acao': 'convite', 'id': z['id']}, follow_redirects=True)
checa('suspenso' in r.text, 'usuário suspenso não recebe convite')

if erros:
    print('FALHAS:'); [print(' -', e) for e in erros]; sys.exit(1)
print('teste_convite_usuario: ok')
