# Câmara com os próprios dados (09/12/2026): bases de despesas, pessoal, licitações e contratos da Câmara; legislação com os
# atos próprios e os tipos escolhidos da base da Prefeitura. Dados FICTÍCIOS. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_camara_bases.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, provision, config, fase8 as F, portal_fase8 as P8, transparencia as TR, orgaos, pntp_auto as PA
from app.coletores.govbr import PADRAO_BASES
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
CMo = orgaos.por_slug('cm-bora'); CM = CMo['banco']
provision.aplicar(CM, provision.MIG_ORGAO)
cfg0 = db.cfg(CM, F.CHAVE_PREF, None)
db.set_cfg(CM, F.CHAVE_PREF, None)
adm = TestClient(app, base_url='http://cmbora.localhost'); entrar(adm, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
pub = TestClient(app, base_url='http://cmbora.localhost')

# ---- bases da Câmara ----
bs = TR.bases_do(CMo)
for k in ('empenhos', 'despesas', 'licitacoes', 'contratos', 'servidores'):
    checa(k in bs, f'base {k} na Câmara')
checa('Prefeitura' not in bs['licitacoes']['desc'] and 'Câmara' in bs['licitacoes']['desc'], f"texto da base fala da Câmara: {bs['licitacoes']['desc'][:80]}")
checa('licitacoes' in PADRAO_BASES['legislativo'] and 'servidores' in PADRAO_BASES['legislativo'], 'GOVBR da Câmara coleta as próprias bases')
checa(pub.get('/transparencia/licitacoes').status_code == 200 and pub.get('/transparencia/empenhos').status_code == 200, 'páginas das bases abrem na Câmara')
checa(adm.get('/admin/licitacoes').status_code == 200 and adm.get('/admin/licitacoes/contratos').status_code == 200, 'painel de licitações e contratos na Câmara')
A = config.hoje().year
db.exe(CM, "DELETE FROM licitacoes WHERE chave='t-cm-lic'")
lid = db.um(CM, "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto, situacao, data) VALUES ('t-cm-lic','manual',%s,'1/CM','Pregão Eletrônico','Material de escritório da Câmara (exemplo)','Encerrada',%s) RETURNING id", (A, config.hoje()))['id']
checa(pub.get(f'/licitacao/{lid}').status_code == 200, 'página da licitação da Câmara')
R = PA.medir(dict(CMo), config.hoje())
checa('ainda não oferece' not in R['8.1']['det'] and 'ainda não oferece' not in R['4.1']['det'], f"PNTP da Câmara mede as bases: {R['8.1']['det'][:80]}")
db.exe(CM, "DELETE FROM licitacoes WHERE chave='t-cm-lic'")

# ---- legislação ----
db.exe(CM, "DELETE FROM legislacao WHERE ementa LIKE '%%(exemplo cm)%%'")
t = adm.get('/admin/legislacao').text
checa('Bases da Prefeitura' in t and 'name="pref_Lei"' in t, 'painel da Câmara configura as bases da Prefeitura')
checa(F.tipos_da_prefeitura(CM) == ['Lei', 'Lei Complementar'], 'padrão: leis e leis complementares da Prefeitura')
r = adm.post('/admin/legislacao/salvar', data={'csrf': tok(adm, '/admin/legislacao/novo'), 'tipo': 'Resolução', 'numero': '3', 'ano': str(A), 'ementa': 'Regimento de exemplo (exemplo cm)'}, follow_redirects=True)
checa('Ato cadastrado' in r.text, 'Câmara cadastra o próprio ato')
x = db.um(CM, "SELECT id FROM legislacao WHERE tipo='Resolução' AND numero='3' AND ano=%s", (A,))
checa(x and pub.get(f"/legislacao/{x['id']}").status_code == 200, 'página do ato da Câmara')
checa(any(r_['numero'] == '3' for r_ in pub.get('/legislacao.json').json()['registros']), 'JSON com os atos da Câmara')
FAKE = [{'id': 90, 'tipo': 'Lei', 'numero': '77', 'ano': A, 'data': f'{A}-02-01', 'ementa': 'Lei da Prefeitura (exemplo)', 'situacao': 'vigente', 'edicao': '', 'pagina': None, 'pdf': ''},
        {'id': 91, 'tipo': 'Decreto', 'numero': '88', 'ano': A, 'data': f'{A}-02-02', 'ementa': 'Decreto da Prefeitura (exemplo)', 'situacao': 'vigente', 'edicao': '', 'pagina': None, 'pdf': ''},
        {'id': 92, 'tipo': 'Resolução', 'numero': '3', 'ano': A, 'data': f'{A}-02-03', 'ementa': 'Mesma resolução vista na Prefeitura (exemplo)', 'situacao': 'vigente', 'edicao': '', 'pagina': None, 'pdf': ''}]
orig = P8._leg_prefeitura
P8._leg_prefeitura = lambda o: (FAKE, {'nome': 'Prefeitura de Exemplo', 'dominio': 'pm.exemplo.test'})
try:
    t = pub.get('/legislacao').text
    checa('Lei nº 77/' in t and 'https://pm.exemplo.test/legislacao/90' in t, 'lei da Prefeitura aparece na Câmara, com link para a Prefeitura')
    checa('Decreto nº 88/' not in t, 'decreto da Prefeitura fica na Prefeitura')
    checa('Resolução nº 3/' in t and 'Regimento de exemplo' in t, 'ato próprio da Câmara aparece')
    adm.post('/admin/legislacao/prefeitura', data={'csrf': tok(adm, '/admin/legislacao'), 'pref_Lei': '1', 'pref_Resolução': '1'})
    t = pub.get('/legislacao').text
    checa('Mesma resolução vista na Prefeitura' not in t and t.count('Resolução nº 3/') == 1, 'ato da Câmara tem prioridade sobre o da Prefeitura')
    adm.post('/admin/legislacao/prefeitura', data={'csrf': tok(adm, '/admin/legislacao')})
    t = pub.get('/legislacao').text
    checa('Lei nº 77/' not in t and F.tipos_da_prefeitura(CM) == [], 'sem tipos marcados: nada vem da Prefeitura')
finally:
    P8._leg_prefeitura = orig
db.exe(CM, "DELETE FROM legislacao WHERE ementa LIKE '%%(exemplo cm)%%'")
db.set_cfg(CM, F.CHAVE_PREF, cfg0)
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
