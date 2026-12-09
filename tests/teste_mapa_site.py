# Pedido de 04/12/2026: o mapa do site deve refletir o portal (páginas por tipo de órgão, módulos ligados e menu).
# Só contra banco de TESTE.
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
pm = TestClient(app, base_url='http://pmbora.localhost')
cm = TestClient(app, base_url='http://cmbora.localhost')

def links(t):
    corpo = t.split('class="duas-col mapa-site"', 1)[1].split('</main>', 1)[0]
    return re.findall(r'<a href="([^"]+)">', corpo)

r = pm.get('/mapa-do-site'); checa(r.status_code == 200, 'pm: mapa abre')
lp = links(r.text)
for u in ['/', '/busca', '/conheca', '/estrutura', '/comunicados', '/legislacao', '/transparencia', '/transparencia/licitacoes',
          '/transparencia/contratos', '/dados-abertos', '/e-sic', '/e-sic/estatisticas', '/ouvidoria', '/ouvidoria/relatorio',
          '/fotos', '/videos', '/perguntas-frequentes', '/links-uteis', '/privacidade', '/acessibilidade', '/fale-conosco']:
    checa(u in lp, f'pm: {u} no mapa')
for u in ['/vereadores', '/sessoes', '/comissoes', '/contas', '/transparencia/diarias-camara']:
    checa(u not in lp, f'pm: {u} (só da Câmara) fora do mapa')
checa(not any(u.startswith('/admin') for u in lp), 'pm: sem área restrita')
checa(len(lp) == len(set(lp)), 'pm: sem link repetido')
# todo link interno do mapa abre (nenhum 404)
for u in lp:
    if u.startswith('/') and not u.endswith('.pdf'):
        st = pm.get(u.split('#')[0], follow_redirects=True).status_code
        checa(st == 200, f'pm: {u} abre ({st})')

r = cm.get('/mapa-do-site'); checa(r.status_code == 200, 'cm: mapa abre')
lc = links(r.text)
for u in ['/vereadores', '/sessoes', '/proposicoes', '/comissoes', '/contas', '/estrutura', '/legislacao', '/transparencia', '/e-sic']:
    checa(u in lc, f'cm: {u} no mapa')
checa('/transparencia/licitacoes' in lc, 'cm: licitações da Câmara no mapa')
for u in ['/conheca', '/diario/verificar']:
    checa(u not in lc, f'cm: {u} fora do mapa')
for u in lc:
    if u.startswith('/') and not u.endswith('.pdf'):
        st = cm.get(u.split('#')[0], follow_redirects=True).status_code
        checa(st == 200, f'cm: {u} abre ({st})')

# item novo no menu do cabeçalho aparece em "Outros atalhos"
PM = 'bd_pm_bora'
db.exe(PM, "INSERT INTO menus (barra, rotulo, destino, ordem, ativo) VALUES ('portal', 'Turismo regional', 'https://turismo.exemplo.test/', 99, true)")
t = pm.get('/mapa-do-site').text
checa('Outros atalhos' in t and 'https://turismo.exemplo.test/' in t, 'menu do painel entra no mapa')
db.exe(PM, "DELETE FROM menus WHERE destino='https://turismo.exemplo.test/'")

print('\n'.join('FALHOU ' + e for e in erros) if erros else 'mapa do site: tudo ok')
sys.exit(1 if erros else 0)
