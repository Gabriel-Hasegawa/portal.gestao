# Pedido de 04/12/2026: aba "Sede" em Dados do órgão (nome do prédio, inauguração, descrição...) que completa o cartão
# da sede na página inicial. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
def secao(h):
    i = h.find('aria-labelledby="h-sede"')
    return h[i:h.index('</section>', i)] if i >= 0 else ''
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
U = '/admin/identidade?aba=sede'
t = pm.get(U).text
checa('sede_predio' in t and 'sede_inaugurada' in t and 'Foto da sede' in t and 'href="/admin/identidade?aba=sede"' in t, 'aba Sede com os campos e a foto')
checa('name="sede_titulo"' not in pm.get('/admin/identidade?aba=dados').text, 'título saiu de Dados e textos')
r = pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_titulo': 'Paço Municipal', 'sede_inaugurada': '1985-03'}, follow_redirects=True)
checa('Inauguração' in r.text and not (db.cfg(PM, 'identidade', {}).get('sede') or {}).get('inaugurada'), 'inauguração inválida recusada')
r = pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_mapa': 'javascript:alert(1)'}, follow_redirects=True)
checa('https://' in r.text and not (db.cfg(PM, 'identidade', {}).get('sede') or {}).get('mapa'), 'mapa sem https recusado')
r = pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_titulo': 'Paço Municipal', 'sede_predio': 'Edifício Prefeito João da Silva',
            'sede_inaugurada': '15/03/1985', 'sede_descricao': 'Construído em 1985, abriga o gabinete e as secretarias.', 'sede_acessibilidade': 'Rampa e banheiro adaptado',
            'sede_mapa': 'https://maps.exemplo.test/bora', 'sede_endereco': ''}, follow_redirects=True)
sd = db.cfg(PM, 'identidade', {}).get('sede') or {}
checa('Identidade salva' in r.text and sd.get('predio') == 'Edifício Prefeito João da Silva' and sd.get('inaugurada') == '15/03/1985', 'dados da sede salvos')
h = secao(anon.get('/').text)
if h:
    checa('Paço Municipal' in h and 'Edifício Prefeito João da Silva' in h and 'abriga o gabinete' in h and '15/03/1985' in h and 'Rampa e banheiro' in h, 'cartão mostra os dados novos')
    checa('href="https://maps.exemplo.test/bora"' in h and 'Como chegar' in h, 'botão Como chegar')
else:
    erros.append('cartão da sede não está na página inicial')
# outro form da identidade não apaga os dados da sede
pm.post('/admin/identidade', data={'csrf': tok(pm, '/admin/identidade?aba=dados'), 'volta': '/admin/identidade?aba=dados', 'nome': db.cfg(PM, 'identidade', {}).get('nome', 'Prefeitura')})
checa((db.cfg(PM, 'identidade', {}).get('sede') or {}).get('predio') == 'Edifício Prefeito João da Silva', 'salvar Dados e textos mantém a sede')
# endereço próprio da sede
pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_titulo': 'Paço Municipal', 'sede_endereco': 'Praça da Matriz, 10'})
h = secao(anon.get('/').text)
checa('Praça da Matriz, 10' in h and 'Como chegar' not in h and 'paco-fatos' not in h, 'campos vazios somem; endereço da sede')
# localização da sede e das unidades (04/12/2026)
r = pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_titulo': 'Paço Municipal', 'sede_posicao': '-50.5, -22.1'}, follow_redirects=True)
checa('fora do Brasil' in r.text, 'sede: coordenadas invertidas recusadas')
pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_titulo': 'Paço Municipal', 'sede_posicao': '-22,1101; -50,5401'})
sd = db.cfg(PM, 'identidade', {}).get('sede') or {}
checa(sd.get('lat') == -22.1101 and sd.get('lon') == -50.5401, 'sede: latitude e longitude salvas')
h = secao(anon.get('/').text)
checa('openstreetmap.org/directions?route=%3B-22.1101%2C-50.5401' in h and 'Como chegar' in h, 'sede: Como chegar pela localização')
checa('value="-22.1101, -50.5401"' in pm.get(U).text, 'sede: localização volta no formulário')
from app import estrutura as E
checa(E.rota_link({'lat': -22.1, 'lon': -50.5}).endswith('%3B-22.100000%2C-50.500000') and E.rota_link({'lat': None, 'lon': None}) == '', 'rota das unidades')
u = db.um(PM, "SELECT slug, nome FROM secretarias WHERE ativo ORDER BY id LIMIT 1") if db.um(PM, "SELECT 1 FROM information_schema.columns WHERE table_name='secretarias' AND column_name='ativo'") else db.um(PM, 'SELECT slug, nome FROM secretarias ORDER BY id LIMIT 1')
if u:
    db.exe(PM, "UPDATE secretarias SET lat=-22.2, lon=-50.6, endereco=COALESCE(NULLIF(endereco,''),'Rua A, 1') WHERE slug=%s", (u['slug'],))
    hu = anon.get(f"/estrutura/{u['slug']}").text
    checa('openstreetmap.org/directions?route=%3B-22.200000%2C-50.600000' in hu and 'Como chegar' in hu and 'Ver no mapa' in hu, 'unidade: Ver no mapa e Como chegar')
    checa('ver no mapa' in anon.get('/estrutura').text, 'lista da estrutura: ver no mapa')
r = pm.post('/admin/identidade', data={'csrf': tok(pm, U), 'bloco': 'sede', 'volta': U, 'sede_titulo': 'Paço Municipal', 'sede_inaugurada': '01/01/0101'}, follow_redirects=True)
checa('data válida' in r.text, 'inauguração com ano impossível recusada')
checa('class="paco-info"' in secao(anon.get('/').text), 'cartão com a lista de informações')
from app import estrutura as E
t0 = {r['tipo'] for r in db.todos(PM, 'SELECT DISTINCT tipo FROM secretarias WHERE ativa AND publicada')}
h = secao(anon.get('/').text)
checa('Sede da Prefeitura' not in h and E.rotulo_botao(PM) in h, 'cartão: sem rótulo extra; botão conforme a Estrutura (' + E.rotulo_botao(PM) + ')')
if not db.um(PM, 'SELECT 1 FROM secretarias LIMIT 1'):
    db.exe(PM, "INSERT INTO secretarias (nome, slug) VALUES ('Unidade A (teste)', 'unidade-a-teste'), ('Unidade B (teste)', 'unidade-b-teste')")
n = db.um(PM, 'SELECT count(*) n FROM secretarias')['n']
if n:
    db.exe(PM, "UPDATE secretarias SET ativa=TRUE, publicada=TRUE, tipo='departamento'")
    checa(E.rotulo_botao(PM) == 'Departamentos' and '>Departamentos</a>' in secao(anon.get('/').text), 'só departamentos')
    db.exe(PM, "UPDATE secretarias SET tipo='secretaria' WHERE id=(SELECT min(id) FROM secretarias)")
    checa(E.rotulo_botao(PM) == ('Secretarias e departamentos' if n > 1 else 'Secretarias'), 'secretarias e departamentos')
else:
    erros.append('sem unidades na base de teste para conferir o botão')
print('ERROS:', len(erros), *erros, sep='\n' if erros else ' ')
