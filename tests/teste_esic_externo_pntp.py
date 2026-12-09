# PNTP 12.4 com e-SIC externo (09/12/2026): marcação no painel. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, config, pntp_auto as PA, sistemas as SIS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
O = orgaos.por_slug('pm-bora'); B = O['banco']
ant = db.cfg(B, SIS.CHAVE, {})
a = TestClient(app, base_url='http://pmbora.localhost'); entrar(a, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = a.get('/admin/sistemas-terceiros').text
checa('name="simples_esic"' in t, 'painel mostra a marcação do 12.4')
U = 'https://esic.exemplo.test/pedido'
a.post('/admin/sistemas-terceiros', data={'csrf': tok(a, '/admin/sistemas-terceiros'), 'url_esic': U, 'aba_esic': 'nova'})
r = PA.medir(dict(O), config.hoje())['12.4']
checa(r.get('itens') is None and 'Sistemas de terceiros' in r.get('dica', ''), f'sem marcação: dica para conferir ({r})')
a.post('/admin/sistemas-terceiros', data={'csrf': tok(a, '/admin/sistemas-terceiros'), 'url_esic': U, 'aba_esic': 'nova', 'simples_esic': '1'})
c = SIS.conf(B)['esic']
checa(c['pedido_simples'] and c['pedido_simples_em'], 'marcação gravada com data')
r = PA.medir(dict(O), config.hoje())['12.4']
checa(r.get('itens') and all(r['itens'].values()) and 'conferiu' in r['det'], f'marcado: 12.4 atendido ({r})')
checa('conferido em' in a.get('/admin/sistemas-terceiros').text, 'painel mostra a data da conferência')
a.post('/admin/sistemas-terceiros', data={'csrf': tok(a, '/admin/sistemas-terceiros'), 'url_esic': U, 'aba_esic': 'nova'})
checa(not SIS.conf(B)['esic']['pedido_simples'], 'desmarcar volta a pedir conferência')
db.set_cfg(B, SIS.CHAVE, ant)
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
