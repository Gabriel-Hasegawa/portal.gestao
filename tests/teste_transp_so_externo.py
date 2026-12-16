# Transparência só pelo portal externo (14/12/2026). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, sistemas as SIS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
PM = orgaos.por_slug('pm-bora')['banco']
a = TestClient(app, base_url='http://pmbora.localhost'); entrar(a, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
checa('name="so_transp"' in a.get('/admin/sistemas-terceiros').text, 'painel mostra a opção')
antpm = db.cfg(PM, SIS.CHAVE, {})
U = 'https://transp.exemplo.test/cm/'
a.post('/admin/sistemas-terceiros', data={'csrf': tok(a, '/admin/sistemas-terceiros'), 'url_transparencia': U, 'aba_transparencia': 'nova', 'so_transp': '1'})
checa(SIS.conf(PM)['transparencia']['so'], 'opção gravada')
checa('checked> Usar só' in a.get('/admin/sistemas-terceiros').text.replace('"checkbox" name="so_transp" value="1" checked', 'checked'), 'painel mostra marcada')
# 16/12/2026: exceções escolhidas pelo órgão (estagiários, terceirizados, valores das diárias)
a.post('/admin/sistemas-terceiros', data={'csrf': tok(a, '/admin/sistemas-terceiros'), 'url_transparencia': U, 'aba_transparencia': 'nova', 'so_transp': '1',
                                          'manter_estagiarios': '1'})
checa(SIS.conf(PM)['transparencia']['manter'] == ['estagiarios'], f"exceções gravadas: {SIS.conf(PM)['transparencia'].get('manter')}")
checa('name="manter_terceirizados"' in a.get('/admin/sistemas-terceiros').text, 'painel mostra as exceções opcionais')
adm_ = a.get('/admin/sistemas-terceiros').text
checa('href="/admin/pessoal/estagiarios"' in adm_ and 'href="/admin/diarias/valores"' in adm_, 'menu do painel com Pessoal e Valores das diárias (exceções)')
p_ = TestClient(app, base_url='http://pmbora.localhost')
for cam, cod in (('/transparencia/estagiarios', 200), ('/transparencia/estagiarios.csv', 200), ('/transparencia/diarias-valores', 200), ('/transparencia/terceirizados', 302),
                 ('/transparencia/diarias', 302), ('/transparencia/empenhos', 302), ('/transparencia', 302), ('/transparencia/licitacoes', 200)):
    r = p_.get(cam, follow_redirects=False)
    checa(r.status_code == cod, f'pm {cam}: {r.status_code} (esperado {cod})')
# diárias: com valores → página do portal; só o link → direto para a legislação
db.exe(PM, "DELETE FROM diarias_tabelas WHERE inicio >= '2031-01-01'")
tid_ = db.exe(PM, "INSERT INTO diarias_tabelas (inicio, legislacao_link) VALUES ('2031-01-01', 'https://leis.exemplo.test/diarias') RETURNING id")['id']
import app.config as _cfg
_hoje = _cfg.hoje; _cfg.hoje = lambda: __import__('datetime').date(2031, 6, 1)
checa(SIS.diarias_destino(PM) == 'https://leis.exemplo.test/diarias', f'só o link: direto para a legislação ({SIS.diarias_destino(PM)})')
r0 = p_.get('/transparencia/complementares').text
checa('href="https://leis.exemplo.test/diarias" rel="noopener external"' in r0, 'complementares com o link da legislação das diárias')
db.exe(PM, "INSERT INTO diarias_simples (tabela_id, descricao, valor1) VALUES (%s, 'Até 150 km', 50)", (tid_,))
checa(SIS.diarias_destino(PM) == '/transparencia/diarias-valores', 'com valores: página do portal')
_cfg.hoje = _hoje
db.exe(PM, "DELETE FROM diarias_tabelas WHERE id=%s", (tid_,))
r = p_.get('/transparencia/complementares', follow_redirects=False)
checa(r.status_code == 200 and 'href="/transparencia/estagiarios"' in r.text and 'href="/transparencia/licitacoes"' in r.text
      and 'href="/transparencia/terceirizados"' not in r.text and U in r.text, f'informações complementares ({r.status_code})')
hp = p_.get('/').text
if 'id="h-num"' in hp:
    checa('href="/transparencia/complementares"' in hp, 'botão Informações complementares no card de prestação de contas')
else:
    print('aviso: card de prestação de contas não está na página inicial de teste')
mp = p_.get('/mapa-do-site').text
checa('href="/transparencia/estagiarios"' in mp and 'href="/transparencia/terceirizados"' not in mp, 'mapa do site com as exceções')
db.set_cfg(PM, SIS.CHAVE, antpm)
checa(p_.get('/transparencia/complementares', follow_redirects=False).status_code == 302, 'sem a opção, complementares leva à transparência')

CM = next(o for o in orgaos.todos() if o['tipo'] == 'legislativo')
B = CM['banco']; ant = db.cfg(B, SIS.CHAVE, {})
dom = 'cmbora.localhost'
c = TestClient(app, base_url=f'http://{dom}')
h0 = c.get('/').text
SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova', 'so_transp': '1'})
for cam in ('/transparencia', '/transparencia/empenhos', '/transparencia/empenhos.csv', '/transparencia/empenhos.json', '/dados/empenhos.json', '/dados-abertos', '/transparencia/tema/despesas'):
    r = c.get(cam, follow_redirects=False)
    checa(r.status_code == 302 and r.headers.get('location') == U, f'{cam} leva ao portal externo ({r.status_code} {r.headers.get("location")})')
# 14/12/2026: exceções continuam no portal (concursos, relatórios fiscais, licitações, contratos); repasses não
r = c.get('/transparencia/transferencias', follow_redirects=False)
checa(r.status_code == 302 and r.headers.get('location') == U, 'repasses: portal externo')
for cam in ('/transparencia/licitacoes', '/transparencia/contratos', '/transparencia/licitacoes.csv'):
    r = c.get(cam, follow_redirects=False)
    checa(r.status_code == 200, f'{cam}: exceção, continua no portal ({r.status_code} {r.headers.get("location")})')
checa(SIS.trocar_destino('/transparencia/licitacoes', SIS.conf(B)) is None and SIS.trocar_destino('/transparencia/empenhos', SIS.conf(B)), 'menus: exceções não trocam de destino')
h = c.get('/').text
if 'Quanto custa a Câmara' in h:
    i = h.index('Quanto custa a Câmara'); sec = h[i:h.index('</section>', i)]
    checa(f'href="{U}" target="_blank"' in sec and 'Transparência da Câmara' in sec, 'bloco com o botão para o portal externo')
    checa('href="/transparencia"' not in sec and 'Transparência em detalhes' not in sec and sec.count('class="btn') == 1, f'bloco com um só botão: {sec[:600]}')
else:
    print('aviso: bloco Quanto custa a Câmara não está na página inicial de teste')
checas_ = h.count('Despesa com pessoal') == h0.count('Despesa com pessoal')
checa(checas_, 'números do bloco continuam aparecendo')
import re as _re
for cam in ('/', '/mapa-do-site', '/painel'):
    hh = c.get(cam).text
    lk = [m for m in _re.findall(r'href="(/(?:transparencia|dados-abertos|dados/)[^"]*)"', hh) if not SIS.excecao(m)]
    checa(not lk, f'{cam}: nenhum link para a transparência própria {lk[:3]}')
SIS.salvar(B, {'url_transparencia': U, 'aba_transparencia': 'nova'})
checa(c.get('/transparencia', follow_redirects=False).status_code == 200, 'desmarcado: transparência própria volta')
db.set_cfg(B, SIS.CHAVE, ant)
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
