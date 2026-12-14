# Previsão do tempo na região Destaque (14/12/2026). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, catalogo as CAT
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar
erros = []
def checa(c, n):
    if not c: erros.append(n)
for tipo in ('executivo', 'legislativo'):
    L = [k for k, _ in CAT.LAYOUT_PADRAO[tipo]]
    checa(dict(CAT.LAYOUT_PADRAO[tipo])['tempo'] == 'destaque' and L.index('tempo') == L.index('hero') + 1, f'padrão {tipo}: tempo logo depois do banner')
CM = orgaos.por_slug('cm-bora'); B = CM['banco']
sql = open('app/migrations/087_orgao_tempo_destaque.sql', encoding='utf-8').read()
b0 = db.todos(B, "SELECT id, regiao, ordem, visivel FROM blocos WHERE pagina='home'")
try:
    db.exe(B, "UPDATE blocos SET regiao='principal' WHERE pagina='home' AND chave='tempo'")
    db.exe(B, "UPDATE blocos SET visivel=TRUE WHERE pagina='home' AND chave IN ('hero','tempo')")
    db.exe(B, sql)
    bl = db.todos(B, "SELECT chave, regiao FROM blocos WHERE pagina='home' ORDER BY ordem, id")
    ch = [x['chave'] for x in bl]
    checa(dict((x['chave'], x['regiao']) for x in bl).get('tempo') == 'destaque' and ch.index('tempo') == ch.index('hero') + 1, f'migração: tempo logo depois do banner ({ch[:6]})')
    db.exe(B, sql)
    checa([x['chave'] for x in db.todos(B, "SELECT chave FROM blocos WHERE pagina='home' ORDER BY ordem, id")] == ch, 'migração idempotente')
    a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
    h = a.get('/admin/pagina-inicial').text
    checa('sobre a foto do banner' in h, 'painel mostra a previsão no Destaque, sobre a foto')
    checa(a.get('/').status_code == 200 if False else TestClient(app, base_url='http://cmbora.localhost').get('/').status_code == 200, 'página inicial abre')
    # banner oculto: a migração não mexe
    db.exe(B, "UPDATE blocos SET regiao='principal' WHERE pagina='home' AND chave='tempo'")
    db.exe(B, "UPDATE blocos SET visivel=FALSE WHERE pagina='home' AND chave='hero'")
    db.exe(B, sql)
    checa(db.um(B, "SELECT regiao FROM blocos WHERE pagina='home' AND chave='tempo'")['regiao'] == 'principal', 'sem banner visível: continua na área principal')
finally:
    for x in b0:
        db.exe(B, 'UPDATE blocos SET regiao=%s, ordem=%s, visivel=%s WHERE id=%s', (x['regiao'], x['ordem'], x['visivel'], x['id']))
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
