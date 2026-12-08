# Pedido de 08/12/2026: política de backup no console da gestão (completo a cada N dias, incremental diário, guarda M
# completos), entregue aos nós junto com as licenças. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, backup_politica as BP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
p = BP.atual(db.PLATAFORMA)
checa(p['dias_completo'] == 30 and p['completos'] == 3, 'padrão: completo a cada 30 dias, guarda 3')
g = TestClient(app, base_url='http://gestao.localhost')
entrar(g, 'gestor@gestao.localhost', 'gestor123', 'gestorforte1234', prefixo='')
t = g.get('/backup').text
checa('Backup completo a cada (dias)' in t and 'value="30"' in t and 'Guarda 3 completos' in t, 'tela: política e explicação')
checa('href="/backup"' in g.get('/').text, 'menu do console: Backup')
r = g.post('/backup', data={'csrf': tok(g, '/backup'), 'dias_completo': '0', 'completos': '3'}, follow_redirects=True)
checa('Não gravado' in r.text and BP.atual(db.PLATAFORMA)['dias_completo'] == 30, 'recusa 0 dias')
r = g.post('/backup', data={'csrf': tok(g, '/backup'), 'dias_completo': '15', 'completos': '4'}, follow_redirects=True)
p = BP.atual(db.PLATAFORMA)
checa('Política de backup gravada' in r.text and p['dias_completo'] == 15 and p['completos'] == 4, 'grava a política')
checa(BP.para_no() == {'dias_completo': 15, 'completos': 4}, 'entrega aos nós')
# lado do nó: valida o que recebe
checa(BP.validar({'dias_completo': 999, 'completos': 3})[1], 'nó recusa valor fora do limite')
checa(BP.validar({'dias_completo': '30', 'completos': '3'}) == ({'dias_completo': 30, 'completos': 3}, []), 'validação aceita texto numérico')
import inspect
from app import licenca
checa("'backup': backup_politica.para_no()" in inspect.getsource(licenca.entregar), 'licenças levam a política')
checa('guardar_no' in inspect.getsource(licenca.puxar), 'nó grava a política recebida')
BP.salvar({'dias_completo': 30, 'completos': 3}, 'teste', db.PLATAFORMA)
print('ERROS', erros or 'nenhum')
