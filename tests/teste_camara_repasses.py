# Repasses da Prefeitura (duodécimo) e diárias da Câmara na transparência da Câmara (10/12/2026) — SEM internet; banco de TESTE.
# Rode só contra banco de TESTE já provisionado:  TESTE=1 PYTHONPATH=. python tests/teste_camara_repasses.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import xml.etree.ElementTree as ET
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, integracao as IG, orgaos
from app.coletores import financas_prefeitura as FP, govbr as G, comum

erros = []
def checa(c, m):
    if not c: erros.append(m)
CM, PM = 'bd_cm_bora', 'bd_pm_bora'
cm = TestClient(app, base_url='http://cmbora.localhost')
pm = TestClient(app, base_url='http://pmbora.localhost')
o_cm = orgaos.por_slug('cm-bora'); o_pm = orgaos.por_slug('pm-bora')
hoje = config.hoje(); A = hoje.year

def publico(destino, caminho):
    checa(destino['slug'] == 'pm-bora', f'API pública de quem? {destino["slug"]}')
    r = pm.get(caminho); r.raise_for_status(); return r.json()
PUBLICO_REAL = IG.publico
dom0 = db.cfg(CM, orgaos.CHAVE_DOM_PREF, '')
try:
    db.exe(PM, "DELETE FROM transferencias WHERE fonte='teste_rep'")
    db.exe(CM, "DELETE FROM transferencias WHERE ano IN (%s, %s)", (A, A - 1))
    db.exe(CM, "DELETE FROM diarias_legislativo WHERE fonte='govbr'")
    for ch, pag, rec, prev, rp, dv in (('r1', 'PREFEITURA MUNICIPAL DE BORÁ', 'CÂMARA MUNICIPAL DE BORÁ', 150000, 137500.5, 0),
                                       ('r2', 'CÂMARA MUNICIPAL DE BORÁ', 'PREFEITURA MUNICIPAL DE BORÁ', 0, 0, 12000),
                                       ('r3', 'PREFEITURA MUNICIPAL DE BORÁ', 'FUNDO MUNICIPAL DE SAÚDE', 0, 99999, 0)):
        db.exe(PM, "INSERT INTO transferencias (chave, fonte, ano, mes, data, pagadora, recebedora, previsto, repasse, devolucao) VALUES (%s,'teste_rep',%s,3,%s,%s,%s,%s,%s,%s)",
               ('teste_rep_' + ch, A, f'{A}-03-15', pag, rec, prev, rp, dv))
    db.exe(CM, "INSERT INTO transferencias (chave, fonte, ano, mes, pagadora, recebedora, repasse) VALUES ('teste_rep_propria','govbr',%s,1,'X','Y',1)", (A - 1,))

    # sem domínio: nada (não há busca automática)
    db.set_cfg(CM, orgaos.CHAVE_DOM_PREF, '')
    r = FP.repasses_da_prefeitura(o_cm, hoje)
    checa(not r[1] and 'domínio' in r[3], f'sem domínio deveria recusar: {r}')

    db.set_cfg(CM, orgaos.CHAVE_DOM_PREF, o_pm['dominio'])
    IG.publico = publico
    r = FP.repasses_da_prefeitura(o_cm, hoje)
    checa(r[1] and r[2] >= 2, f'repasses lidos: {r}')
    checa(str(A - 1) in r[3] and 'fonte própria' in r[3], f'ano com fonte própria deveria ser pulado: {r}')
    rs = db.todos(CM, "SELECT * FROM transferencias WHERE fonte='prefeitura' AND ano=%s", (A,))
    checa(len([x for x in rs if 'FUNDO' in x['recebedora']]) == 0, 'movimento sem a Câmara não deveria entrar')
    rep = [x for x in rs if x['repasse'] and float(x['repasse']) == 137500.5]
    checa(len(rep) == 1 and rep[0]['mes'] == 3 and float(rep[0]['previsto']) == 150000, f'repasse da Prefeitura: {rs}')
    checa(any(x['devolucao'] and float(x['devolucao']) == 12000 for x in rs), 'devolução da Câmara')
    checa(not db.um(CM, "SELECT 1 x FROM transferencias WHERE fonte='prefeitura' AND ano=%s", (A - 1,)), 'ano com fonte própria foi sobrescrito')
    n1 = db.um(CM, "SELECT count(*) n FROM transferencias WHERE fonte='prefeitura'")['n']
    FP.repasses_da_prefeitura(o_cm, hoje)
    checa(db.um(CM, "SELECT count(*) n FROM transferencias WHERE fonte='prefeitura'")['n'] == n1, 'segunda leitura duplicou')
    t = cm.get(f'/transparencia/transferencias?ano={A}').text
    checa('137.500,50' in t, 'repasse na tela da Câmara')
    res = FP.coletar(o_cm, {'modo': 'siconfi', 'ibge': ''}, hoje)
    checa(any(x[0] == 'repasses' for x in res), f'coletar sem os repasses: {res}')

    # diárias: empenho de diária no arquivo da GOVBR vira linha de "Diárias e verbas"
    def reg(num, credor, elem, emp, anul):
        x = ET.fromstring(f'<Principal><UnidadeGestora>CAMARA MUNICIPAL</UnidadeGestora><NumeroEmpenho>{num}</NumeroEmpenho><Credor>{credor}</Credor>'
                          f'<ElementoDespesa><Identificacao>{elem}</Identificacao></ElementoDespesa><ValorEmpenhado>{emp}</ValorEmpenhado>'
                          f'<ValorAnulado>{anul}</ValorAnulado><DataEmissaoEmpenho>10/02/{A}</DataEmissaoEmpenho></Principal>')
        return x
    regs = [reg(7, 'Vereador Teste Diária', '3.3.90.14.00', '8.000,00', '3.763,60'), reg(8, 'Papelaria X', '3.3.90.30.00', '500,00', '0,00')]
    n = G.diarias_da_camara(o_cm, regs, {}, A, True)
    ds = db.todos(CM, "SELECT * FROM diarias_legislativo WHERE fonte='govbr'")
    checa(n == 1 and len(ds) == 1 and float(ds[0]['valor']) == 4236.4 and 'Vereador Teste' in ds[0]['beneficiario'], f'diária da GOVBR: {ds}')
    t = cm.get(f'/transparencia/diarias-camara?ano={A}').text
    checa('Vereador Teste Diária' in t and '4.236,40' in t, 'diária na tela da Câmara')
finally:
    IG.publico = PUBLICO_REAL
    db.set_cfg(CM, orgaos.CHAVE_DOM_PREF, dom0)
    db.exe(PM, "DELETE FROM transferencias WHERE fonte='teste_rep'")
    db.exe(CM, "DELETE FROM transferencias WHERE chave='teste_rep_propria' OR fonte='prefeitura'")
    db.exe(CM, "DELETE FROM diarias_legislativo WHERE fonte='govbr'")

print('=== teste_camara_repasses ERROS', erros or 'nenhum')
