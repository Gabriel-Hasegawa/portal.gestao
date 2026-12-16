# Pedido de 16/12/2026: prefeito(a) e vice atuais + galeria de prefeitos (com importação da página do portal antigo).
# Nomes FICTÍCIOS e site antigo SIMULADO (httpx.MockTransport). Só contra banco de TESTE.
import io, os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app import db, portal_antigo as PA, governantes as GV
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
cm = TestClient(app, base_url='http://cmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, 'DELETE FROM governantes')

t = pm.get('/admin/estrutura/governo').text
checa('Prefeito, vice e galeria' in t and 'não cadastrado' in t, 'tela vazia')
checa('/admin/estrutura/governo' in pm.get('/admin/estrutura').text, 'aba na lista de unidades')
# cadastro manual: prefeito atual e vice
c = tok(pm, '/admin/estrutura/governo?novo=prefeito')
r = pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'salvar', 'cargo': 'prefeito', 'nome': 'Fulano Ficticio', 'inicio': '2025-01-01', 'fim': '2028-12-31',
            'partido': 'PXX', 'email': 'prefeito@pmbora.test', 'bio': 'Nasceu na cidade.'}, follow_redirects=False)
checa(r.status_code == 303, f'salva prefeito ({r.status_code})')
c = tok(pm, '/admin/estrutura/governo?novo=vice')
pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'salvar', 'cargo': 'vice', 'nome': 'Beltrana Ficticia', 'inicio': '2025-01-01'})
c = tok(pm, '/admin/estrutura/governo?novo=prefeito')
r = pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'salvar', 'cargo': 'prefeito', 'nome': 'Data Errada', 'inicio': '2020-01-01', 'fim': '2019-01-01'}, follow_redirects=True)
checa('Não salvo' in r.text and not db.um(B, "SELECT 1 x FROM governantes WHERE nome='Data Errada'"), 'fim antes do início recusado')
c = tok(pm, '/admin/estrutura/governo?novo=chefe_gabinete')
pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'salvar', 'cargo': 'chefe_gabinete', 'nome': 'Sicrano Chefe Ficticio', 'inicio': '2025-08-01', 'ato': 'Portaria de teste'})
at = GV.atuais(B)
checa(at['chefe_gabinete'] and at['chefe_gabinete']['nome'] == 'Sicrano Chefe Ficticio', 'chefe de gabinete')
checa(at['prefeito'] and at['prefeito']['nome'] == 'Fulano Ficticio' and at['vice'] and at['vice']['nome'] == 'Beltrana Ficticia', 'atuais')

# importação da galeria do portal antigo (site simulado)
png = io.BytesIO(); Image.new('RGB', (40, 50), (200, 30, 30)).save(png, 'PNG')
CARD = '''<div class="gpf_prefeito"><a href="/portal/galeria-de-prefeitos/{i}/x"><div class="gpf_cont_prefeito"><div class="gpf_area_img_prefeito">
<img class="imgcentraliza" src="/fotos/{i}.jpg" alt="Prefeito"></div><div class="gpf_area_info_prefeito"><div class="gpf_nome gpf_titulo">{nome}</div>
<div class="gpf_atuacao gpf_info">período de atuação</div><div class="gpf_periodo_atuacao gpf_info"><span>{ini}</span>
<span class="swfa fas fa-arrows-alt-h"></span><span>{fim}</span></div></div></div></a></div>'''
PAG = '<html><body>' + CARD.format(i=2, nome='Ciclano Antigo', ini='01/01/2017', fim='31/12/2020') + CARD.format(i=1, nome='Joana D&#39;Antiga', ini='31/03/1969', fim='31/03/1973') + '</body></html>'
def site(req):
    if req.url.path == '/portal/galeria-de-prefeitos/':
        return httpx.Response(200, headers={'content-type': 'text/html; charset=utf-8'}, content=PAG.encode())
    if req.url.path.startswith('/fotos/'):
        return httpx.Response(200, headers={'content-type': 'image/png'}, content=png.getvalue())
    return httpx.Response(404)
PA.TRANSPORTE = httpx.MockTransport(site)
PA.publico = lambda h: True
PA.dormir = lambda s: None
c = tok(pm, '/admin/estrutura/governo')
r = pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'importar', 'url': 'https://www.antigo-ficticio.test/portal/galeria-de-prefeitos/'}, follow_redirects=True)
checa('2 mandato(s) importado(s)' in r.text, 'importa 2')
j = db.um(B, "SELECT * FROM governantes WHERE nome='Joana D''Antiga'")
checa(j and str(j['inicio']) == '1969-03-31' and str(j['fim']) == '1973-03-31' and j['foto'].startswith('/midia/'), 'datas e foto importadas')
c = tok(pm, '/admin/estrutura/governo')
r = pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'importar', 'url': 'https://www.antigo-ficticio.test/portal/galeria-de-prefeitos/'}, follow_redirects=True)
checa('0 mandato(s) importado(s)' in r.text and '2 já estava' in r.text, 'reimportar não duplica')
c = tok(pm, '/admin/estrutura/governo')
r = pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'importar', 'url': 'https://www.antigo-ficticio.test/outra/'}, follow_redirects=True)
checa('Importação:' in r.text, 'página sem galeria avisa')

# portal
p = anon.get('/galeria-de-prefeitos')
checa(p.status_code == 200 and 'Ciclano Antigo' in p.text and 'Fulano Ficticio' in p.text and 'em exercício' in p.text and 'Beltrana Ficticia' in p.text, f'galeria pública ({p.status_code})')
checa(p.text.index('Fulano Ficticio') < p.text.index('Ciclano Antigo') < p.text.index('Joana'), 'ordem do mais recente')
e = anon.get('/estrutura').text
checa('Prefeito(a), vice e chefe de gabinete' in e and 'Fulano Ficticio' in e and '/galeria-de-prefeitos' in e, 'bloco na estrutura')
checa(cm.get('/galeria-de-prefeitos').status_code == 404, 'câmara sem galeria')
checa('Sicrano Chefe Ficticio' in e and 'Sicrano Chefe Ficticio' in p.text, 'chefe no portal')
gab = db.um(B, "SELECT slug FROM secretarias WHERE tipo='gabinete' AND publicada AND ativa LIMIT 1")
if gab:
    checa('Sicrano Chefe Ficticio' in anon.get(f"/estrutura/{gab['slug']}").text, 'chefe na página do gabinete')


# apagar
g = db.um(B, "SELECT id FROM governantes WHERE nome='Ciclano Antigo'")
c = tok(pm, f"/admin/estrutura/governo?id={g['id']}")
pm.post('/admin/estrutura/governo', data={'csrf': c, 'acao': 'apagar', 'id': g['id']})
checa(not db.um(B, "SELECT 1 x FROM governantes WHERE nome='Ciclano Antigo'"), 'apaga')
db.exe(B, 'DELETE FROM governantes')
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
