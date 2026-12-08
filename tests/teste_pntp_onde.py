# Pedido de 08/12/2026: na Autoavaliação PNTP, cada critério leva ao lugar do painel onde se preenche (mapa de preenchimento),
# e o que o portal ainda não tem aparece na lista "a implementar". Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import pntp as P, pntp_onde as PO
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
rotas = {getattr(x, 'path', '') for x in app.routes if 'GET' in (getattr(x, 'methods', None) or ())}
# todo critério da Prefeitura tem destino; todo link do painel existe
for c in P.criterios('executivo'):
    w = PO.onde(c['id'], 'executivo')
    checa(w['tipo'] in (PO.PAINEL, PO.PRONTO, PO.FALTA), f"{c['id']}: sem destino")
    checa(w['tipo'] != PO.PAINEL or w['links'], f"{c['id']}: painel sem link")
    for u, _ in w['links']:
        checa(u.startswith('/admin/') and ('/_a' + u[6:]) in rotas, f"{c['id']}: link {u} não existe no painel")
for c in P.criterios('legislativo'):
    for u, _ in PO.onde(c['id'], 'legislativo')['links']:
        checa(('/_a' + u[6:]) in rotas, f"{c['id']} (Câmara): link {u} não existe")
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/pntp').text
checa('Mapa de preenchimento' in t, 'tela: mapa de preenchimento')
checa('href="/admin/estrutura/perguntas"' in t and 'Preencher<span class="sr"> o critério 2.7' in t, 'tela: 2.7 leva às perguntas frequentes')
checa('id="a-implementar"' in t and 'Lista da dívida ativa' in t, 'tela: lista a implementar')
checa('Onde preencher:' in t, 'tela: onde preencher em cada critério')
checa(t.count('<tr id="c-') == 96, 'tela: os 96 critérios continuam')
csv = pm.get('/admin/pntp.csv').text
checa('Onde preencher no painel' in csv and 'Ainda não existe no portal: Lista da dívida ativa' in csv, 'CSV: coluna onde preencher')
# menus do painel continuam iguais (nenhum item novo)
checa(pm.get('/admin/').text.count('href="/admin/pntp"') >= 1, 'menu: item da autoavaliação continua')
print('ERROS', erros or 'nenhum')
