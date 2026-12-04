# Pedido de 04/12/2026: cadastro manual de licitações no painel, escolha das fontes publicadas (manual, PNCP, ambos e o
# sistema de compras), página abrindo nas em aberto (demais pelo filtro) e ano real dos processos do sistema de compras.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, legis_arquivos as LA, licitacoes as L
from app.coletores import pncp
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
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'x' * 2000
db.exe(PM, 'DELETE FROM licitacoes')
db.exe(PM, "DELETE FROM config WHERE chave=%s", (L.CHAVE,))
agora = datetime.now()
ins = "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto, situacao, data, valor, encerramento) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
db.exe(PM, ins, ('pncp:1', 'pncp', 2026, 'P-ABERTA', 'Pregão - Eletrônico', 'Objeto PNCP aberto', 'Divulgada no PNCP', agora.date(), 1000, agora + timedelta(days=5)))
db.exe(PM, ins, ('pncp:2', 'pncp', 2026, 'P-VENCIDA', 'Pregão - Eletrônico', 'Objeto PNCP vencido', 'Divulgada no PNCP', agora.date(), 2000, agora - timedelta(days=5)))
db.exe(PM, ins, ('fio:1', 'fiorilli', 2026, '000407/25', 'Pregão Eletrônico', 'Objeto sistema em andamento', 'Em Andamento', None, 100000000, None))
db.exe(PM, ins, ('fio:2', 'fiorilli', 2026, '000010/26', 'Dispensa', 'Objeto sistema homologado', 'Homologada', '2026-02-01', 500, None))

t = pm.get('/admin/licitacoes').text
checa('Cadastrar licitação' in t and 'href="/admin/licitacoes"' in pm.get('/admin/').text, 'tela e item do menu')
checa('Registros por fonte' in t and 'Sistema de compras (Fiorilli)' in t, 'resumo por fonte')
N = '/admin/licitacoes/nova'
fim = (agora + timedelta(days=10)).strftime('%Y-%m-%dT%H:%M')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Pregão Eletrônico', 'numero': '012/2026', 'ano': '2026', 'situacao': 'Aberta',
            'objeto': 'Aquisição de merenda escolar', 'data': agora.date().isoformat(), 'encerramento': fim, 'valor': '125.000,50'},
            files={'arquivo': ('edital.pdf', PDF, 'application/pdf')}, follow_redirects=True)
x = db.um(PM, "SELECT * FROM licitacoes WHERE fonte='manual' AND numero='012/2026'")
checa(x and 'Licitação cadastrada' in r.text and str(x['valor']) == '125000.50' and x['situacao'] == 'Aberta' and x['encerramento'], 'cadastro manual')
checa(x and LA.local(x['link']) and anon.get(x['link']).content == PDF, 'edital guardado no portal')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Concorrência Eletrônica', 'numero': '003/2025', 'ano': '2025', 'situacao': 'Homologada',
            'objeto': 'Construção da creche', 'valor': '5204460,34', 'link': 'https://compras.exemplo.test/edital/3'}, follow_redirects=True)
checa('Licitação cadastrada' in r.text, 'cadastro manual encerrado com link')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Pregão Eletrônico', 'numero': '012/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Outra coisa'}, follow_redirects=True)
checa('já está cadastrada' in r.text, 'duplicado recusado')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Dispensa', 'numero': '9/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Objeto qualquer', 'valor': 'abc'}, follow_redirects=True)
checa('valor estimado inválido' in r.text, 'valor inválido recusado')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Dispensa', 'numero': '9/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Objeto qualquer', 'link': 'javascript:alert(1)'}, follow_redirects=True)
checa('link do edital' in r.text, 'link perigoso recusado')

# sem escolha: todas as fontes, abrindo nas em aberto
p = anon.get('/transparencia/licitacoes').text
checa('Aquisição de merenda escolar' in p and 'Objeto PNCP aberto' in p and 'Objeto sistema em andamento' in p, 'em aberto das três fontes')
checa('Objeto PNCP vencido' not in p and 'Objeto sistema homologado' not in p and 'Construção da creche' not in p, 'encerradas fora da abertura')
checa('licitação(ões) em aberto' in p and 'name="situacao"' in p and 'Edital ↗' in p, 'contagem, filtro de situação e link do edital')
p = anon.get('/transparencia/licitacoes?situacao=todas').text
checa('Construção da creche' in p and 'Objeto PNCP vencido' in p and 'Objeto sistema homologado' in p, 'todas pelo filtro')
p = anon.get('/transparencia/licitacoes?situacao=encerradas').text
checa('Construção da creche' in p and 'Aquisição de merenda escolar' not in p, 'encerradas pelo filtro')
# ano real do sistema de compras (000407/25 → 2025)
p = anon.get('/transparencia/licitacoes?situacao=todas&ano=2025').text
checa('Objeto sistema em andamento' in p and 'Construção da creche' in p and 'Objeto sistema homologado' not in p, 'ano do processo pelo número')
checa('<option value="2025"' in p, 'ano 2025 nas opções')

# publicar só manual e PNCP: o sistema de compras sai da página e do total
r = pm.post('/admin/licitacoes/publicar', data={'csrf': tok(pm, '/admin/licitacoes'), 'fonte_manual': '1', 'fonte_pncp': '1'}, follow_redirects=True)
checa('passa a mostrar' in r.text and L.publicadas(PM) == ['manual', 'pncp'], 'escolha salva')
p = anon.get('/transparencia/licitacoes?situacao=todas').text
checa('Objeto sistema' not in p and '5.332.460,84' in p, 'sem o sistema de compras, total correto')
checa('name="fonte"' in p and 'Sistema de compras da Prefeitura' not in p, 'filtro de fonte só com as publicadas')
p = anon.get('/transparencia/licitacoes?situacao=todas&fonte=pncp').text
checa('Objeto PNCP aberto' in p and 'Construção da creche' not in p, 'filtro por fonte')
c = anon.get('/transparencia/licitacoes.csv').text
checa('Aquisição de merenda escolar' in c and 'Construção da creche' not in c and 'Objeto sistema' not in c, 'CSV segue o padrão (em aberto)')
j = anon.get('/dados/licitacoes.json?situacao=todas').json()
checa(j['total_registros'] == 4 and j['filtros'].get('situacao') == 'todas', 'JSON com o filtro')
h = anon.get('/').text
checa('2 em aberto' in h, 'página inicial: em aberto')
r = pm.post('/admin/licitacoes/publicar', data={'csrf': tok(pm, '/admin/licitacoes')}, follow_redirects=True)
checa('ao menos uma fonte' in r.text, 'escolha vazia recusada')

# só o cadastro manual, e nada em aberto: aviso com link para todas
pm.post('/admin/licitacoes/publicar', data={'csrf': tok(pm, '/admin/licitacoes'), 'fonte_manual': '1'})
U = f"/admin/licitacoes/{x['id']}"
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, U), 'id': x['id'], 'modalidade': 'Pregão Eletrônico', 'numero': '012/2026', 'ano': '2026', 'situacao': 'Homologada',
            'objeto': 'Aquisição de merenda escolar', 'encerramento': fim, 'valor': '125000,50'}, follow_redirects=True)
checa('Licitação salva' in r.text and LA.local(db.um(PM, 'SELECT link FROM licitacoes WHERE id=%s', (x['id'],))['link']), 'edição mantém o edital')
p = anon.get('/transparencia/licitacoes').text
checa('Nenhuma licitação em aberto no momento' in p and 'situacao=todas' in p, 'aviso sem licitação em aberto')
checa('Nenhuma em aberto' in anon.get('/').text, 'página inicial sem licitação em aberto')
# apagar tira o edital do repositório
arq = x['link']
r = pm.post('/admin/licitacoes/apagar', data={'csrf': tok(pm, U), 'id': x['id']}, follow_redirects=True)
checa('apagada' in r.text and anon.get(arq).status_code == 404, 'apagar tira o edital')
checa(pm.get(f"/admin/licitacoes/{db.um(PM, 'SELECT id FROM licitacoes WHERE fonte=%s LIMIT 1', ('pncp',))['id']}", follow_redirects=True).text.count('não se editam aqui') == 1, 'PNCP não se edita no painel')
# coletor do PNCP: prazo de propostas
checa(pncp._quando('2026-10-30T09:00') == datetime(2026, 10, 30, 9, 0) and pncp._quando('') is None and pncp._quando('x') is None, 'prazo de propostas do PNCP')
db.exe(PM, 'DELETE FROM licitacoes'); db.exe(PM, 'DELETE FROM config WHERE chave=%s', (L.CHAVE,))
print('ERROS:', erros if erros else 'nenhum')
