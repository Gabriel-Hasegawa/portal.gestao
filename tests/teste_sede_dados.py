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
print('ERROS:', len(erros), *erros, sep='\n' if erros else ' ')
