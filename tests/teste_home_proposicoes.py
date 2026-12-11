# Home da Câmara: cartões de proposições com ícone, linhas alternadas e ementa resumida (11/12/2026). Só banco de TESTE.
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE.')
from fastapi.testclient import TestClient
from app.main import app
from app import db
erros = []
def checa(c, m):
    if not c: erros.append(m)
CM = 'bd_cm_bora'
longa = 'Dispõe sobre ' + 'a organização dos serviços públicos municipais e dá outras providências, ' * 4
pid = db.um(CM, "INSERT INTO proposicoes (tipo, numero, ano, autor, ementa, situacao) VALUES ('Moção', 9901, 2099, 'Vereador Teste', %s, 'Aprovada') RETURNING id", (longa,))['id']
try:
    t = TestClient(app, base_url='http://cmbora.localhost').get('/').text
    if 'h-proj' in t:
        bloco = t[t.index('h-proj'):]
        bloco = bloco[:bloco.index('</section>')]
        checa('class="lista-prop"' in bloco and 'pr-ic' in bloco, 'lista nova de proposições')
        if '9901/2099' in bloco:
            checa(longa not in bloco and 'Continue lendo' in bloco, 'ementa longa resumida com Continue lendo')
    css = open('app/static/portal.css', encoding='utf-8').read()
    checa('.hero.leg{min-height:580px}' in css, 'faixa da Câmara com 580px')
finally:
    db.exe(CM, 'DELETE FROM proposicoes WHERE id=%s', (pid,))
print('=== teste_home_proposicoes ERROS', erros or 'nenhum')
