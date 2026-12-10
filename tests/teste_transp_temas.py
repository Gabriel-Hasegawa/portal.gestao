# Transparência por assunto (10/12/2026): cartões agrupados e painel de cada assunto. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
erros = []
def checa(c, n):
    if not c: erros.append(n)
pm = TestClient(app, base_url='http://pmbora.localhost'); cm = TestClient(app, base_url='http://cmbora.localhost')
t = pm.get('/transparencia').text
for s in ('pessoal', 'compras', 'diarias', 'despesas'):
    checa(f'href="/transparencia/tema/{s}' in t, f'cartão do assunto {s}')
for h in ('/transparencia/licitacoes"', '/transparencia/contratos"', '/transparencia/servidores"', '/transparencia/diarias-valores"', '/transparencia/sancoes"'):
    checa(f'class="transp-cartao" href="{h}' not in t, f'{h} não tem mais cartão próprio')
checa('href="/transparencia/metricas' in t and 'href="/dados-abertos"' in t, 'métricas e dados abertos continuam com cartão')
r = pm.get('/transparencia/tema/compras')
checa(r.status_code == 200 and all(h in r.text for h in ('href="/transparencia/licitacoes"', '/transparencia/licitacoes.csv"', '/transparencia/contratos.json"', 'href="/transparencia/sancoes"', 'href="/transparencia/plano-de-contratacoes"')),
      'painel de Licitações e contratos: tela, CSV, JSON e áreas relacionadas')
checa('class="kpis"' in r.text and 'Outros assuntos' in r.text, 'painel com números e outros assuntos')
checa(pm.get('/transparencia/tema/xyz').status_code == 404, 'assunto inexistente: 404')
b = pm.get('/transparencia/licitacoes').text
checa('href="/transparencia/tema/compras">Licitações e contratos</a>' in b, 'migalha da base passa pelo assunto')
c = cm.get('/transparencia').text
checa('/transparencia/tema/diarias' in c or '/transparencia/diarias-camara' in c, 'Câmara: diárias na Transparência')
checa(cm.get('/transparencia/tema/compras').status_code == 200, 'Câmara: painel de licitações e contratos')
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
