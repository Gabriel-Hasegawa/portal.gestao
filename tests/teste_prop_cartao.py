# Cartão de proposição em todo o portal da Câmara (11/12/2026). Só banco de TESTE.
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
c = TestClient(app, base_url='http://cmbora.localhost')
longa = 'Requer informações ' + 'sobre a manutenção das estradas rurais do município e o cronograma de obras, ' * 4
v = db.um(CM, 'SELECT id, nome FROM vereadores ORDER BY id LIMIT 1')
pid = db.um(CM, "INSERT INTO proposicoes (tipo, numero, ano, autor, ementa, situacao) VALUES ('Requerimento', 9902, 2099, %s, %s, 'Aprovado') RETURNING id", (v['nome'] if v else 'Teste', longa))['id']
try:
    t = c.get('/proposicoes').text
    checa('lista-prop' in t and '9902/2099' in t and 'Continue lendo' in t and longa not in t, 'lista geral com cartões')
    checa('<table><caption class="sr">Proposições' not in t, 'tabela antiga na lista geral')
    if v:
        tv = c.get(f'/vereador/{v["id"]}').text
        if '9902/2099' in tv:
            checa('lista-prop' in tv and 'Continue lendo' in tv, 'perfil do vereador com cartões')
    th = c.get('/').text
    checa('lista-prop' in th, 'página inicial com cartões')
finally:
    db.exe(CM, 'DELETE FROM proposicoes WHERE id=%s', (pid,))
print('=== teste_prop_cartao ERROS', erros or 'nenhum')
