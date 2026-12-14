# Reorganização do painel (14/12/2026): período eleitoral, redes sociais em Dados do órgão, vínculo com parceiros. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, integracao as IG
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
CM = orgaos.por_slug('cm-bora'); B = CM['banco']
mod0 = db.um(db.PLATAFORMA, "SELECT contratado FROM orgao_modulos WHERE orgao_id=%s AND chave='eleicao'", (CM['id'],))
db.exe(db.PLATAFORMA, "UPDATE orgao_modulos SET contratado=TRUE WHERE orgao_id=%s AND chave='eleicao'", (CM['id'],))
exc0 = db.cfg(B, 'parceiros_excluidos', None)
a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
try:
    h = a.get('/admin/').text
    i_est, i_ele, i_adm = h.find('Estrutura organizacional'), h.find('Período eleitoral'), h.find('<summary>Administração</summary>')
    checa(i_ele > i_est > 0 and (i_adm < 0 or i_ele < i_adm), f'período eleitoral logo abaixo de Estrutura ({i_est}, {i_ele}, {i_adm})')
    nav = h[h.find('id="menu-painel"'):h.find('</nav>', h.find('id="menu-painel"'))]
    checa(nav.count('/admin/eleicao"') == 1, 'período eleitoral uma vez só no menu')
    checa('/admin/redes-sociais' not in nav, 'redes sociais fora do menu')
    checa('href="/admin/redes-sociais"' in a.get('/admin/identidade?aba=dados').text, 'aba Redes sociais em Dados do órgão')
    r = a.get('/admin/redes-sociais?aba=outras').text
    checa('Dados e textos' in r and 'Outras redes' in r, 'tela de redes com as abas de Dados do órgão')
    # parceiros
    ps = IG.parceiros(CM)
    if not ps:
        erros.append('banco de teste sem órgão parceiro da Câmara')
    else:
        p = ps[0]
        C = tok(a, '/admin/parceiros')
        a.post('/admin/parceiros', data={'csrf': C, 'id': str(p['id']), 'acao': 'excluir'})
        checa(p['slug'] not in [x['slug'] for x in IG.parceiros(CM)], 'vínculo excluído some dos parceiros')
        h = a.get('/admin/parceiros').text
        checa('Vínculos excluídos' in h and 'Restaurar vínculo' in h, 'tela mostra os excluídos')
        a.post('/admin/parceiros', data={'csrf': tok(a, '/admin/parceiros'), 'id': str(p['id']), 'acao': 'restaurar'})
        checa(p['slug'] in [x['slug'] for x in IG.parceiros(CM)], 'vínculo restaurado')
        checa('Excluir vínculo' in a.get('/admin/parceiros').text, 'botão de excluir')
finally:
    db.set_cfg(B, 'parceiros_excluidos', exc0 or [])
    if mod0:
        db.exe(db.PLATAFORMA, "UPDATE orgao_modulos SET contratado=%s WHERE orgao_id=%s AND chave='eleicao'", (mod0['contratado'], CM['id']))
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
