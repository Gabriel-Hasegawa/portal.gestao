# Governo digital (09/12/2026, PNTP 15.5): vincular o ato da Legislação. Dados FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, config, pntp_auto as PA, governo_digital as GD
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
O = orgaos.por_slug('pm-bora'); B = O['banco']
ant = db.cfg(B, GD.CHAVE, None)
db.set_cfg(B, GD.CHAVE, {})
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE '%%(exemplo gd)%%'")
lid = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, ementa, origem) VALUES ('Decreto','9891',2024,'Regulamenta a Lei Federal nº 14.129/2021, Governo Digital (exemplo gd)','cadastro') RETURNING id")['id']
a = TestClient(app, base_url='http://pmbora.localhost'); entrar(a, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')
r = PA.medir(dict(O), config.hoje())['15.5']
checa(r.get('itens') and not any(r['itens'].values()) and '/admin/governo-digital' in r['link'], f'sem norma: 15.5 pendente ({r})')
t = a.get('/admin/governo-digital').text
checa('Decreto nº 9891/2024' in t and 'Usar este ato' in t and 'data-ato-busca' in t, 'painel sugere o ato e tem a busca na Legislação')
a.post('/admin/governo-digital', data={'csrf': tok(a, '/admin/governo-digital'), 'acao': 'usar', 'legislacao_id': str(lid)})
checa(GD.ato(B) and GD.ato(B)['id'] == lid, 'ato vinculado')
r = PA.medir(dict(O), config.hoje())['15.5']
checa(r.get('itens') and all(r['itens'].values()) and r['link'] == f'/legislacao/{lid}', f'vinculado: 15.5 atendido ({r})')
s = pub.get('/servicos')
checa(s.status_code != 200 or (f'href="/legislacao/{lid}"' in s.text and 'Lei Federal nº 14.129/2021' in s.text), 'Carta de Serviços mostra a norma')
a.post('/admin/governo-digital', data={'csrf': tok(a, '/admin/governo-digital'), 'legislacao_id': '', 'norma_nome': '', 'norma_url': ''})
checa(not GD.norma(B)[0], 'tirar o vínculo')
checa('/admin/governo-digital' in a.get('/admin/legislacao').text, 'atalho na Legislação do painel')
db.exe(B, 'DELETE FROM legislacao WHERE id=%s', (lid,))
db.set_cfg(B, GD.CHAVE, ant)
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
