# Pedido de 04/12/2026: perfis (cidadão, servidor, empresa…) nos serviços em destaque, com cor escolhida no painel;
# quadro "Serviços mais acessados" mostra todos na ordem, com botões de filtro por perfil na cor de cada um.
# Só contra banco de TESTE.
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, menus as MN
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
U = '/admin/servicos-destaque'
db.exe(PM, 'DELETE FROM servicos_destaque')
ps = {p['nome']: p for p in MN.perfis(PM)}
checa(set(ps) >= {'Cidadão', 'Servidor', 'Empresa'}, 'perfis iniciais')
t = pm.get(U).text
checa('id="perfis"' in t and 'name="perfil_id"' in t and 'type="color"' in t, 'tela com perfis e escolha do perfil')
# cor inválida, cor clara (texto escuro) e novo perfil
r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'perfil', 'nome': 'Estudante', 'cor': 'vermelho'}, follow_redirects=True)
checa('escolha a cor' in r.text, 'cor inválida recusada')
r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'perfil', 'nome': 'Estudante', 'cor': '#ffe066', 'ordem': '40'}, follow_redirects=True)
est = db.um(PM, "SELECT * FROM servicos_perfis WHERE nome='Estudante'")
checa(est and est['cor'] == '#FFE066' and 'texto dos botões fica escuro' in r.text, 'perfil com cor clara')
checa(MN.cores_perfil('#FFE066') == {'texto': '#111827', 'tinta': '#1F2937'} and MN.cores_perfil('#1D5FA8')['texto'] == '#FFFFFF', 'contraste das cores')
r = pm.post(U, data={'csrf': tok(pm, U), 'acao': 'perfil', 'id': ps['Servidor']['id'], 'nome': 'Servidor público', 'cor': '#0B6E4F', 'ordem': '20'}, follow_redirects=True)
checa(db.um(PM, 'SELECT cor, nome FROM servicos_perfis WHERE id=%s', (ps['Servidor']['id'],)) == {'cor': '#0B6E4F', 'nome': 'Servidor público'}, 'perfil editado (cor)')
# serviços com perfil, embaralhados pela ordem
for tit, dest, ordem, pf in [('Holerite Online', 'http://holerite.exemplo.test/', 10, ps['Servidor']['id']), ('IPTU', '/servicos', 20, ps['Cidadão']['id']),
                             ('Nota Fiscal Eletrônica', 'https://nfe.exemplo.test/', 30, ps['Empresa']['id']), ('Portal do Servidor', 'https://ps.exemplo.test/', 40, ps['Servidor']['id']),
                             ('Ouvidoria', '/ouvidoria', 50, '')]:
    pm.post(U, data={'csrf': tok(pm, U), 'acao': 'servico', 'titulo': tit, 'destino': dest, 'ordem': ordem, 'ativo': '1', 'perfil_id': pf})
checa(db.um(PM, "SELECT perfil_id FROM servicos_destaque WHERE titulo='IPTU'")['perfil_id'] == ps['Cidadão']['id'], 'serviço com perfil gravado')
checa(db.um(PM, "SELECT perfil_id FROM servicos_destaque WHERE titulo='Ouvidoria'")['perfil_id'] is None, 'serviço sem perfil')
h = anon.get('/').text
i = h.find('id="h-serv"'); sec = h[i:h.find('</section>', i)]
checa('data-serv-filtro' in sec and '>Todos</button>' in sec and '>Servidor público</button>' in sec and '>Empresa</button>' in sec and 'Estudante' not in sec, 'botões só dos perfis em uso')
ordem = re.findall(r'<span class="st">([^<]+)', sec)
checa(ordem[:5] == ['Holerite Online', 'IPTU', 'Nota Fiscal Eletrônica', 'Portal do Servidor', 'Ouvidoria'], 'todos na ordem do painel')
checa(f'data-perfil="{ps["Servidor"]["id"]}" style="--pc:#0B6E4F;--pk:#0B6E4F"' in sec and '(para Servidor público)' in sec, 'serviço na cor do perfil')
checa('--pc:#0B6E4F;--pt:#FFFFFF' in sec, 'botão na cor do perfil')
# excluir perfil: serviços ficam sem perfil
pm.post(U, data={'csrf': tok(pm, U), 'acao': 'excluir_perfil', 'id': ps['Empresa']['id']})
checa(db.um(PM, "SELECT perfil_id FROM servicos_destaque WHERE titulo='Nota Fiscal Eletrônica'")['perfil_id'] is None, 'excluir perfil não apaga o serviço')
# sem nenhum perfil em uso: sem botões
db.exe(PM, 'UPDATE servicos_destaque SET perfil_id=NULL')
h = anon.get('/').text
checa('data-serv-filtro' not in h and 'Holerite Online' in h, 'sem perfil em uso, sem botões')
db.exe(PM, 'DELETE FROM servicos_destaque')
print('ERROS:', erros if erros else 'nenhum')
