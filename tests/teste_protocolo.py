# Pedido de 16/12/2026: card "Ouvidoria, e-SIC e Protocolo" + Protocolo digital no Fale conosco (PNTP 15.3). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, menus, pntp_auto
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
ident0 = db.cfg(B, 'identidade', {}) or {}
db.exe(B, "UPDATE atalhos SET titulo='Ouvidoria e e-SIC', descricao='Reclame, sugira ou peça informação' WHERE destino='/fale-conosco'")
db.set_cfg(B, 'atalho_protocolo', False)
menus.semear(B, 'executivo')
checa(db.um(B, "SELECT 1 x FROM atalhos WHERE titulo='Ouvidoria, e-SIC e Protocolo' AND descricao='Reclame, peça informação ou abra um protocolo'"), 'card renomeado')
t = anon.get('/fale-conosco').text
checa('Protocolo digital' not in t, 'sem link: sem botão')
c = tok(pm, '/admin/identidade?aba=dados')
dados = {k: ident0.get(k, '') or '' for k, _ in __import__('app.admin', fromlist=['x']).CAMPOS_ID}
dados.update(csrf=c, volta='/admin/identidade?aba=dados', protocolo_url='bora.1doc.com.br/b.php?pg=0wp')
pm.post('/admin/identidade', data=dados)
checa((db.cfg(B, 'identidade') or {}).get('protocolo_url') == 'https://bora.1doc.com.br/b.php?pg=0wp', 'link normalizado')
t = anon.get('/fale-conosco').text
checa('href="https://bora.1doc.com.br/b.php?pg=0wp"' in t and 'Protocolo digital' in t, 'botão no fale conosco')
checa('Ouvidoria, e-SIC e Protocolo' in anon.get('/').text, 'card na home')
from app import config
PM = db.um('bd_portal' if False else B, 'SELECT 1 x') and __import__('app.web', fromlist=['x']).orgao_por_dominio('pmbora.localhost')
med = pntp_auto.medir(PM, config.hoje())
r = med.get('15.3') if isinstance(med, dict) else None
print('15.3:', str(r)[:200])
checas = r and (r.get('ok') if isinstance(r, dict) and 'ok' in r else True)
db.set_cfg(B, 'identidade', ident0)
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
