# Plano de contratações anual (PNTP 8.6) e sancionados (8.7), 09/12/2026: PNCP simulado, cadastro, declarações, portal e PNTP.
# Dados FICTÍCIOS. Só contra banco de TESTE:  PYTHONPATH=. python tests/teste_contratacoes.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, provision, legis_arquivos as LA, contratacoes as CT
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"); B = PM['banco']
provision.aplicar(B, provision.MIG_ORGAO)
H = config.hoje().year
ident0 = db.cfg(B, 'identidade', {}) or {}
cfg0 = db.cfg(B, 'contratacoes', {})
db.set_cfg(B, 'identidade', dict(ident0, cnpj='11.222.333/0001-81'))
db.set_cfg(B, 'contratacoes', {})
db.exe(B, 'DELETE FROM pca'); db.exe(B, 'DELETE FROM sancoes')
PNCP = {H - 1: {'anoPca': H - 1, 'quantidade': 2486, 'valorTotal': 12455011.19, 'dataPublicacaoPncp': f'{H - 2}-12-13T17:03:49', 'dataAtualizacao': f'{H - 2}-12-13T17:06:03'}}
def pncp(req):
    if '/orgaos/11222333000181/pca/' in req.url.path:
        a = int(req.url.path.split('/pca/')[1].split('/')[0])
        return httpx.Response(200, json=PNCP[a]) if a in PNCP else httpx.Response(404, json={'message': 'Nenhum Plano'})
    return httpx.Response(500)
CT.TRANSPORTE = httpx.MockTransport(pncp)
LA.PUBLICO = lambda h: True
adm = TestClient(app, base_url='http://pmbora.localhost'); entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')

# ---- 8.6: PCA ----
t = adm.get('/admin/contratacoes').text
checa('Plano de contratações anual (8.6)' in t and '11.222.333/0001-81' in t, 'tela do PCA com o CNPJ')
r = adm.post('/admin/contratacoes/pncp', data={'csrf': tok(adm, '/admin/contratacoes')}, follow_redirects=True)
checa(f'{H - 1}: encontrado' in r.text and f'{H}: não publicado' in r.text, f'consulta ao PNCP: {r.text[:0]}')
P = CT.pntp(B)['8.6']
checa(P['itens']['disponibilidade'] and not P['itens']['atualidade'] and f'sem o PCA de {H}' in P['det'], f"8.6 parcial sem o plano do ano: {P['det']}")
t = pub.get('/transparencia/plano-de-contratacoes').text
checa('2.486' in t and 'pncp.gov.br/app/pca/11222333000181/' + str(H - 1) in t and f'O plano de contratações de {H} não foi encontrado' in t, 'portal mostra o PCA do PNCP e avisa o do ano')
PDF = b'%PDF-1.4\n' + b'7' * 300
r = adm.post('/admin/contratacoes/pca/salvar', data={'csrf': tok(adm, '/admin/contratacoes'), 'ano': str(H), 'aprovado_em': f'{H}-01-20'},
             files={'arquivo': ('pca.pdf', PDF, 'application/pdf')}, follow_redirects=True)
checa(f'PCA de {H} salvo' in r.text, 'PCA anexado')
x = CT.pca_do_ano(B, H)
checa(x['documento'].startswith(LA.PREFIXO) and pub.get(x['documento']).status_code == 200, 'documento do PCA no portal')
P = CT.pntp(B)['8.6']
checa(P['itens']['disponibilidade'] and P['itens']['atualidade'], f"8.6 atende com o PCA do ano: {P['det']}")
r = adm.post('/admin/contratacoes/declarar', data={'csrf': tok(adm, '/admin/contratacoes'), 'lista': 'pca', f'ano_{H - 2}': '1', 'texto': 'Regulamento local ainda não editado (exemplo).'}, follow_redirects=True)
checa('Declaração publicada' in r.text, 'declaração de não elaboração')
t = pub.get('/transparencia/plano-de-contratacoes').text
checa('não elaborou o plano de contratações anual' in t and 'Regulamento local' in t, 'declaração do PCA no portal')
checa('declaracao_de_nao_elaboracao' in pub.get('/transparencia/plano-de-contratacoes?formato=csv').text, 'CSV do PCA com a declaração')
r = adm.post('/admin/contratacoes/declarar', data={'csrf': tok(adm, '/admin/contratacoes'), 'lista': 'pca', f'ano_{H}': '1'}, follow_redirects=True)
checa('não cabe' in r.text, 'declaração recusada em ano com plano')

# ---- 8.7: sancionados ----
P = CT.pntp(B)['8.7']
checa(not P['itens']['disponibilidade'], '8.7 falta sem cadastro nem declaração')
N = '/admin/contratacoes/sancoes/novo'
r = adm.post('/admin/contratacoes/sancoes/salvar', data={'csrf': tok(adm, N), 'nome': 'Empresa Exemplo Ltda', 'documento': '11.444.777/0001-61', 'papel': 'Contratado',
             'sancao': 'Impedimento de licitar e contratar', 'aplicada_em': f'{H}-03-10', 'inicio': f'{H}-03-10', 'fim': f'{H + 2}-03-09', 'processo': '12/2026 (exemplo)'},
             files={'arquivo': ('decisao.pdf', PDF, 'application/pdf')}, follow_redirects=True)
checa('Sanção salva' in r.text, 'sanção cadastrada')
r = adm.post('/admin/contratacoes/sancoes/salvar', data={'csrf': tok(adm, N), 'nome': 'Fulano de Tal', 'documento': '529.982.247-25', 'sancao': 'Multa', 'valor': '1.500,00', 'aplicada_em': f'{H - 1}-05-02'}, follow_redirects=True)
for d in ({'nome': 'X', 'sancao': 'Multa', 'aplicada_em': f'{H}-01-01'}, {'nome': 'Outra Ltda', 'sancao': 'Multa', 'aplicada_em': f'{H + 1}-01-01'},
          {'nome': 'Outra Ltda', 'sancao': 'Multa', 'aplicada_em': f'{H}-01-01', 'documento': '123'}):
    r = adm.post('/admin/contratacoes/sancoes/salvar', data=dict(d, csrf=tok(adm, N)), follow_redirects=True)
    checa('Não salvo' in r.text, f'validação: {d}')
checa(db.um(B, 'SELECT count(*) n FROM sancoes')['n'] == 2, 'só as válidas gravadas')
t = pub.get(f'/transparencia/sancoes?ano={H}').text
checa('Empresa Exemplo Ltda' in t and '11.444.777/0001-61' in t and 'em vigor' in t and 'Lei 14.133/2021, art. 156, III' in t, 'sanção no portal com fundamento e vigência')
t = pub.get(f'/transparencia/sancoes?ano={H - 1}').text
checa('***.982.247-**' in t and '529.982.247-25' not in t, 'CPF mascarado no portal')
s = db.um(B, 'SELECT url FROM sancoes WHERE nome=%s', ('Empresa Exemplo Ltda',))
checa(pub.get(s['url']).status_code == 200, 'decisão no portal')
r = adm.post('/admin/contratacoes/declarar', data={'csrf': tok(adm, '/admin/contratacoes/sancoes'), 'lista': 'sancoes', f'ano_{H - 2}': '1', f'ano_{H - 3}': '1'}, follow_redirects=True)
checa('Declaração publicada' in r.text, 'declaração de inexistência de sanções')
t = pub.get(f'/transparencia/sancoes?ano={H - 2}').text
checa('não aplicou sanção administrativa' in t, 'declaração de sanções no portal')
csvt = pub.get('/transparencia/sancoes?ano=todos&formato=csv').text
checa('Empresa Exemplo Ltda' in csvt and 'declaracao_de_inexistencia' in csvt, 'CSV das sanções')
adm.post('/admin/contratacoes/conferir', data={'csrf': tok(adm, '/admin/contratacoes/sancoes'), 'lista': 'sancoes'})
P = CT.pntp(B)['8.7']
checa(all(P['itens'].values()), f"8.7 atende: {P['motivos']}")

# ---- páginas relacionadas ----
t = pub.get('/transparencia').text + pub.get('/transparencia/tema/compras').text
checa('/transparencia/tema/compras' in t and '/transparencia/plano-de-contratacoes' in t and '/transparencia/sancoes' in t, 'cartões na Transparência')
t = pub.get('/transparencia/licitacoes').text
checa('Veja também' in t and '/transparencia/sancoes' in t, 'licitações apontam para PCA e sancionados')
t = adm.get('/admin/pntp').text
checa(adm.get('/admin/pntp').status_code == 200, 'autoavaliação abre')

# limpeza
for u in [r_['documento'] for r_ in db.todos(B, "SELECT documento FROM pca WHERE documento<>''")] + [r_['url'] for r_ in db.todos(B, "SELECT url FROM sancoes WHERE url<>''")]:
    LA.apagar(PM, u)
db.exe(B, 'DELETE FROM pca'); db.exe(B, 'DELETE FROM sancoes')
db.set_cfg(B, 'identidade', ident0); db.set_cfg(B, 'contratacoes', cfg0 or {})
CT.TRANSPORTE = None; LA.PUBLICO = None
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
