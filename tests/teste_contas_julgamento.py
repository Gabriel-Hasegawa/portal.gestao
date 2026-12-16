# 16/12/2026: julgamento das contas do Prefeito. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, contas_julgamento as CJ
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, 'DELETE FROM contas_prefeito')
db.exe(B, "DELETE FROM governantes WHERE origem LIKE 'teste-cj%%'")
a = db.exe(B, "INSERT INTO governantes (cargo, nome, inicio, fim, origem) VALUES ('prefeito','Prefeito Antigo Teste','2017-01-01','2020-12-31','teste-cj-a') RETURNING id")['id']
n = db.exe(B, "INSERT INTO governantes (cargo, nome, inicio, fim, origem) VALUES ('prefeito','Prefeito Novo Teste','2021-01-01',NULL,'teste-cj-b') RETURNING id")['id']
checa(CJ.prefeito_do_exercicio(CJ._prefeitos(B), 2019)['id'] == a, 'prefeito de 2019')
checa(CJ.prefeito_do_exercicio(CJ._prefeitos(B), 2022)['id'] == n, 'prefeito de 2022')
t = pm.get('/admin/julgamento-contas?novo=1').text
checa('name="tce_processo"' in t and 'Julgamento das contas' in t, 'tela do painel')
c = tok(pm, '/admin/julgamento-contas?novo=1')
r = pm.post('/admin/julgamento-contas', data={'csrf': c, 'exercicio': '2019', 'resultado': 'parecer_aprovado', 'tce_processo': 'TC-1/2019', 'tce_parecer': 'favoravel',
             'decreto': 'Decreto Legislativo nº 45/2022', 'decreto_data': '2022-12-05', 'decreto_url': 'https://cmbora.example/legislacao/21'}, follow_redirects=True)
checa('Exercício 2019 salvo' in r.text, 'salvo')
for ano in (2021, 2022):
    c = tok(pm, '/admin/julgamento-contas?novo=1')
    pm.post('/admin/julgamento-contas', data={'csrf': c, 'exercicio': str(ano), 'resultado': 'aprovadas', 'decreto': f'DL {ano}', 'tce_url': 'https://tce.example/x.pdf'})
c = tok(pm, '/admin/julgamento-contas?novo=1')
r = pm.post('/admin/julgamento-contas', data={'csrf': c, 'exercicio': '2019', 'resultado': 'aprovadas'}, follow_redirects=True)
checa('já está cadastrado' in r.text, 'recusa exercício repetido')
p = anon.get('/transparencia/julgamento-das-contas').text
checa('Prefeito Antigo Teste' in p and 'Decreto Legislativo nº 45/2022' in p and 'id="ex-2019"' in p, 'página do portal')
g = anon.get('/galeria-de-prefeitos').text
checa('julgamento-das-contas#ex-2019' in g and 'julgamento-das-contas#ex-2022' in g, 'contas na galeria')
g2 = anon.get('/galeria-de-prefeitos').text
checa('Prestação de contas julgadas' in g2, 'contas no cartão do prefeito em exercício')
from app import legis_arquivos as LA, orgaos
_u, _ = LA.guardar(db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"), b'%PDF-1.4 teste contas\n%%EOF')
db.exe(B, 'UPDATE contas_prefeito SET decreto_url=%s WHERE exercicio=2021', (_u,))
_r = anon.get(_u)
checa(_r.status_code == 200 and _r.content.startswith(b'%PDF'), f'PDF do decreto servido pelo portal ({_r.status_code})')
med = pntp_auto.medir(db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"), config.hoje())
checa(med.get('11.4', {}).get('itens', {}).get('disponibilidade'), f"11.4 automático ({med.get('11.4')})")
checa(med.get('11.3', {}).get('itens', {}).get('disponibilidade'), '11.3 com a decisão do TCE')
x = db.um(B, 'SELECT id FROM contas_prefeito WHERE exercicio=2019')
c = tok(pm, f"/admin/julgamento-contas?id={x['id']}")
pm.post('/admin/julgamento-contas', data={'csrf': c, 'id': str(x['id']), 'acao': 'apagar'})
checa(not db.um(B, 'SELECT 1 x FROM contas_prefeito WHERE exercicio=2019'), 'apagado')
db.exe(B, 'DELETE FROM contas_prefeito')
db.exe(B, "DELETE FROM governantes WHERE origem LIKE 'teste-cj%%'")
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
