# Pedido de 07/12/2026: erro ao salvar com mensagem que identifique o problema (em vez de "Internal Server Error").
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi import Request
from fastapi.testclient import TestClient
from app.main import app
from app import db, erros as ER
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
db.exe(B, "INSERT INTO secretarias (nome) VALUES ('Unidade Teste Erros') ON CONFLICT DO NOTHING")
sid = db.um(B, "SELECT id FROM secretarias ORDER BY id LIMIT 1")['id']

async def falha_cargo(request: Request):
    db.exe(B, "INSERT INTO unidade_dirigentes (secretaria_id, nome, cargo) VALUES (%s, 'Pessoa Ficticia', '')", (sid,))
async def falha_geral(request: Request):
    raise RuntimeError('detalhe interno que não pode aparecer')
app.router.add_api_route('/_a/teste-erro-banco', falha_cargo, methods=['GET', 'POST'])
app.router.add_api_route('/_a/teste-erro-geral', falha_geral, methods=['GET'])

pm = TestClient(app, base_url='http://pmbora.localhost', raise_server_exceptions=False)
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
r = pm.post('/admin/teste-erro-banco', headers={'referer': 'http://pmbora.localhost/admin/estrutura/1?aba=dados'}, follow_redirects=False)
checa(r.status_code == 303 and r.headers.get('location') == '/admin/estrutura/1?aba=dados', f'volta para a tela de origem ({r.status_code} {r.headers.get("location")})')
t = pm.get('/admin/estrutura').text
checa('Responsável da unidade: o campo “Cargo”' in t and 'código' in t, 'aviso com tela, campo e código')
r = pm.get('/admin/teste-erro-banco')
checa(r.status_code == 400 and 'Cargo' in r.text and 'Código do erro' in r.text, 'sem origem: página com a mensagem')
r = pm.get('/admin/teste-erro-geral')
checa(r.status_code == 500 and 'Código do erro' in r.text and 'detalhe interno' not in r.text and 'Internal Server Error' not in r.text, 'erro geral: página com código, sem detalhe técnico')
# traduções
class D: pass
import psycopg
checa(ER._coluna_da_regra('unidade_dirigentes_cargo_check', 'unidade_dirigentes') == 'cargo', 'coluna da regra')
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
