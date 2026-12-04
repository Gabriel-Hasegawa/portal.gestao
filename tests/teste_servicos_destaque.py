# Pedido de 04/12/2026: cadastrar no painel serviços fixos para o quadro "Serviços mais acessados" da página inicial
# (Portal do Cidadão, Portal do Servidor…), com ou sem a Carta de Serviços. Só contra banco de TESTE.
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
def secao(h, ident):
    i = h.find(f'aria-labelledby="{ident}"')
    return h[i:h.index('</section>', i)] if i >= 0 else ''
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
U = '/admin/servicos-destaque'
t = pm.get(U).text
checa('Em destaque' in t and 'st-novo' in t and 'Carta: fichas' in t, 'menu Serviços: abas Em destaque e Carta')
checa(pm.get('/admin/menus?aba=servicos', follow_redirects=False).headers.get('location') == '/admin/servicos-destaque', 'endereço antigo leva ao menu Serviços')
checa('href="/admin/servicos-destaque"' in pm.get('/admin/').text and 'Carta de Serviços</span>' not in pm.get('/admin/').text, 'menu lateral: uma entrada Serviços')
checa('Em destaque' in pm.get('/admin/carta').text, 'Carta com as abas do menu Serviços')
r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'titulo': 'Portal do Cidadão', 'destino': 'javascript:alert(1)', 'ativo': '1'}, follow_redirects=True)
checa('Informe o nome' in r.text and not db.um(PM, 'SELECT 1 FROM servicos_destaque'), 'endereço inválido recusado')
for n, (tit, dest) in enumerate([('Portal do Cidadão', 'https://cidadao.exemplo.test/'), ('Portal do Servidor', 'https://servidor.exemplo.test/'), ('Ouvidoria', '/ouvidoria')]):
    r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'titulo': tit, 'destino': dest, 'ordem': str((n + 1) * 10), 'ativo': '1'}, follow_redirects=True)
    checa('Serviço salvo' in r.text, f'salvar {tit}')
h = secao(anon.get('/').text, 'h-serv')
checa(h.index('Portal do Cidadão') < h.index('Portal do Servidor') < h.index('Ouvidoria'), 'fixos na ordem do painel')
checa('href="https://cidadao.exemplo.test/"' in h and 'target="_blank"' in h and 'href="/ouvidoria"' in h, 'externo abre em nova aba; caminho do portal na mesma')
lis = h.count('<li>')
checa(lis == 6 or (lis == 3 and '/servicos/' not in h), f'Carta completa até 6 itens ({lis})')
# ocultar e excluir
sid = db.um(PM, "SELECT id FROM servicos_destaque WHERE titulo='Portal do Servidor'")['id']
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'id': str(sid), 'titulo': 'Portal do Servidor', 'destino': 'https://servidor.exemplo.test/', 'ordem': '20'})
checa('Portal do Servidor' not in secao(anon.get('/').text, 'h-serv'), 'desmarcar ativo tira do quadro')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'excluir_servico', 'id': str(sid)})
checa(not db.um(PM, 'SELECT 1 FROM servicos_destaque WHERE id=%s', (sid,)), 'excluir')
r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'titulo': 'Holerite Online', 'destino': 'http://borasp.dcfiorilli.com.br:8081/sipweb/', 'ordem': '5', 'ativo': '1'}, follow_redirects=True)
checa('Serviço salvo' in r.text and 'href="http://borasp.dcfiorilli.com.br:8081/sipweb/"' in secao(anon.get('/').text, 'h-serv'), 'endereço http:// com porta aceito e aberto em nova aba')
# ícones (04/12/2026)
checa('name="icone" value="carteira"' in pm.get(U).text, 'biblioteca de ícones no cadastro')
s = db.um(PM, "SELECT * FROM servicos_destaque WHERE titulo='Holerite Online'")
h = secao(anon.get('/').text, 'h-serv')
from app.web import ICONES
checa(ICONES['carteira'] in h, 'automático: Holerite ganha o ícone de pagamentos')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'id': str(s['id']), 'titulo': 'Holerite Online', 'destino': s['destino'], 'ordem': '5', 'ativo': '1', 'icone': 'users'})
checa(db.um(PM, 'SELECT icone FROM servicos_destaque WHERE id=%s', (s['id'],))['icone'] == 'users', 'ícone escolhido salvo')
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'id': str(s['id']), 'titulo': 'Holerite Online', 'destino': s['destino'], 'ordem': '5', 'ativo': '1', 'icone': '<script>'})
checa(db.um(PM, 'SELECT icone FROM servicos_destaque WHERE id=%s', (s['id'],))['icone'] == '', 'ícone fora da biblioteca vira automático')
from app import menus as MN
checa(MN.icone_palpite('Saúde') == 'saude' and MN.icone_palpite('IPTU 2ª via') == 'tributos' and MN.icone_palpite('xyz') == 'lista', 'palpites')
print('ERROS:', len(erros), *erros, sep='\n' if erros else ' ')
