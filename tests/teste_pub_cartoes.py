# Cartões de "Publicações oficiais" na página inicial (09/12/2026). Só contra banco de TESTE:  PYTHONPATH=. python tests/teste_pub_cartoes.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, pub_cartoes as PUBC
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"); B = PM['banco']
CM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='cm-bora'")
db.set_cfg(B, 'home_publicacoes', None)
db.exe(B, "UPDATE blocos SET visivel=TRUE WHERE pagina='home' AND chave='publicacoes'")
pub = TestClient(app, base_url='http://pmbora.localhost')
adm = TestClient(app, base_url='http://pmbora.localhost'); entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')

def cartoes():
    t = pub.get('/').text
    i = t.find('id="h-pub"')
    bloco = t[i:t.find('</section>', i)] if i >= 0 else ''
    return [k for k, a in (('comunicados', 'action="/comunicados"'), ('concursos', 'action="/transparencia/concursos"'), ('contas', 'action="/transparencia/despesas"'),
                           ('licitacoes', 'action="/transparencia/licitacoes"'), ('legislacao', 'action="/legislacao"')) if a in bloco], bloco

c, bloco = cartoes()
checa(c == ['concursos', 'contas', 'licitacoes', 'legislacao'], f'padrão da Prefeitura: Concursos no lugar de Comunicados: {c}')
checa('Ver concursos' in bloco and 'name="tipo"' in bloco, 'cartão de concursos com filtro de tipo')
if CM:
    checa(PUBC.escolhidos(CM)[0] == 'comunicados', 'padrão da Câmara: Comunicados')
t = adm.get('/admin/pagina-inicial').text
checa('Cartões de “Publicações oficiais”' in t and 'usando o padrão' in t, 'opção no painel')
L = '/admin/pagina-inicial'
r = adm.post(f'{L}/publicacoes', data={'csrf': tok(adm, L), 'pos_1': 'legislacao', 'pos_2': 'legislacao'}, follow_redirects=True)
checa('duas posições' in r.text, 'repetido recusado')
r = adm.post(f'{L}/publicacoes', data={'csrf': tok(adm, L)}, follow_redirects=True)
checa('pelo menos um' in r.text, 'nenhum recusado')
r = adm.post(f'{L}/publicacoes', data={'csrf': tok(adm, L), 'pos_1': 'comunicados', 'pos_2': 'concursos', 'pos_3': 'legislacao'}, follow_redirects=True)
checa('salvos' in r.text and cartoes()[0] == ['comunicados', 'concursos', 'legislacao'], f'três escolhidos, na ordem: {cartoes()[0]}')
checa(db.cfg(B, 'home_publicacoes') == ['comunicados', 'concursos', 'legislacao'], 'gravado')
r = adm.post(f'{L}/publicacoes', data={'csrf': tok(adm, L), 'padrao': '1'}, follow_redirects=True)
checa('padrão' in r.text and cartoes()[0] == ['concursos', 'contas', 'licitacoes', 'legislacao'], 'voltar ao padrão')
db.set_cfg(B, 'home_publicacoes', ['xx', 'contas', 'contas', 'licitacoes', 'legislacao', 'comunicados', 'concursos'])
checa(PUBC.escolhidos(PM) == ['contas', 'licitacoes', 'legislacao', 'comunicados'], 'no máximo 4, sem inválidos nem repetidos')
db.set_cfg(B, 'home_publicacoes', None)
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
