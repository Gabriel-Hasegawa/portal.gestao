# Diárias da Câmara a partir dos empenhos do portal DELA (10/12/2026); nada é lido da Prefeitura — SEM internet; banco de TESTE.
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
    checa(not hasattr(FP, 'repasses_da_prefeitura'), 'a Câmara não pode ler os repasses da Prefeitura')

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
