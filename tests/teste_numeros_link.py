# Pedido de 16/12/2026: link dos números quando o sistema externo já os publica. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, sistemas as SIS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
sis0 = db.cfg(B, SIS.CHAVE, {}) or {}; num0 = db.cfg(B, 'atendimento_numeros', {}) or {}
db.set_cfg(B, SIS.CHAVE, {'esic': {'url': 'https://x.1doc.com.br/b.php?pg=wp/wp&itd=6', 'empresa': '1Doc', 'nova_aba': True},
                          'ouvidoria': {'url': 'https://x.1doc.com.br/b.php?pg=wp/wp&itd=4', 'empresa': '1Doc', 'nova_aba': True}})
db.set_cfg(B, 'atendimento_numeros', {})
t = pm.get('/admin/atendimento/numeros?s=esic').text
checa('name="link"' in t, 'campo do link')
c = tok(pm, '/admin/atendimento/numeros?s=esic')
r = pm.post('/admin/atendimento/numeros', data={'csrf': c, 's': 'esic', 'ano': '2025', 'acao': 'link', 'link': 'https://x.1doc.com.br/estatisticas'}, follow_redirects=True)
checa('Link salvo' in r.text, 'salvo')
checa('href="https://x.1doc.com.br/estatisticas"' in anon.get('/e-sic/estatisticas').text, 'link no relatório do e-SIC')
c = tok(pm, '/admin/atendimento/numeros?s=ouvidoria')
pm.post('/admin/atendimento/numeros', data={'csrf': c, 's': 'ouvidoria', 'ano': '2025', 'acao': 'link', 'link': 'https://x.1doc.com.br/ouv-numeros'})
checa('href="https://x.1doc.com.br/ouv-numeros"' in anon.get('/ouvidoria/relatorio').text, 'link no relatório da ouvidoria')
med = pntp_auto.medir(db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"), config.hoje())
checa(med['12.7']['itens']['disponibilidade'], f"12.7 pelo link ({med['12.7'].get('det')})")
c = tok(pm, '/admin/atendimento/numeros?s=esic')
r = pm.post('/admin/atendimento/numeros', data={'csrf': c, 's': 'esic', 'ano': '2025', 'acao': 'link', 'link': 'nada'}, follow_redirects=True)
checa('Endereço inválido' in r.text, 'recusa link inválido')
c = tok(pm, '/admin/atendimento/numeros?s=esic')
pm.post('/admin/atendimento/numeros', data={'csrf': c, 's': 'esic', 'ano': '2025', 'acao': 'tirar_link'})
checa('x.1doc.com.br/estatisticas' not in anon.get('/e-sic/estatisticas').text, 'retirado')
db.set_cfg(B, SIS.CHAVE, sis0); db.set_cfg(B, 'atendimento_numeros', num0)
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
