# Transparência só no portal externo: painel simplificado e coletas pausadas (14/12/2026). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, sistemas as SIS, painel as P
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar
erros = []
def checa(c, n):
    if not c: erros.append(n)
CM = orgaos.por_slug('cm-bora'); B = CM['banco']
db.exe(db.PLATAFORMA, "UPDATE orgao_modulos SET contratado=TRUE WHERE orgao_id=%s AND chave='bi'", (CM['id'],))
ant = db.cfg(B, SIS.CHAVE, {})
dest0 = db.todos(B, 'SELECT id, destaque, visivel FROM indicadores')
U = 'https://transp.exemplo.test/cm/'
a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
c = TestClient(app, base_url='http://cmbora.localhost')
try:
    SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova'})
    h = a.get('/admin/').text
    checa('Cartões da Transparência' in h and 'Métricas e série histórica' in h, 'sem a opção: menu completo')
    checa(SIS.coleta_ajustada(CM, 'tcesp', {'x': 1}) == {'x': 1}, 'sem a opção: coletas não mudam')
    checa(c.get('/transparencia/concursos', follow_redirects=False).status_code != 302, 'sem a opção: páginas próprias no ar')
    SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova', 'so_transp': '1'})
    h = a.get('/admin/').text
    for t in ('Cartões da Transparência', 'Métricas e série histórica', 'Convênios e parcerias', 'Diárias e verbas'):
        checa(t not in h, f'menu sem {t}')
    checa('Painel de indicadores' in h and 'Emendas impositivas' in h and 'Contas do Prefeito' in h, 'menu mantém o que continua publicado')
    for rota in ('/transparencia/metricas', '/transparencia/planejamento', '/transparencia/sancoes', '/transparencia/renuncia-de-receitas', '/dados/serie-historica.json', '/transparencia'):
        r = c.get(rota, follow_redirects=False)
        checa(r.status_code == 302 and r.headers.get('location') == U, f'{rota} → portal externo ({r.status_code})')
    checa(c.get('/transparencia/concursos', follow_redirects=False).status_code == 200 and 'Concursos e seleções' in h, 'concursos: exceção, continua no portal e no painel')
    checa(c.get('/transparencia/relatorios-fiscais', follow_redirects=False).status_code == 200, 'relatórios fiscais (Siconfi): exceção, continua no portal')
    checa('Planejamento e LRF' in h, 'Planejamento e LRF continua no menu')
    hh = c.get('/').text
    if 'pub-contas' in hh:
        i = hh.find('pub-contas'); k = hh[hh.rfind('<form', 0, i):hh.find('</form>', i)]
        checa(f'value="{U}"' in k and '/transparencia/relatorios-fiscais' in k and 'window.open' in k, 'card Contas públicas: receitas/despesas no portal externo')
    checa(c.get('/painel', follow_redirects=False).status_code == 200, '/painel continua (indicadores do "Acompanhe a gestão")')
    # coletas
    checa(SIS.coleta_ajustada(CM, 'tcesp', {}) is None and SIS.coleta_ajustada(CM, 'fiorilli', {}) is None, 'tcesp e fiorilli pausados')
    checa(SIS.coleta_ajustada(CM, 'financas_camara', {'a': 1}) == {'a': 1} and SIS.coleta_ajustada(CM, 'siconfi', {}) == {}, 'finanças da Câmara e Siconfi continuam')
    checa(SIS.coleta_ajustada(CM, 'govbr', {'bases': ['empenhos', 'transferencias', 'despesas_unidade']}) == {'bases': ['transferencias', 'despesas_unidade']}, 'GOVBR só com o que as finanças da Câmara usam')
    checa(SIS.coleta_ajustada(CM, 'govbr', {'bases': ['empenhos']}) is None, 'GOVBR sem base útil: pausado')
    ch_ibge = [x['chave'] for x in P.CATALOGO if x.get('coletor') == 'ibge']
    tem = [x['chave'] for x in db.todos(B, 'SELECT chave FROM indicadores WHERE chave = ANY(%s)', (ch_ibge,))]
    if tem:
        db.exe(B, 'UPDATE indicadores SET destaque=FALSE')
        checa(SIS.coleta_ajustada(CM, 'ibge', {}) is None, 'IBGE sem destaque: pausado')
        db.exe(B, 'UPDATE indicadores SET destaque=TRUE, visivel=TRUE WHERE chave=%s', (tem[0],))
        checa(SIS.coleta_ajustada(CM, 'ibge', {}) == {}, 'IBGE com destaque: coleta')
    else:
        erros.append('banco de teste sem indicadores do IBGE')
    # painel de indicadores simplificado
    h = a.get('/admin/indicadores').text
    checa('Indicadores publicados' in h and 'aria-label="Áreas do painel"' not in h, 'painel de indicadores só com os publicados')
    if tem:
        checa(db.um(B, 'SELECT nome FROM indicadores WHERE chave=%s', (tem[0],))['nome'] in h, 'destaque listado')
    h = a.get('/admin/indicadores?todos=1').text
    checa('aria-label="Áreas do painel"' in h, 'catálogo completo para trocar destaques')
    checa('aria-label="Áreas do painel"' in a.get('/admin/indicadores?area=edu').text, 'abas do catálogo continuam no modo completo')
    h = a.get('/admin/integracoes').text
    checa('(pausada)' not in h and 'fonte(s) pausada(s)' not in h and all(f'fonte={x}"' not in h for x in SIS.pausadas(CM)), 'integrações: pausadas ocultas, sem aviso')
finally:
    SIS.salvar(B, {}) if not ant else None
    db.set_cfg(B, SIS.CHAVE, ant)
    for x in dest0:
        db.exe(B, 'UPDATE indicadores SET destaque=%s, visivel=%s WHERE id=%s', (x['destaque'], x['visivel'], x['id']))
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
