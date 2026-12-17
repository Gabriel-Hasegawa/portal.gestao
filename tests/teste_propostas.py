# 17/12/2026: propostas comerciais (console + link no portal de demonstração). Só contra banco de TESTE.
import os, sys, re, time
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, propostas as PR
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok, ligar_email_teste, CAIXA
erros = []
def checa(c, n):
    if not c: erros.append(n)
db.exe(db.PLATAFORMA, 'DELETE FROM propostas')
con = TestClient(app, base_url='http://gestao.localhost')
r = entrar(con, 'gestor@gestao.localhost', 'gestor123', 'gestorforte1234', prefixo='')
if 'Sair' not in r.text:
    entrar(con, 'gestor@gestao.localhost', 'gestorforte1234', prefixo='')
checa('Propostas comerciais' in con.get('/propostas').text, 'tela de propostas')
checa('/propostas' in con.get('/').text, 'menu do console')
demo = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
def salvar(**d):
    return con.post('/propostas', data=dict(csrf=tok(con, '/propostas/nova'), **d), follow_redirects=True)
r = salvar(titulo='Portal completo', cliente='Prefeitura de Teste', demo_orgao_id=str(demo['id']))
cli_no = db.um(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE no_id IS NOT NULL LIMIT 1')
if cli_no:
    t = con.get('/propostas/nova').text
    checa(f'value="{cli_no["id"]}"' not in t.split('name="demo_orgao_id"')[1].split('</select>')[0], 'cliente em outra VPS fora da lista')
    r2 = salvar(titulo='X', cliente='Y', demo_orgao_id=str(cli_no['id']), descricao_0='Serviço', valor_0='10')
    checa('Não salvo' in r2.text, 'cliente em outra VPS recusado como demonstração')
checa('Não salvo' in r.text and 'serviço' in r.text, 'exige ao menos um serviço')
r = salvar(titulo='Portal completo', cliente='Prefeitura de Teste', cliente_tipo='executivo', contato_nome='Maria', contato_email='maria@teste.test',
           demo_orgao_id=str(demo['id']), validade='2027-01-31', texto='Primeiro parágrafo.\n\nSegundo parágrafo.', condicoes='Implantação em 30 dias.',
           avisar_email='vendas@teste.test', modulo_0='transp', valor_0='1.500,00', cobranca_0='mensal',
           descricao_1='Implantação e migração', valor_1='3000', cobranca_1='unica', descricao_2='', valor_2='')
p = db.um(db.PLATAFORMA, "SELECT * FROM propostas WHERE titulo='Portal completo'")
checa(p and len(p['itens']) == 2 and p['itens'][0]['descricao'] and p['itens'][1]['cobranca'] == 'unica', f'proposta salva {p and p["itens"]}')
checa(p and len(p['codigo']) >= 20, 'código longo')
checa('Proposta criada' in r.text and f"/proposta/{p['codigo']}" in r.text, 'link na tela')
tot = PR.totais(p['itens'])
checa(float(tot['mensal']) == 1500 and float(tot['unica']) == 3000, f'totais {tot}')
# envio por e-mail
ligar_email_teste()
r = con.post('/propostas', data=dict(csrf=tok(con, f"/propostas/{p['id']}"), id=str(p['id']), acao='enviar'), follow_redirects=True)
m = [x for x in CAIXA if x['To'] == 'maria@teste.test']
checa(m and p['codigo'] in m[-1].get_body(preferencelist=('plain',)).get_content(), 'e-mail com o link')
h = m[-1].get_body(preferencelist=('html',)).get_content() if m else ''
from app import propostas as _P
vd = _P.visual_demo(demo)
checa(p['codigo'] in h and vd['cor'] in h and vd['dest'] in h and 'Prefeitura de Teste' in h and 'R$ 1.500,00' in h, 'e-mail em HTML no padrão do portal de demonstração')
checa('enviada' in r.text.lower(), 'situação enviada')
# página da proposta no portal de demonstração
cli = TestClient(app, base_url='http://pmbora.localhost')
r = cli.get(f"/proposta/{p['codigo']}")
checa(r.status_code == 200 and 'Prefeitura de Teste' in r.text and 'Segundo parágrafo' in r.text and 'Conhecer o portal' in r.text, f'página da proposta {r.status_code}')
checa('noindex' in r.headers.get('x-robots-tag', ''), 'fora dos buscadores')
checa(cli.get('/proposta/codigo-que-nao-existe').status_code == 404, 'código errado: 404')
checa(TestClient(app, base_url='http://cmbora.localhost').get(f"/proposta/{p['codigo']}").status_code == 404, 'só no portal de demonstração escolhido')
checa(cli.post(f"/proposta/{p['codigo']}/lida").status_code == 204, 'leitura registrada')
cli.post(f"/proposta/{p['codigo']}/lida")
time.sleep(1.5)
cli.get('/'); cli.get('/legislacao'); cli.get('/transparencia')
time.sleep(0.5)
R = PR.resumo(p['id'])
checa(R['aberturas'] == 1 and R['lida_em'] and R['visitantes'] == 1, f'acompanhamento {R["aberturas"]} {R["lida_em"]} {R["visitantes"]}')
checa(R['paginas'] >= 2 and R['situacao'] == 'explorou', f"páginas visitadas {R['paginas']} {R['secoes']}")
checa(len([e for e in R['eventos'] if e['tipo'] == 'lida']) == 1, 'leitura conta uma vez por pessoa')
checa(any(x['To'] == 'vendas@teste.test' for x in CAIXA), 'aviso de leitura por e-mail')
# outra pessoa
c2 = TestClient(app, base_url='http://pmbora.localhost'); c2.get(f"/proposta/{p['codigo']}")
checa(PR.resumo(p['id'])['visitantes'] == 2, 'segunda pessoa')
# visitante sem proposta não é rastreado
n = db.um(db.PLATAFORMA, 'SELECT count(*) n FROM proposta_eventos')['n']
TestClient(app, base_url='http://pmbora.localhost').get('/legislacao'); time.sleep(0.3)
checa(db.um(db.PLATAFORMA, 'SELECT count(*) n FROM proposta_eventos')['n'] == n, 'sem o link, nada é registrado')
# prévia do console não conta
con2 = TestClient(app, base_url='http://pmbora.localhost')
checa('Prévia' not in con2.get(f"/proposta/{p['codigo']}?previa=1").text, 'prévia só para gestor logado')
t = con.get(f"/propostas/{p['id']}").text
checa('Seções visitadas' in t and 'Legislação' in t and 'Explorou o portal' in t, 'tela de acompanhamento')
checa('Portal completo' in con.get('/propostas').text, 'lista')
r = con.post('/propostas', data=dict(csrf=tok(con, f"/propostas/{p['id']}"), id=str(p['id']), acao='apagar'), follow_redirects=True)
checa(not PR.uma(p['id']) and cli.get(f"/proposta/{p['codigo']}").status_code == 404, 'apagada')
print('ERROS', erros)
