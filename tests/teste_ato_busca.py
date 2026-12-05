# Escolha da norma (PNTP 2.1 e competências das unidades) com busca, em vez de um select com todos os atos (05/12/2026).
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_ato_busca.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
# 450 decretos recentes + a lei de organização, mais antiga (ficava de fora do antigo limite de 400)
db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) SELECT 'importado', 'Decreto', g::text, 2026, DATE '2026-01-01' + (g %% 300), 'Dispõe sobre o expediente ' || g FROM generate_series(1, 450) g")
lei = db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('importado', 'Lei Complementar', '10', 2021, '2021-03-15', 'Dispõe sobre a organização administrativa da Prefeitura') RETURNING id")['id']

pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
checa(entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123').status_code == 200, 'login do administrador')
checa(anon.get('/admin/legislacao-busca?q=10', follow_redirects=False).status_code in (302, 303, 401, 403), 'busca exige login')

def busca(q='', tipo=''):
    return pm.get('/admin/legislacao-busca', params={'q': q, 'tipo': tipo}).json()
d = busca('10/2021')
checa(any(a['id'] == lei for a in d['itens']) and d['itens'][0]['rotulo'] == 'Lei Complementar nº 10/2021', 'acha pelo número/ano')
checa(any(a['id'] == lei for a in busca('organizacao')['itens']), 'acha pela ementa sem acento')
checa(any(a['id'] == lei for a in busca('ORGANIZAÇÃO administrativa')['itens']), 'várias palavras, maiúsculas e acento')
d = busca('', 'Lei Complementar')
checa(d['total'] == 1 and d['itens'][0]['id'] == lei, 'filtro por tipo')
d = busca('expediente')
checa(d['total'] == 450 and len(d['itens']) == 30, 'limita a 30 resultados e informa o total')
checa(busca('nº 10/2021')['total'] >= 1, 'aceita "nº" na busca')
checa(busca('%')['total'] >= 0 and busca("x' OR 1=1 --")['total'] == 0, 'busca não quebra com caracteres especiais')

t = pm.get('/admin/estrutura/configuracao').text
checa('data-ato-busca' in t and '<select name="legislacao_id"' not in t, 'norma da estrutura: busca no lugar da lista')
checa('<option>Lei Complementar</option>' in t and '<option>Decreto</option>' in t, 'filtro de tipo com os tipos cadastrados')
checa(t.count('Dispõe sobre o expediente') == 0, 'a tela não carrega todos os atos')
r = pm.post('/admin/estrutura/configuracao', data={'csrf': tok(pm, '/admin/estrutura/configuracao'), 'acao': 'salvar', 'legislacao_id': str(lei), 'norma': '', 'norma_url': '', 'apresentacao': ''}, follow_redirects=True)
t = pm.get('/admin/estrutura/configuracao').text
checa('Lei Complementar nº 10/2021 — Dispõe sobre a organização administrativa' in t and f'name="legislacao_id" value="{lei}"' in t, 'ato escolhido aparece e fica gravado')

sid = db.um(B, 'SELECT id FROM secretarias ORDER BY id LIMIT 1')
if sid:
    t = pm.get(f"/admin/estrutura/{sid['id']}?aba=competencias").text
    checa('data-ato-busca' in t and '<select name="legislacao_id"' not in t, 'competências da unidade: busca no lugar da lista')

if erros:
    print('FALHAS:'); [print(' -', e) for e in erros]; sys.exit(1)
print('teste_ato_busca: ok')
