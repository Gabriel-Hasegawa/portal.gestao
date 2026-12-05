# Métricas de acesso do portal (05/12/2026): contagem por página e seção, visitantes sem IP, tela do painel.
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_metricas.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, metricas as M
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
NAV = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/130', 'X-Real-IP': '198.51.100.20'}

checa(M.secao('/') == 'Página inicial' and M.secao('/conteudo/12') == 'Notícias' and M.secao('/comunicados/3') == 'Comunicados e editais', 'seções: início, notícias, comunicados')
checa(M.secao('/legislacao/9') == 'Legislação' and M.secao('/legislacao/arquivo/ab.pdf') == 'Documentos baixados' and M.secao('/legislacao.csv') == 'Dados abertos', 'seções: legislação, arquivo, dados abertos')
checa(M.secao('/transparencia/licitacoes') == 'Licitações' and M.secao('/transparencia/despesas') == 'Transparência' and M.secao('/contrato/2') == 'Contratos', 'seções: licitações e contratos dentro da transparência')
checa(M.secao('/qualquer-coisa') == 'Outras páginas', 'seção desconhecida')

# a tabela nasce vazia; o portal de teste pode estar oculto: acessa com a equipe logada
pm = TestClient(app, base_url='http://pmbora.localhost')
checa(entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123').status_code == 200, 'login do administrador')
db.exe(B, 'DELETE FROM portal_acessos'); db.exe(B, 'DELETE FROM portal_visitantes')
for _ in range(3):
    pm.get('/', headers=NAV)
pm.get('/noticias', headers=NAV); pm.get('/legislacao', headers=NAV); pm.get('/transparencia', headers=NAV)
pm.get('/noticias?pagina=2', headers=NAV)
pm.get('/', headers={'User-Agent': 'Googlebot/2.1 (+http://www.google.com/bot.html)'})
pm.get('/', headers={'User-Agent': 'Mozilla/5.0 Firefox/120', 'X-Real-IP': '198.51.100.21'})
pm.get('/pagina-que-nao-existe-xyz', headers=NAV)
pm.get('/static/portal.css', headers=NAV)
M.descarregar()
n = {r['caminho']: r['n'] for r in db.todos(B, 'SELECT caminho, sum(n) n FROM portal_acessos GROUP BY caminho')}
checa(n.get('/') == 4, f'página inicial contada 4 vezes (robô fora): {n.get("/")}')
checa(n.get('/noticias') == 2, 'query string não separa a página')
checa(n.get('/legislacao') == 1 and n.get('/transparencia') == 1, 'legislação e transparência contadas')
checa('/pagina-que-nao-existe-xyz' not in n and not any(k.startswith('/static') for k in n), '404 e arquivos estáticos fora')
v = db.todos(B, 'SELECT chave FROM portal_visitantes')
checa(len(v) == 2, f'dois visitantes no dia: {len(v)}')
checa(not any('198.51.100' in r['chave'] for r in v), 'o IP não é guardado')

# ---------- tela ----------
t = pm.get('/admin/metricas').text
checa('Métricas de acesso' in t and 'visualizações de página' in t and 'Seções mais acessadas' in t and 'Páginas mais vistas' in t, 'tela com cartões, seções e páginas')
checa('Página inicial' in t and 'Notícias' in t and 'Legislação' in t, 'seções na tela')
checa('href="/admin/metricas"' in pm.get('/admin/').text, 'menu tem Métricas de acesso')
t = pm.get('/admin/metricas?periodo=7&secao=Notícias').text
checa('Páginas mais vistas: Notícias' in t and '/noticias' in t, 'filtro por seção')
t = pm.get('/admin/metricas?periodo=365').text
checa('Acessos por mês' in t, '12 meses: gráfico por mês')
r = pm.get('/admin/metricas?periodo=30&formato=csv')
checa(r.headers['content-type'].startswith('text/csv') and 'Seção;Visualizações;Páginas' in r.text and 'Página inicial;4' in r.text, 'planilha CSV')
checa(pm.get('/admin/metricas?periodo=abc').status_code == 200, 'período inválido cai no padrão')
anon = TestClient(app, base_url='http://pmbora.localhost')
checa(anon.get('/admin/metricas', follow_redirects=False).status_code in (302, 303, 401, 403), 'tela exige login')

if erros:
    print('FALHAS:'); [print(' -', e) for e in erros]; sys.exit(1)
print('teste_metricas: ok')
