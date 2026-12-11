# Atalhos da Câmara sobre a foto e card "Transparência da Câmara" (11/12/2026). Só banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE.')
from fastapi.testclient import TestClient
from app.main import app
from app import db, menus
erros = []
def checa(c, m):
    if not c: erros.append(m)
CM = 'bd_cm_bora'
db.exe(CM, "UPDATE atalhos SET titulo='Gastos da Câmara' WHERE destino='/transparencia'")
db.exe(CM, "DELETE FROM config WHERE chave='atalho_transp_camara'")
import inspect
fn = [f for n, f in inspect.getmembers(menus, inspect.isfunction) if 'atalho_atendimento' in inspect.getsource(f)][0]
try: fn(CM, 'legislativo')
except TypeError: fn(CM)
t = TestClient(app, base_url='http://cmbora.localhost').get('/').text
checa('Transparência da Câmara' in t and 'Gastos da Câmara' not in t, 'título do atalho renomeado')
css = open('app/static/portal.css', encoding='utf-8').read()
checa('.atalhos.leg{margin-top:-94px' in css, 'atalhos da Câmara sobre a foto')
print('=== teste_atalhos_camara ERROS', erros or 'nenhum')
