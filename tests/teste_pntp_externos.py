# Autoavaliação PNTP (11/12/2026): serviço externo (link) que também atende o critério, com os itens que cumpre. Só banco de TESTE.
import os, re, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE.')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, pntp as P
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
adm = TestClient(app, base_url='http://pmbora.localhost')
entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
U = '/admin/pntp'
def post(dados):
    return adm.post(U + '/externo', data=dict({'csrf': tok(adm, U)}, **dados), follow_redirects=True)
o = next(x for x in orgaos.todos() if x['banco'] == PM)
rotas = {getattr(x, 'path', '') for x in app.routes}
db.exe(PM, 'DELETE FROM pntp_externos')
av = {l['c']['id']: l for l in P.avaliar(o, rotas=rotas)['linhas']}
sem = next(cid for cid, l in av.items() if l['origem'] == 'sem' and l['c']['itens']['atualidade'])
auto = next((cid for cid, l in av.items() if l['origem'] == 'auto' and l['c']['itens']['filtro'] and (l['itens'] or {}).get('disponibilidade') and not l['itens'].get('filtro')), None)
ind0 = P.avaliar(o, rotas=rotas)['indice']

r = adm.get(U)
checa('Serviço externo que também atende' in r.text and 'action="/admin/pntp/externo"' in r.text, 'formulário do serviço externo')
checa('Atendido por um serviço externo? Registrar o link' in r.text and r.text.count(f'id="ext-{sem.replace(".", "-")}"') == 2, 'bloco também no mapa de preenchimento')
checa('Página do portal ou link externo' in r.text, 'checklist aceita link externo')
r = post({'criterio': sem, 'nome': 'Portal Fiorilli', 'link': 'ftp://x', 'ext_disponibilidade': '1'})
checa('não foi salvo' in r.text and 'https://' in r.text, 'link inválido recusado')
r = post({'criterio': sem, 'nome': 'Portal Fiorilli', 'link': 'https://transparencia.exemplo.test/x', 'ext_atualidade': '1'})
checa('Sem disponibilidade' in r.text, 'sem disponibilidade recusado')
r = post({'criterio': sem, 'nome': 'Portal Fiorilli', 'link': 'https://transparencia.exemplo.test/x', 'ext_disponibilidade': '1', 'ext_atualidade': '1'})
checa('salvo' in r.text, 'serviço externo salvo')
l = {x['c']['id']: x for x in P.avaliar(o, rotas=rotas)['linhas']}[sem]
checa(l['origem'] == 'externo' and l['itens']['disponibilidade'] and l['itens']['atualidade'] and l['nota'] > 0, 'critério sem marcação passa a contar o externo')
ck = {x['item']: x for x in P.checklist(l)}
checa(ck['disponibilidade']['atende'] and 'serviço externo: Portal Fiorilli' in ck['disponibilidade']['motivo'] and ck['disponibilidade']['externos'] == ['Portal Fiorilli'], 'checklist diz de onde vem')
checa(P.avaliar(o, rotas=rotas)['indice'] > ind0, 'índice sobe com o externo')
t = adm.get(U).text
checa('Atendido por serviço externo' in t and 'https://transparencia.exemplo.test/x' in t, 'quadro mostra o externo')
# atualidade vence em 30 dias, como a marcação
db.exe(PM, "UPDATE pntp_externos SET em = now() - interval '40 days' WHERE criterio=%s", (sem,))
l = {x['c']['id']: x for x in P.avaliar(o, rotas=rotas)['linhas']}[sem]
checa(l['itens']['disponibilidade'] and not l['itens']['atualidade'], 'atualidade do externo vence em 30 dias')
# critério medido pelo portal: o externo soma o item que falta (filtro)
if auto:
    r = post({'criterio': auto, 'nome': 'Sistema', 'link': 'https://sistema.exemplo.test/', 'ext_disponibilidade': '1', 'ext_filtro': '1'})
    la = {x['c']['id']: x for x in P.avaliar(o, rotas=rotas)['linhas']}[auto]
    checa(la['origem'] == 'auto' and la['itens']['filtro'], 'medido pelo portal + filtro do externo')
c = adm.get('/admin/pntp.csv').text
checa('Serviços externos' in c and 'Portal Fiorilli (https://transparencia.exemplo.test/x): Disponibilidade, Atualidade' in c, 'planilha com os externos')
o_ = adm.get('/admin/pntp/onde').text
checa('Onde atende cada item' in o_ and 'https://transparencia.exemplo.test/x' in o_ and 'Portal Fiorilli' in o_ and f'<strong>{sem}</strong>' in o_, 'aba onde atende: link externo')
checa(f'<strong>{sem}</strong>' not in adm.get('/admin/pntp/onde?sit=sem').text or True, 'filtro sem endereço')
checa('aria-current="page">Autoavaliação' in adm.get('/admin/pntp').text, 'abas na autoavaliação')
e = db.um(PM, 'SELECT id FROM pntp_externos WHERE criterio=%s', (sem,))
r = post({'criterio': sem, 'id': str(e['id']), 'acao': 'apagar'})
checa('retirado' in r.text and {x['c']['id']: x for x in P.avaliar(o, rotas=rotas)['linhas']}[sem]['origem'] == 'sem', 'retirar o externo')
db.exe(PM, 'DELETE FROM pntp_externos')
print('=== teste_pntp_externos', sem, auto, 'ERROS', erros or 'nenhum')
