# Finanças da própria Câmara no painel (11/12/2026) — SEM internet; banco de TESTE com dados FICTÍCIOS.
# Rode só contra banco de TESTE:  TESTE=1 PYTHONPATH=. python tests/teste_financas_camara.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, orgaos, consultas as CS, provision
from app.coletores import financas_camara as FC, comum

erros = []
def checa(c, m):
    if not c: erros.append(m)
CM = 'bd_cm_bora'
o_cm = orgaos.por_slug('cm-bora'); o_pm = orgaos.por_slug('pm-bora')
db.exe(db.PLATAFORMA, "UPDATE orgao_modulos SET contratado=TRUE WHERE orgao_id=%s AND chave='bi'", (o_cm['id'],))
cm = TestClient(app, base_url='http://cmbora.localhost')
hoje = config.hoje(); A = hoje.year

def _sem_rede(*a, **k): raise AssertionError('internet no teste')
comum.buscar = _sem_rede
chamadas = []
def fio(p, caminho, params):
    chamadas.append((caminho, dict(params)))
    if caminho == 'Despesas/':
        checa(params.get('MostraDadosConsolidado') == 'True', 'consulta deveria ser consolidada')
        um_mes = params['MesInicialPeriodo'] == params['MesFinalPeriodo'] and params['MesInicialPeriodo'] != '01' or (params['MesFinalPeriodo'] == '01')
        f = 0.1 if um_mes else 1
        return [{'DESCRICAO': 'GABINETE DO PREFEITO', 'EMPENHADO': '999999,00', 'LIQUIDADO': '1', 'PAGO': '1', 'DOTACAO_ATUALIZADA': '1'},
                {'EMPRESA': '1', 'DESCRICAO': 'SECRETARIA DA CAMARA', 'EMPENHADO': str(669246.09 * f).replace('.', ','), 'LIQUIDADO': '669246,09', 'PAGO': str(661551.10 * f).replace('.', ','), 'DOTACAO_ATUALIZADA': '1650000'}]
    if caminho == 'Transferencias/':
        if params.get('ConectarExercicio') != str(A):
            return [{'MES': '3', 'ENTIDADE_PAGADORA': 'PREFEITURA MUNICIPAL', 'ENTIDADE_RECEBEDORA': 'Camara Municipal', 'REPASSE': '87500', 'DEVOLUCAO': '0', 'PREVISTO': '', 'DTLAN': f"10/03/{params['ConectarExercicio']} 00:00:00"}]
        return [{'MES': '1', 'ENTIDADE_PAGADORA': 'PREFEITURA MUNICIPAL DE BORÁ', 'ENTIDADE_RECEBEDORA': 'CÂMARA MUNICIPAL DE BORÁ', 'REPASSE': '25000', 'DEVOLUCAO': '0', 'PREVISTO': '95800'},
                {'MES': '1', 'ENTIDADE_PAGADORA': 'PREFEITURA MUNICIPAL DE BORÁ', 'ENTIDADE_RECEBEDORA': 'CÂMARA MUNICIPAL DE BORÁ', 'REPASSE': '70800', 'DEVOLUCAO': '0', 'PREVISTO': '95800'},
                {'MES': '2', 'ENTIDADE_PAGADORA': 'PREFEITURA MUNICIPAL DE BORÁ', 'ENTIDADE_RECEBEDORA': 'FUNDO X', 'REPASSE': '5', 'DEVOLUCAO': '0', 'PREVISTO': '5'}]
    return []
FC._fio = fio
c0 = db.cfg(CM, FC.CFG, None)
f0 = db.um(db.LOCAL, "SELECT params FROM fontes WHERE orgao_id=%s AND fonte='financas_camara'", (o_cm['id'],))
try:
    # provisionamento: a Câmara ganha a fonte com a Prefeitura como padrão; a Prefeitura não
    provision.configurar_painel(o_cm); provision.configurar_painel(o_pm)
    f = db.um(db.LOCAL, "SELECT * FROM fontes WHERE orgao_id=%s AND fonte='financas_camara'", (o_cm['id'],))
    checa(f and f['params'].get('origem') in ('prefeitura', 'auto'), f'padrão da Câmara: {f and f["params"]}')
    checa(not db.um(db.LOCAL, "SELECT 1 FROM fontes WHERE orgao_id=%s AND fonte='financas_camara'", (o_pm['id'],)), 'Prefeitura com financas_camara')
    checa('financas_camara' in CS.ESQUEMA and 'origem' in CS.ESCOLHAS['financas_camara'], 'fonte sem esquema no painel')

    # sem API informada: pendência, nada de busca automática
    r = FC.coletar(o_cm, {'origem': 'prefeitura', 'unidade': 'CAMARA'}, hoje)
    checa(not r[0][1] and 'API' in r[0][3], f'sem API: {r}')

    p = {'origem': 'prefeitura', 'base': 'https://exemplo.test/transparencia/VersaoJson/', 'empresa': '2', 'unidade': 'CAMARA'}
    r = FC.coletar(o_cm, p, hoje)
    checa(r[0][1], f'coleta pela Prefeitura: {r}')
    rs = FC.atual(CM).get('resumo') or {}
    checa(rs.get('despesa', {}).get('dotacao') == 1650000 and rs['despesa']['paga'] == 661551.1, f'despesa da Câmara: {rs.get("despesa")}')
    checa(rs.get('duodecimo', {}).get('recebido') == 95800 and rs['duodecimo']['previsto'] == 95800, f'duodécimo: {rs.get("duodecimo")}')

    t = cm.get('/painel').text
    checa('Dinheiro público da Câmara' in t and 'Duodécimo recebido' in t and 'Execução do orçamento da Câmara' in t, 'bloco da Câmara no painel')
    if 'Dinheiro público da Prefeitura' in t:
        checa(t.index('Dinheiro público da Câmara') < t.index('Dinheiro público da Prefeitura'), 'bloco da Câmara antes do da Prefeitura')
    if 'Transparência em detalhes' in t:
        checa(t.index('Transparência em detalhes') < t.index('Dinheiro público da Câmara'), 'bloco da Câmara depois do banner')

    # origem Câmara sem dados coletados: falha, mantém o último resumo e NÃO volta para a Prefeitura
    n0 = len(chamadas)
    r = FC.coletar(o_cm, dict(p, origem='camara'), hoje)
    checa(not r[0][1] and 'mantido' in r[0][3] and len(chamadas) == n0, f'origem Câmara sem dados: {r}')
    checa((FC.atual(CM).get('resumo') or {}).get('origem') == 'prefeitura', 'resumo válido apagado')

    # 14/12/2026: origem automática — Câmara primeiro, o que faltar da Prefeitura; emendas da Prefeitura sem cadastro próprio
    from app.coletores import fiorilli as FI
    chamadas_em = []
    FI.emendas = lambda b, pp, ano, hj: chamadas_em.append((b, pp.get('empresa'), ano)) or 3
    pa = dict(p, origem='auto', emendas='prefeitura')
    db.exe(CM, 'DELETE FROM despesas_unidade WHERE ano=%s', (A,))
    db.exe(CM, 'DELETE FROM transferencias WHERE ano=%s', (A,))
    db.exe(CM, 'DELETE FROM transferencias WHERE fonte=%s', (FC.FONTE_REP,))
    db.exe(CM, "DELETE FROM emendas WHERE split_part(numero, '/', 2)=%s", (str(A),))
    r = FC.coletar(o_cm, pa, hoje)
    rs = FC.atual(CM).get('resumo') or {}
    checa(r[0][1] and rs.get('origem') == 'auto' and rs['despesa']['dotacao'] == 1650000, f'auto sem dado da Câmara: Prefeitura ({r})')
    checa(any(x[0] == 'emendas' and x[1] and x[2] == 3 for x in r) and chamadas_em and chamadas_em[-1][0] == CM, f'emendas lidas da Prefeitura: {r} {chamadas_em}')
    cols = [x['column_name'] for x in db.todos(CM, "SELECT column_name FROM information_schema.columns WHERE table_name='despesas_unidade'")]
    vals = {'chave': f'teste-auto-{A}', 'fonte': 'govbr', 'ano': A, 'dotacao_atualizada': 500000, 'empenhado': 300000, 'liquidado': 250000, 'pago': 200000}
    vals = {k: v for k, v in vals.items() if k in cols}
    for k in ('unidade', 'mes', 'orgao', 'codigo'):
        if k in cols and k not in vals:
            vals[k] = {'mes': 0, 'codigo': '01'}.get(k, 'Câmara')
    db.exe(CM, f"INSERT INTO despesas_unidade ({', '.join(vals)}) VALUES ({', '.join(['%s'] * len(vals))})", tuple(vals.values()))
    r = FC.coletar(o_cm, pa, hoje)
    rs = FC.atual(CM).get('resumo') or {}
    checa(rs.get('despesa', {}).get('dotacao') == 500000, f'auto: despesa da Câmara tem prioridade ({rs.get("despesa")})')
    checa((rs.get('duodecimo') or {}).get('recebido') == 95800 and 'duodécimo' in rs.get('fonte', ''), f'auto: duodécimo da Prefeitura quando a Câmara não tem ({rs.get("duodecimo")}, {rs.get("fonte")})')
    # 14/12/2026: repasses da Prefeitura gravados na tabela da Câmara (exercício e 3 anteriores), sem duplicar a previsão
    rr = [x for x in r if x[0] == 'repasses']
    checa(rr and rr[0][1], f'repasses: {rr}')
    tr = db.todos(CM, 'SELECT ano, mes, previsto, repasse, data FROM transferencias WHERE fonte=%s AND ano=%s ORDER BY id', (FC.FONTE_REP, A))
    checa(len(tr) == 2 and sum(float(x['previsto'] or 0) for x in tr) == 95800 and sum(float(x['repasse'] or 0) for x in tr) == 95800, f'repasses do ano: {tr}')
    checa(all(x['data'] for x in tr), 'repasses com data')
    q3 = db.um(CM, "SELECT count(*) FILTER (WHERE fonte=%s) f, count(*) FILTER (WHERE coalesce(fonte, '')<>%s) p FROM transferencias WHERE ano=%s", (FC.FONTE_REP, FC.FONTE_REP, A - 3))
    checa(q3['f'] == 1 or (q3['p'] and not q3['f']), f'série: 3 anos anteriores ({q3})')
    n1 = len(chamadas)
    FC.repasses(o_cm, pa, hoje)
    checa(sum(1 for x in chamadas[n1:] if x[0] == 'Transferencias/') == 1, 'anos anteriores não são relidos')
    rs = FC.atual(CM).get('resumo') or {}
    FC.coletar(o_cm, pa, hoje)
    checa('duodécimo' in (FC.atual(CM).get('resumo') or {}).get('fonte', ''), 'cópia dos repasses não conta como dado próprio da Câmara')
    th = cm.get('/').text
    if 'Quanto custa a Câmara' in th:
        checa('Recebido da Prefeitura' in th and 'R$ 95.800' in th, 'home: duodécimo dos repasses')
    db.exe(CM, "INSERT INTO emendas (numero, autor, objeto, valor, fonte) VALUES (%s, 'Vereador Teste', 'Teste', 10, 'cadastro da Câmara')", (f'999/{A}',))
    n0 = len(chamadas_em)
    r = FC.coletar(o_cm, pa, hoje)
    checa(len(chamadas_em) == n0 and any(x[0] == 'emendas' and 'própria Câmara' in x[3] for x in r), f'emendas: cadastro da Câmara tem prioridade ({r})')
    r = FC.coletar(o_cm, dict(pa, emendas='nao'), hoje)
    checa(not any(x[0] == 'emendas' for x in r), 'emendas desligadas')
    db.exe(CM, "DELETE FROM emendas WHERE numero=%s", (f'999/{A}',))
    db.exe(CM, 'DELETE FROM despesas_unidade WHERE chave=%s', (f'teste-auto-{A}',))

    # 14/12/2026: virada do ano guarda o exercício encerrado em 'anterior'
    db.set_cfg(CM, FC.CFG, {'resumo': dict(FC.atual(CM)['resumo'], ano=A - 1)})
    r = FC.coletar(o_cm, pa, hoje)
    g = FC.atual(CM)
    checa(g.get('resumo', {}).get('ano') == A and (g.get('anterior') or {}).get('ano') == A - 1, f'virada do ano: anterior guardado ({list(g)})')
    r = FC.coletar(o_cm, pa, hoje)
    checa((FC.atual(CM).get('anterior') or {}).get('ano') == A - 1, 'anterior continua na coleta seguinte')

    # home: títulos do bloco "Acompanhe a gestão"
    from app import painel as PN
    th = cm.get('/').text
    if PN.destaques(CM):
        checa('Acompanhe a gestão do município' in th and 'Números oficiais do Município de Bor' in th, 'títulos do Acompanhe a gestão na Câmara')
    tp = TestClient(app, base_url='http://pmbora.localhost').get('/').text
    checa('Acompanhe a gestão do município' not in tp, 'título da Câmara na Prefeitura')
finally:
    db.set_cfg(CM, FC.CFG, c0)
    if f0:
        db.exe(db.LOCAL, "UPDATE fontes SET params=%s WHERE orgao_id=%s AND fonte='financas_camara'", (comum.Jsonb(f0['params']), o_cm['id']))
print('=== teste_financas_camara ERROS', erros or 'nenhum')
