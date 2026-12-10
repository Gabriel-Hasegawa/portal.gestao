# Página de avaliação do portal (10/12/2026). Só contra banco de TESTE.
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, sistemas as SIS
erros = []
def checa(c, n):
    if not c: erros.append(n)
PM = 'bd_pm_bora'
pub = TestClient(app, base_url='http://pmbora.localhost', headers={'X-Forwarded-For': '203.0.113.9'})
t = pub.get('/transparencia').text
checa('action="/avaliacao"' in t and 'name="pagina" value="/transparencia"' in t and 'name="util" value="sim"' in t, 'bloco da página leva à avaliação com a página e o Sim/Não')
checa('class="f-aval" href="/avaliacao"' in t, 'rodapé "Avalie este portal" leva à página de avaliação')
r = pub.get('/avaliacao?pagina=/transparencia&util=sim')
checa(r.status_code == 200 and '<option value="/transparencia" selected' in r.text and 'value="sim" checked' in r.text, 'página de avaliação abre com a área e o Sim marcados')
checa('id="avaliar"' in r.text and r.text.count('class="aval-ir"') == 0, 'a própria página de avaliação não mostra o bloco do fim')
tok = re.search(r'name="csrf" value="([^"]+)"', r.text).group(1)
r = pub.post('/avaliar', data={'csrf': tok, 'pagina': '/transparencia/licitacoes', 'util': 'sim', 'nota': '4', 'voltar': '/avaliacao'}, follow_redirects=True)
checa('Obrigado! Sua avaliação desta área' in r.text and '/avaliacao' in str(r.url), f'avaliação de uma área volta à página de avaliação ({r.url})')
r = pub.post('/avaliar', data={'csrf': tok, 'pagina': '/*', 'util': 'nao', 'nota': '2', 'voltar': '/avaliacao'}, follow_redirects=True)
checa('Sua avaliação do portal' in r.text, 'avaliação do portal como um todo')
r = pub.get('/avaliacao').text
checa('Licitações e contratos' in r and 'O portal como um todo' in r and 'já avaliado em' in r, 'resultados por área e marcação do que já foi avaliado')
checa(all(x in r for x in ('Carta de Serviços', 'Ouvidoria', 'e-SIC', 'Resultados dos últimos 12 meses')), 'cartões das quatro pesquisas')
db.set_cfg(PM, SIS.CHAVE, {'ouvidoria': {'url': 'https://ouvidoria.exemplo.test/', 'empresa': 'Empresa X', 'nova_aba': True, 'aval': 'https://ouvidoria.exemplo.test/avaliar'}})
r = pub.get('/avaliacao').text
checa('href="https://ouvidoria.exemplo.test/avaliar"' in r and 'Avaliar no sistema' in r, 'Ouvidoria de terceiros: link direto para a avaliação no sistema')
db.set_cfg(PM, SIS.CHAVE, {})
checa('/avaliacao' in pub.get('/mapa-do-site').text, 'mapa do site com a página de avaliação')
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
