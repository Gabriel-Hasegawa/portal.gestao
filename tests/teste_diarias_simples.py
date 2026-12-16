# Diárias (09/12/2026): tabela de valores também no formato da norma (código, local/distância, sem e com pernoite).
# Dados FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, provision, config, diarias as DI
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
O = orgaos.por_slug('pm-bora'); B = O['banco']
provision.aplicar(B, provision.MIG_ORGAO)
a = TestClient(app, base_url='http://pmbora.localhost'); entrar(a, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')
INI = '2031-01-01'
db.exe(B, "DELETE FROM diarias_tabelas WHERE inicio >= '2031-01-01'")
t = a.get('/admin/diarias/valores?novo=1').text
checa('Tabela como está na norma' in t and 'name="sd_0"' in t, 'formulário com a tabela da norma')
# só a tabela da norma (sem a completa)
r = a.post('/admin/diarias/valores/salvar', data={'csrf': tok(a, '/admin/diarias/valores?novo=1'), 'inicio': INI, 'norma': 'Lei nº 826/2022 (exemplo)',
    'simples_titulo': 'Lei nº 826/2022, art. 5º, § 1º', 'simples_col1': 'Sem pernoite', 'simples_col2': 'Com pernoite',
    'sc_0': '1', 'sd_0': 'Deslocamento de até 150 km', 's1_0': '50,00', 's2_0': '150,00',
    'sc_1': '4', 'sd_1': 'Deslocamento para Brasília', 's1_1': '300,00', 's2_1': '600,00'}, follow_redirects=True)
checa('salva' in r.text, f'salva só com a tabela da norma')
x = db.um(B, "SELECT id FROM diarias_tabelas WHERE inicio='2031-01-01'")
tb = DI.tabela(B, x['id']) if x else None
checa(tb and len(tb['simples']) == 2 and float(tb['simples'][1]['valor2']) == 600 and not DI.falta_tabela(tb), f'linhas da norma gravadas e tabela completa para o PNTP ({tb and DI.falta_tabela(tb)})')
# acrescenta a completa, mantendo a da norma
r = a.post('/admin/diarias/valores/salvar', data={'csrf': tok(a, f"/admin/diarias/valores?editar={x['id']}"), 'id': str(x['id']), 'inicio': INI, 'norma': 'Lei nº 826/2022 (exemplo)',
    'simples_titulo': 'Lei nº 826/2022, art. 5º, § 1º', 'simples_col1': 'Sem pernoite', 'simples_col2': 'Com pernoite',
    'sc_0': '1', 'sd_0': 'Deslocamento de até 150 km', 's1_0': '50,00', 's2_0': '150,00',
    'cat_0': 'Servidores (exemplo)', 'de_0': '150,00', 'fe_0': '400,00'}, follow_redirects=True)
tb = DI.tabela(B, x['id'])
checa(len(tb['simples']) == 1 and len(tb['valores']) == 1, 'as duas tabelas convivem')
r = a.post('/admin/diarias/valores/salvar', data={'csrf': tok(a, f"/admin/diarias/valores?editar={x['id']}"), 'id': str(x['id']), 'inicio': INI, 'sd_0': 'Sem valor'}, follow_redirects=True)
checa('Não salvo' in r.text, 'linha da norma sem valor é recusada')
db.exe(B, "UPDATE diarias_tabelas SET fim=NULL WHERE id=%s", (x['id'],))
# 16/12/2026: link da legislação
r = a.post('/admin/diarias/valores/salvar', data={'csrf': tok(a, f"/admin/diarias/valores?editar={x['id']}"), 'id': str(x['id']), 'inicio': INI, 'norma': 'Lei nº 826/2022 (exemplo)',
    'legislacao_link': 'https://leis.exemplo.test/lei-826', 'simples_titulo': 'Lei nº 826/2022, art. 5º, § 1º', 'simples_col1': 'Sem pernoite', 'simples_col2': 'Com pernoite',
    'sc_0': '1', 'sd_0': 'Deslocamento de até 150 km', 's1_0': '50,00', 's2_0': '150,00', 'cat_0': 'Servidores (exemplo)', 'de_0': '150,00', 'fe_0': '400,00'}, follow_redirects=True)
checa(DI.tabela(B, x['id'])['legislacao_link'] == 'https://leis.exemplo.test/lei-826', 'link da legislação gravado')
checa('name="legislacao_link"' in a.get(f"/admin/diarias/valores?editar={x['id']}").text, 'formulário com o link da legislação')
r = a.post('/admin/diarias/valores/salvar', data={'csrf': tok(a, f"/admin/diarias/valores?editar={x['id']}"), 'id': str(x['id']), 'inicio': INI, 'legislacao_link': 'javascript:alert(1)',
    'sd_0': 'Deslocamento de até 150 km', 's1_0': '50,00'}, follow_redirects=True)
checa('Não salvo' in r.text, 'link da legislação inválido é recusado')
db.exe(B, "UPDATE diarias_tabelas SET fim=NULL WHERE id=%s", (x['id'],))
p = pub.get('/transparencia/diarias-valores?ano=2031').text
checa('href="https://leis.exemplo.test/lei-826"' in p and 'Lei nº 826/2022, art. 5º, § 1º' in p and 'Deslocamento de até 150 km' in p and 'Com pernoite' in p and 'Tabela completa, por cargo e destino' in p and 'Servidores (exemplo)' in p,
      'portal mostra a tabela da norma e a completa')
checa('Como na norma' in a.get('/admin/diarias/valores').text, 'lista do painel indica a tabela da norma')
r = a.post('/admin/diarias/valores/salvar', data={'csrf': tok(a, f"/admin/diarias/valores?editar={x['id']}"), 'id': str(x['id']), 'inicio': INI, 'legislacao_link': 'https://leis.exemplo.test/so-link'}, follow_redirects=True)
checa('salva' in r.text and not DI.tabela(B, x['id'])['simples'], 'só o link da legislação basta para salvar')
db.exe(B, "DELETE FROM diarias_tabelas WHERE inicio >= '2031-01-01'")
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
