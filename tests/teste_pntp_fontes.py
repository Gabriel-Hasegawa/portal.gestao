# Pedido de 08/12/2026: número de ato com letras (cadastro e importação), receitas mês a mês e pessoal com carga horária
# e desligamento (coletor do Fiorilli). Dados FICTÍCIOS; a API é simulada. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, importar as I, fase8 as F8
from app.coletores import fiorilli as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
hoje = config.hoje()
# ---- A. número do ato com letras
checa(F8.num_ato(' 12 a ') == '12A' and F8.num_ato('1.234') == '1234' and F8.num_ato('12-a') == '12-A', 'normalização do número')
checa(F8.num_ato_ok('12-A') and F8.num_ato_ok('1234') and F8.num_ato_ok('7B') and not F8.num_ato_ok('12/A') and not F8.num_ato_ok(''), 'validação do número')
checa(F8._num_ano('12-A/2025', None) == ('12-A', 2025) and F8._num_ano('1.234/2026', None) == ('1234', 2026), 'número do Diário com letra')
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE 'TESTE LETRAS%%'")
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/legislacao/novo').text
checa('algarismos e letras' in t and 'inputmode="numeric"' not in t, 'formulário aceita letras')
r = pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, '/admin/legislacao/novo'), 'tipo': 'Decreto', 'numero': '15-a', 'ano': str(hoje.year),
            'data': hoje.isoformat(), 'ementa': 'TESTE LETRAS decreto com letra no número'}, follow_redirects=False)
x = db.um(B, "SELECT * FROM legislacao WHERE ementa='TESTE LETRAS decreto com letra no número'")
checa(x and x['numero'] == '15-A', f"cadastro com letra: {x and x['numero']} ({r.status_code})")
csv = ('tipo;numero;ano;data;ementa;link;relacoes\n'
       f'Decreto;16A;{hoje.year};;TESTE LETRAS importado com letra;;\n'
       f'Decreto;17;{hoje.year};;TESTE LETRAS importado que altera o 16A;;altera:Decreto 16A/{hoje.year}\n').encode('utf-8')
res = I.importar(B, 'legislacao', csv, simular=False, quem='teste')
a16 = db.um(B, "SELECT id FROM legislacao WHERE ementa='TESTE LETRAS importado com letra' AND numero='16A'")
a17 = db.um(B, "SELECT id FROM legislacao WHERE ementa='TESTE LETRAS importado que altera o 16A'")
checa(a16 and a17, f'importação com letra: {res}')
checa(a17 and a16 and db.um(B, 'SELECT 1 x FROM legislacao_relacoes WHERE origem_id=%s AND destino_id=%s', (a17['id'], a16['id'])), 'relação com ato de número com letra')
checa(a16 and F8.localizar(B, f'Decreto 16A/{hoje.year}') == a16['id'], 'localizar ato com letra')
# ---- B/C. coletor simulado
ANO = hoje.year
def falso(p, caminho, params, cache=True):
    if caminho == 'Receitas/':
        m1, m2 = int(params['MesInicialPeriodo']), int(params['MesFinalPeriodo'])
        v = 100.0 * (m2 - m1 + 1) if m1 == m2 else 100.0 * m2
        return [{'CODIGO': '1000.00.0.0.00.00', 'NOME': 'RECEITAS CORRENTES TESTE', 'FONTE': '', 'PREVISAO_INICIAL': '1200', 'PREVISAO_ATUALIZADA': '1200',
                 'ARRECADADO_TOTAL': str(100.0 * m2).replace('.', ','), 'ARRECADADO_PERIODO': str(v).replace('.', ',')}]
    if caminho == 'Pessoal/':
        return [{'REGISTRO': '900001', 'CONTRATO': '1', 'NOME': 'Servidora Ficticia Teste', 'CARGO': 'Agente', 'VINCULO': 'Celetista', 'UNIDADE': 'Saude',
                 'DATAADMISSAO': '01/02/2020 00:00:00', 'PROVENTOS': '3000', 'HORASEMANAL': '40', 'DATADESLIGAMENTO': '', 'DTTERMINO': '',
                 'FORMAPROVIMENTO': 'CONCURSO PUBLICO ', 'LOCALDETRABALHO': 'UBS Central'}]
    return []
orig = F._get
F._get = falso
try:
    db.exe(B, "DELETE FROM receitas WHERE nome='RECEITAS CORRENTES TESTE'")
    db.exe(B, "DELETE FROM servidores WHERE nome='Servidora Ficticia Teste'")
    p = {'base': 'https://teste.invalid/VersaoJson/', 'empresa': '1'}
    F.receitas(B, p, ANO, hoje)
    meses = {x['mes'] for x in db.todos(B, "SELECT mes FROM receitas WHERE nome='RECEITAS CORRENTES TESTE' AND ano=%s", (ANO,))}
    checa(meses == set(range(0, hoje.month + 1)), f'receitas: acumulado e cada mês ({sorted(meses)})')
    m1 = db.um(B, "SELECT arrecadado, previsto FROM receitas WHERE nome='RECEITAS CORRENTES TESTE' AND ano=%s AND mes=1", (ANO,))
    checa(m1 and float(m1['arrecadado']) == 100 and m1['previsto'] is None, 'receita do mês: arrecadado do período, sem previsão')
    F.servidores(B, p, ANO, hoje)
    s = db.um(B, "SELECT * FROM servidores WHERE nome='Servidora Ficticia Teste'")
    checa(s and s['carga_horaria'] == 40 and s['provimento'] == 'CONCURSO PUBLICO' and s['local_trabalho'] == 'UBS Central' and s['desligamento'] is None, 'pessoal: carga horária e provimento')
finally:
    F._get = orig
anon = TestClient(app, base_url='http://pmbora.localhost')
t0 = anon.get('/transparencia/receitas', params={'ano': ANO, 'q': 'RECEITAS CORRENTES TESTE'}).text
t1 = anon.get('/transparencia/receitas', params={'ano': ANO, 'mes': 1, 'q': 'RECEITAS CORRENTES TESTE'}).text
checa(t0.count('RECEITAS CORRENTES TESTE') >= 1 and 'jan' not in t0.split('RECEITAS CORRENTES TESTE')[0][-300:], 'receitas sem mês: só o acumulado')
checa('RECEITAS CORRENTES TESTE' in t1, 'receitas filtradas por mês')
ts = anon.get('/transparencia/servidores', params={'q': 'Servidora Ficticia Teste'}).text
checa('Carga horária' in ts and 'CONCURSO PUBLICO' in ts, 'pessoal: colunas novas no portal')
o = db.um('plataforma', 'SELECT * FROM orgaos WHERE banco=%s', (B,))
R = pntp_auto.medir(o, hoje, rotas={'/_p/busca'})
checa(R['3.1']['itens']['filtro'], f"3.1 com filtro por mês: {R['3.1']['det']}")
checa(R['6.1']['itens']['disponibilidade'] and 'falta' not in R['6.1']['det'], f"6.1 com carga horária: {R['6.1']['det']}")
db.exe(B, "DELETE FROM receitas WHERE nome='RECEITAS CORRENTES TESTE'")
db.exe(B, "DELETE FROM servidores WHERE nome='Servidora Ficticia Teste'")
db.exe(B, "DELETE FROM legislacao_relacoes WHERE origem_id IN (SELECT id FROM legislacao WHERE ementa LIKE 'TESTE LETRAS%%')")
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE 'TESTE LETRAS%%'")
print('ERROS', erros or 'nenhum')
