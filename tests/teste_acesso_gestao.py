# 19/12/2026: acesso da Gestão ao painel dos órgãos pelo console. Só contra banco de TESTE.
import os, sys, re, json, time, base64
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, porta_admin as PA, acesso_gestao as AG, licenca, provision, config, relatorio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []; feitos = 0
def checa(c, n):
    global feitos; feitos += 1
    if not c: erros.append(n)
PA.LIGADA = True; PA._CACHE.clear(); PA._ERROS.clear()
O = {x['slug']: x for x in db.todos(db.PLATAFORMA, 'SELECT * FROM orgaos')}
pm = O['pm-bora']; cm = next(x for x in O.values() if x['tipo'] == 'legislativo'); B = pm['banco']
G = db.um(db.PLATAFORMA, 'SELECT * FROM gestores ORDER BY id LIMIT 1'); g = {'id': G['id'], 'nome': 'Maria Gestora'}
def novo(o=pm): return TestClient(app, base_url=f"http://{o['dominio']}")
def usar(c, passe):
    t = re.search(r'name="csrf" value="([^"]+)"', c.get('/admin/acesso-gestao').text).group(1)
    return c.post('/admin/acesso-gestao', data={'csrf': t, 'p': passe}, follow_redirects=False)
def entrou(c): return c.get('/admin/', follow_redirects=False).status_code == 200
def recusa(passe, motivo, o=pm):
    c = novo(o); r = usar(c, passe); db.exe(db.LOCAL, 'DELETE FROM login_tentativas')
    checa(r.headers.get('location') == '/admin/acesso-gestao?erro=1' and not entrou(c), f'recusado: {motivo}')
    checa(motivo in db.um(o['banco'], 'SELECT acao FROM auditoria ORDER BY id DESC LIMIT 1')['acao'], f'auditoria: {motivo}')
# usuário técnico em todos os órgãos já cadastrados, sem senha, sem tomar o lugar do administrador inicial
for o in O.values():
    u = db.todos(o['banco'], 'SELECT * FROM usuarios WHERE gestao')
    checa(len(u) == 1 and u[0]['senha_hash'] is None and u[0]['perfil'] == 'admin', f"usuário da Gestão em {o['slug']}")
    checa(db.um(o['banco'], "SELECT 1 x FROM usuarios WHERE NOT gestao AND perfil='admin'"), f"administrador inicial em {o['slug']}")
n = db.um(B, 'SELECT count(*) n FROM usuarios')['n']; AG.garantir(B); AG.garantir(B)
checa(db.um(B, 'SELECT count(*) n FROM usuarios')['n'] == n, 'garantir é idempotente')
# órgão novo
oid = provision.registrar_orgao('pm-ag', 'Prefeitura AG', 'executivo', 'pmag.localhost', 'bd_pm_ag', pm['plano'], '#123456', {}, 'AG', '3500000')
nv = db.um(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE id=%s', (oid,)); provision.preparar_orgao(nv, email_admin='adm@pmag.localhost')
checa([x['gestao'] for x in db.todos('bd_pm_ag', 'SELECT gestao FROM usuarios ORDER BY id')] == [False, True], 'órgão novo nasce com o administrador e o usuário da Gestão')
# passe válido: entra sem endereço de entrada e sem senha
c = novo()
checa(c.get('/admin/login', follow_redirects=False).headers.get('location') == '/', 'sem passe, painel segue escondido')
p = AG.emitir(pm, g); r = usar(c, p)
checa(r.status_code == 303 and r.headers['location'] == '/admin/' and entrou(c), 'passe válido entra')
t = c.get('/admin/usuarios').text
checa('Gestão FGG · Maria Gestora' in t and 'usuário da Gestão' in t, 'tela mostra quem entrou e o usuário identificado')
checa('/admin/meus-dados' not in t, 'sem Meus dados/Trocar senha')
a = db.um(B, 'SELECT * FROM auditoria ORDER BY id DESC LIMIT 1')
checa(a['usuario'] == 'Gestão FGG · Maria Gestora' and 'console da Gestão' in a['acao'], 'registro de ações com o nome real')
for x in ('/admin/senha', '/admin/meus-dados'):
    checa(c.get(x, follow_redirects=False).headers.get('location') == '/admin/', f'{x} não vale para a Gestão')
for x in ('/admin/obras', '/admin/auditoria', '/admin/identidade', '/admin/aprovacao', '/admin/seguranca-acesso'):
    checa(c.get(x, follow_redirects=False).status_code == 200, f'abre {x}')
c.get('/admin/sair', follow_redirects=False)
checa(c.get('/admin/login', follow_redirects=False).headers.get('location') == '/', 'ao sair, o endereço de entrada volta a valer')
# recusas
recusa(p, 'já usado')
recusa(AG.emitir(cm, g), 'outro órgão')
recusa(AG.emitir(pm, g), 'outro órgão', cm)
def monta(doc, sig=None):
    k = licenca.assinar(doc)
    if sig: k['sig'] = sig
    return base64.urlsafe_b64encode(json.dumps(k).encode()).decode().rstrip('=')
agora = int(time.time()); base = {'especie': AG.ESPECIE, 'orgao_id': pm['id'], 'slug': pm['slug'], 'gestor': 'X', 'gestor_id': 1, 'nonce': 'n1', 'emitido': agora, 'expira': agora + 60}
recusa(monta(dict(base, emitido=agora - 200, expira=agora - 100)), 'vencido')
recusa(monta(dict(base, emitido=agora + 900, expira=agora + 990)), 'vencido')
recusa(monta(base, base64.b64encode(b'0' * 64).decode()), 'assinatura')
recusa(monta(dict(base, especie='ordem')), 'assinatura')
bom = json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4))); bom['doc']['gestor'] = 'Outro'
recusa(base64.urlsafe_b64encode(json.dumps(bom).encode()).decode(), 'assinatura')
lic = base64.urlsafe_b64encode(json.dumps(licenca.assinar(licenca.documento(pm)), default=str).encode()).decode()
checa(AG.conferir(pm, lic)[0] is None, 'licença não serve de passe')
for x in ('', '###', 'AAAA', 'W10', 'MQ', 'ação', 'x' * 5000): checa(AG.conferir(pm, x)[0] is None, f'lixo recusado {x[:5]}')
_cp = licenca.chave_publica; licenca.chave_publica = lambda: base64.b64encode(b'1' * 32).decode()
checa(AG.conferir(pm, AG.emitir(pm, g))[0] is None, 'chave de outra gestão não abre'); licenca.chave_publica = _cp
# limite de tentativas
c = novo()
for i in range(config.LOGIN_MAX_FALHAS * 3): usar(c, 'lixo')
usar(c, AG.emitir(pm, g)); checa(not entrou(c), 'muitas tentativas bloqueiam a conexão'); db.exe(db.LOCAL, 'DELETE FROM login_tentativas')
checa(novo().post('/admin/acesso-gestao', data={'p': AG.emitir(pm, g)}).status_code == 400, 'POST sem csrf recusado')
m = AG.SESSAO_MAX; AG.SESSAO_MAX = -1; c = novo(); usar(c, AG.emitir(pm, g)); checa(not entrou(c), 'sessão da Gestão tem duração máxima'); AG.SESSAO_MAX = m
# não entra por senha nem é alterado pela equipe do órgão
adm = novo(); adm.get('/admin/fggfgg', follow_redirects=False); entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
ug = db.um(B, 'SELECT * FROM usuarios WHERE gestao')
for d in ({'acao': 'senha_provisoria', 'senha': 'provisoria123'}, {'acao': 'suspender'}, {'acao': 'perfil', 'perfil': 'editor'}, {'acao': 'convite'}, {'acao': 'dados', 'nome': 'X', 'email': 'x@x.com'}):
    r = adm.post('/admin/usuarios', data=dict(d, id=ug['id'], csrf=tok(adm, '/admin/usuarios?novo=1')), follow_redirects=True)
    checa('não é alterado por aqui' in r.text, f"recusa {d['acao']}")
d2 = db.um(B, 'SELECT * FROM usuarios WHERE gestao')
checa(all(ug[k] == d2[k] for k in ('senha_hash', 'situacao', 'perfil', 'email', 'nome', 'convite_hash')), 'equipe do órgão não altera o usuário da Gestão')
checa('Gerenciar' in adm.get('/admin/usuarios').text and 'value="suspender"' not in adm.get(f"/admin/usuarios?id={ug['id']}").text, 'sem ações para o usuário da Gestão')
from app.security import hash_senha
db.exe(B, 'UPDATE usuarios SET senha_hash=%s WHERE gestao', (hash_senha('forcada12345'),))
c = novo(); c.get('/admin/fggfgg', follow_redirects=False)
r = c.post('/admin/login', data={'csrf': tok(c, '/admin/login'), 'email': AG.EMAIL, 'senha': 'forcada12345'}, follow_redirects=False)
checa(r.headers['location'] == '/admin/login', 'mesmo com senha forçada no banco, não entra pelo login')
checa(AG.garantir(B)['senha_hash'] is None, 'garantir limpa a senha'); db.exe(db.LOCAL, 'DELETE FROM login_tentativas')
checa('Gestão FGG' not in adm.get('/admin/aprovacao').text, 'não aparece como aprovador')
# console
co = TestClient(app, base_url=f'http://{config.DOMINIO_GESTAO}')
checa(co.post(f"/orgao/{pm['id']}/entrar", follow_redirects=False).status_code in (303, 307), 'sem login no console não emite')
entrar(co, G['email'], 'gestor123', 'senhaforte12345', '')
t = co.get('/').text; checa(t.count('Entrar no painel') >= len(O), f"botão na lista ({t.count('Entrar no painel')})")
t = co.get(f"/orgao/{pm['id']}"); checa(t.status_code == 200 and 'id="entrar"' in t.text, 'botão na página do órgão')
checa(co.post(f"/orgao/{pm['id']}/entrar", data={}).status_code == 400, 'console exige csrf')
r = co.post(f"/orgao/{pm['id']}/entrar", data={'csrf': tok(co, f"/orgao/{pm['id']}")})
m = re.search(r'location\.replace\("https://([^/]+)/admin/acesso-gestao#([\w-]+)"\)', r.text)
checa(m and m.group(1) == pm['dominio'] and r.headers['referrer-policy'] == 'no-referrer' and r.headers['cache-control'] == 'no-store', f'console abre o órgão {r.status_code}')
if m:
    c = novo(); usar(c, m.group(2)); checa(entrou(c), 'do console ao painel')
    checa(m.group(2) not in str(db.todos(db.PLATAFORMA, 'SELECT * FROM log_console')) + str(db.todos(B, 'SELECT * FROM auditoria')), 'passe não fica nos registros')
checa(db.um(db.PLATAFORMA, "SELECT 1 x FROM log_console WHERE acao LIKE '%%abriu o painel%%'"), 'registro no console')
# nó desatualizado × atualizado
no = licenca.criar_no('NoAG'); no = db.um(db.PLATAFORMA, "SELECT * FROM nos WHERE nome='NoAG'")
db.exe(db.PLATAFORMA, 'UPDATE orgaos SET no_id=%s WHERE id=%s', (no['id'], nv['id'])); nv['no_id'] = no['id']
checa('Atualize o nó NoAG' in co.get(f"/orgao/{nv['id']}").text, 'nó antigo: avisa para atualizar')
checa('acesso_gestao' in relatorio.montar()['recursos'], 'relatório do nó informa o recurso')
relatorio.receber(no, {'v': 1, 'recursos': ['acesso_gestao'], 'orgaos': {}})
checa(AG.impedimento(nv) == '', 'nó atualizado: botão liberado')
csrf = tok(co, f"/orgao/{pm['id']}")
db.exe(db.PLATAFORMA, 'UPDATE gestores SET ativo=FALSE WHERE id=%s', (G['id'],))
checa(co.post(f"/orgao/{pm['id']}/entrar", data={'csrf': csrf}).status_code == 403, 'gestor desativado não emite')
print(feitos, 'verificações · ERROS', erros)
