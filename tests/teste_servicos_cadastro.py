# Pedido de 05/12/2026: cadastro dos serviços em destaque e dos perfis mais fácil — ordem por setas, inclusão no fim da
# lista, edição que mantém a posição, perfil escolhido por botões coloridos e perfis em cartões. Só contra banco de TESTE.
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
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
U = '/admin/servicos-destaque'
db.exe(PM, 'DELETE FROM servicos_destaque')
ordem = lambda: [x['titulo'] for x in db.todos(PM, 'SELECT titulo FROM servicos_destaque ORDER BY ordem, id')]
for t in ['Primeiro', 'Segundo', 'Terceiro']:
    r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'titulo': t, 'destino': '/servicos', 'ativo': '1'}, follow_redirects=True)
checa(ordem() == ['Primeiro', 'Segundo', 'Terceiro'] and 'entrou no fim da lista' in r.text, 'novo serviço entra no fim')
ids = {x['titulo']: x['id'] for x in db.todos(PM, 'SELECT id, titulo FROM servicos_destaque')}
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'subir', 'tipo': 'servico', 'id': ids['Terceiro']})
checa(ordem() == ['Primeiro', 'Terceiro', 'Segundo'], 'seta para cima')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'descer', 'tipo': 'servico', 'id': ids['Primeiro']})
checa(ordem() == ['Terceiro', 'Primeiro', 'Segundo'], 'seta para baixo')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'subir', 'tipo': 'servico', 'id': ids['Terceiro']})
checa(ordem() == ['Terceiro', 'Primeiro', 'Segundo'], 'primeiro não sobe')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'id': ids['Primeiro'], 'titulo': 'Primeiro editado', 'destino': '/servicos', 'ativo': '1'})
checa(ordem() == ['Terceiro', 'Primeiro editado', 'Segundo'], 'edição mantém a posição')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'id': ids['Segundo'], 'titulo': 'Segundo', 'destino': '/servicos'})
checa(db.um(PM, 'SELECT ativo FROM servicos_destaque WHERE id=%s', (ids['Segundo'],))['ativo'] is False, 'tirar do quadro sem apagar')
t = pm.get(U).text
checa('class="pf-radios"' in t and 'class="sd-lista"' in t and 'fora do quadro' in t and 'data-pf-amostra' in t and 'class="pf-sug"' in t and '3 de 12' in t, 'tela nova')
checa(t.index('Terceiro') < t.index('Primeiro editado') < t.index('Segundo'), 'lista na ordem')
# perfis: ordem pelas setas e novo no fim
pf = lambda: [x['nome'] for x in db.todos(PM, 'SELECT nome FROM servicos_perfis ORDER BY ordem, id')]
antes = pf()
r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'perfil', 'nome': 'Estudante', 'cor': '#0E7490'}, follow_redirects=True)
checa(pf() == antes + ['Estudante'], 'novo perfil no fim')
est = db.um(PM, "SELECT id FROM servicos_perfis WHERE nome='Estudante'")['id']
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'subir', 'tipo': 'perfil', 'id': est, 'nome': 'Estudante', 'cor': '#0E7490'})
checa(pf() == antes[:-1] + ['Estudante', antes[-1]], 'perfil muda de posição')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'perfil', 'id': est, 'nome': 'Estudantes', 'cor': '#0E7490'})
checa(pf() == antes[:-1] + ['Estudantes', antes[-1]], 'edição do perfil mantém a posição')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'excluir_perfil', 'id': est})
db.exe(PM, 'DELETE FROM servicos_destaque')
print('ERROS:', erros if erros else 'nenhum')
