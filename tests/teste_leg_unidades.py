# Pedido de 16/12/2026: ato da Legislação exibido no perfil de departamentos. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE 'Teste unidades%%'")
for _n, _s in (('Teste Leg Unidade A', 'teste-leg-unidade-a'), ('Teste Leg Unidade B', 'teste-leg-unidade-b')):
    if not db.um(B, 'SELECT 1 x FROM secretarias WHERE slug=%s', (_s,)):
        db.exe(B, "INSERT INTO secretarias (nome, sigla, slug, ativa, publicada) VALUES (%s, '', %s, true, true)", (_n, _s))
un = db.todos(B, "SELECT id, slug FROM secretarias WHERE slug LIKE 'teste-leg-unidade-%%' ORDER BY slug")
assert len(un) == 2, 'precisa de duas unidades publicadas'
t = pm.get('/admin/legislacao/novo').text
checa('name="unidades"' in t and 'Exibir no perfil do departamento' in t, 'checkboxes no cadastro')
c = tok(pm, '/admin/legislacao/novo')
r = pm.post('/admin/legislacao/salvar', data={'csrf': c, 'tipo': 'Decreto', 'numero': '9977', 'ano': '2026', 'data': '2026-05-04', 'ementa': 'Teste unidades: política de TI', 'unidades': [str(un[0]['id'])], 'relacoes': ''}, follow_redirects=True)
lid = db.um(B, "SELECT id FROM legislacao WHERE ementa='Teste unidades: política de TI'")
checa(lid, f'cadastrado ({r.status_code})')
lid = lid['id'] if lid else 0
checa(db.um(B, 'SELECT count(*) n FROM legislacao_unidades WHERE legislacao_id=%s', (lid,))['n'] == 1, 'unidade gravada')
t = anon.get(f"/estrutura/{un[0]['slug']}").text
checa('Legislação da unidade' in t and 'Decreto nº 9977/2026' in t, 'aparece no perfil')
checa('Decreto nº 9977/2026' not in anon.get(f"/estrutura/{un[1]['slug']}").text, 'não aparece na outra')
# ato do Diário: formulário próprio
d = db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('diario','Decreto','9978',2026,'2026-05-05','Teste unidades: do diário') RETURNING id")['id']
t = pm.get(f'/admin/legislacao/{d}').text
checa('action="/admin/legislacao/unidades"' in t, 'form das unidades no ato do Diário')
c = tok(pm, f'/admin/legislacao/{d}')
pm.post('/admin/legislacao/unidades', data={'csrf': c, 'id': d, 'unidades': [str(un[0]['id']), str(un[1]['id'])]})
checa(db.um(B, 'SELECT count(*) n FROM legislacao_unidades WHERE legislacao_id=%s', (d,))['n'] == 2, 'Diário em duas unidades')
checa('Decreto nº 9978/2026' in anon.get(f"/estrutura/{un[1]['slug']}").text, 'Diário no perfil')
# desmarcar ao editar
c = tok(pm, f'/admin/legislacao/{lid}')
pm.post('/admin/legislacao/salvar', data={'csrf': c, 'id': lid, 'tipo': 'Decreto', 'numero': '9977', 'ano': '2026', 'data': '2026-05-04', 'ementa': 'Teste unidades: política de TI', 'relacoes': ''})
checa(db.um(B, 'SELECT count(*) n FROM legislacao_unidades WHERE legislacao_id=%s', (lid,))['n'] == 0, 'desmarca ao editar')
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE 'Teste unidades%%'")
db.exe(B, "DELETE FROM secretarias WHERE slug LIKE 'teste-leg-unidade-%%'")
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
