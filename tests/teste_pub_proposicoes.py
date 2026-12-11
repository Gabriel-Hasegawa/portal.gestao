# Cartão "Proposições" em Publicações oficiais da Câmara (11/12/2026). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, pub_cartoes as PUBC
erros = []
def checa(c, m):
    if not c: erros.append(m)
CM, PM = 'bd_cm_bora', 'bd_pm_bora'
o_cm, o_pm = orgaos.por_slug('cm-bora'), orgaos.por_slug('pm-bora')
checa('proposicoes' in PUBC.cartoes_do(o_cm) and 'proposicoes' not in PUBC.cartoes_do(o_pm), 'Proposições só na Câmara')
v0, p0 = db.cfg(CM, 'home_publicacoes', None), db.cfg(PM, 'home_publicacoes', None)
try:
    db.set_cfg(PM, 'home_publicacoes', ['proposicoes', 'contas'])
    checa(PUBC.escolhidos(o_pm) == ['contas'], f'Prefeitura não usa Proposições: {PUBC.escolhidos(o_pm)}')
    db.set_cfg(CM, 'home_publicacoes', ['proposicoes', 'contas', 'licitacoes', 'legislacao'])
    t = TestClient(app, base_url='http://cmbora.localhost').get('/').text
    checa('Ver proposições' in t and 'action="/proposicoes"' in t, 'cartão de Proposições na home da Câmara')
    checa(t.index('Ver proposições') < t.index('Ver contas'), 'ordem escolhida')
finally:
    db.set_cfg(CM, 'home_publicacoes', v0); db.set_cfg(PM, 'home_publicacoes', p0)
print('=== teste_pub_proposicoes ERROS', erros or 'nenhum')
