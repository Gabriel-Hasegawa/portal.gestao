# Pedido de 08/12/2026 (PNTP 17.1 a 17.3): emendas federais, estaduais e municipais da Prefeitura, lidas do cadastro de emendas
# do Fiorilli (API simulada). Na Câmara segue só a municipal. Dados FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto
from app.coletores import fiorilli as F

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B, CM = 'bd_pm_bora', 'bd_cm_bora'
hoje = config.hoje(); ANO = hoje.year
def em(n, esfera, autor, valor, pago=0):
    return {'ANO': ANO, 'NUMERO_EMENDA': n, 'ESFERA_ORIGEM': esfera, 'AUTOR': autor, 'OBJETO': f'Objeto teste {esfera} {n}', 'VALOR_TOTAL': str(valor),
            'PAGO': str(pago), 'EMPENHADO': str(pago), 'LIQUIDADO': str(pago), 'TIPO_EMENDA': 'INDIVIDUAL', 'TIPO_TRANSFERENCIA_DESCR': 'Transferência especial', 'BENEFICIARIO': 'PREFEITURA TESTE'}
CAD = [em(7, 'FEDERAL', 'Deputada Ficticia Federal', 250000, 100000), em(3, 'ESTADUAL', 'Deputado Ficticio Estadual', 80000), em(1, 'MUNICIPAL', 'Vereador Ficticio', 11680)]
# 09/12/2026: exercícios anteriores. A F5 de ANO-2 ainda aparece no exercício corrente (com o pago de agora) e no dela (pago antigo)
ANTIGA = dict(em(5, 'FEDERAL', 'Deputado Antigo Ficticio', 90000, 90000), ANO=ANO - 2)
CAD_EX = {ANO: CAD + [ANTIGA], ANO - 1: [dict(em(2, 'ESTADUAL', 'Deputada Estadual Antiga', 40000), ANO=ANO - 1)],
          ANO - 2: [dict(ANTIGA, PAGO='10000'), dict(em(9, 'MUNICIPAL', 'Vereador Antigo', 5000), ANO=ANO - 2)], ANO - 3: [], ANO - 4: [dict(em(8, 'FEDERAL', 'Fora da janela', 1), ANO=ANO - 4)]}
LIDOS = []
def falso(p, caminho, params, cache=True):
    if params.get('Listagem') == 'CadEmendasImpositivas':
        ex = int(params['ConectarExercicio']); LIDOS.append(ex)
        return CAD_EX.get(ex, [])
    return []
orig = F._get
F._get = falso
try:
    for b in (B, CM):
        db.exe(b, "DELETE FROM emendas WHERE objeto LIKE 'Objeto teste %%'")
    p = {'base': 'https://teste.invalid/VersaoJson/', 'empresa': '1', 'bases': ['empenhos']}
    res = F.coletar({'banco': B, 'tipo': 'executivo', 'slug': 'pm-bora'}, p, hoje)
    checa(any(b == 'emendas' and ok for b, ok, *_ in res), f'Prefeitura lê emendas junto com os empenhos: {res}')
    E = {x['numero']: x for x in db.todos(B, "SELECT * FROM emendas WHERE objeto LIKE 'Objeto teste %%'")}
    checa({f'F7/{ANO}', f'E3/{ANO}', f'1/{ANO}'} <= set(E), f'três esferas com numeração própria: {sorted(E)}')
    checa(f'F5/{ANO - 2}' in E and f'E2/{ANO - 1}' in E and f'9/{ANO - 2}' in E and f'F8/{ANO - 4}' not in E, f'exercícios anteriores (três): {sorted(E)}')
    checa(E.get(f'F5/{ANO - 2}', {}).get('pago_cadastro') == 90000, 'emenda antiga fica com os dados do exercício mais recente')
    checa(sorted(set(LIDOS)) == [ANO - 3, ANO - 2, ANO - 1, ANO], f'lê o corrente e os três anteriores: {LIDOS}')
    f7 = E.get(f'F7/{ANO}') or {}
    checa(f7.get('esfera') == 'FEDERAL' and f7.get('conferencia') == 'cadastro' and f7.get('tipo_emenda') == 'Individual', 'emenda federal: esfera, tipo e execução do cadastro')
    rc = F.coletar({'banco': CM, 'tipo': 'legislativo', 'slug': 'cm-bora'}, {'base': 'https://teste.invalid/VersaoJson/', 'empresa': '1', 'bases': ['emendas']}, hoje)
    C = {x['numero'] for x in db.todos(CM, "SELECT numero FROM emendas WHERE (numero LIKE 'F%%' OR numero LIKE 'E%%' OR split_part(numero, '/', 2) <> %s) AND objeto LIKE 'Objeto teste %%'", (str(ANO),))}
    a1 = db.um(CM, 'SELECT autor FROM emendas WHERE numero=%s', (f'1/{ANO}',))
    checa(not C and a1 and a1['autor'] == 'Vereador Ficticio', f'Câmara continua só com a municipal: {C} {rc}')
finally:
    F._get = orig
pt = TestClient(app, base_url='http://pmbora.localhost')
t = pt.get('/emendas')
checa(t.status_code == 200 and 'Emendas parlamentares' in t.text and 'Deputada Ficticia Federal' in t.text and 'Federal' in t.text and 'Execução do cadastro' in t.text, f'página de emendas da Prefeitura ({t.status_code})')
checa(pt.get(f'/emendas/{ANO}/F7').status_code == 200, 'página da emenda federal')
t = pt.get(f'/emendas?ano={ANO - 2}').text
checa('name="ano"' in t and 'Deputado Antigo Ficticio' in t and 'Deputada Ficticia Federal' not in t, 'filtro de ano')
t = pt.get(f'/emendas?ano={ANO - 2}&esfera=MUNICIPAL').text
checa('Vereador Antigo' in t and 'Deputado Antigo Ficticio' not in t, 'filtro de esfera')
checa('Nenhuma emenda estadual em' in pt.get(f'/emendas?ano={ANO - 2}&esfera=ESTADUAL').text, 'filtro sem resultado avisa')
checa(pt.get(f'/emendas/{ANO - 2}/F5').status_code == 200, 'página da emenda antiga')
checa('href="/emendas"' in pt.get('/transparencia').text + pt.get('/transparencia/tema/repasses').text, 'emendas na Transparência (cartão ou assunto Repasses)')
o = db.um('plataforma', 'SELECT * FROM orgaos WHERE banco=%s', (B,))
R = pntp_auto.medir(o, hoje, rotas={'/_p/busca'})
checa(R['17.1'].get('itens', {}).get('disponibilidade') and '1 emenda(s) federal' in R['17.1']['det'], f"17.1 automático: {R['17.1']}")
checa(R['17.2'].get('itens', {}).get('disponibilidade') and R['17.3'].get('itens', {}).get('disponibilidade'), f"17.2 e 17.3 automáticos: {R['17.2']} {R['17.3']}")
ct = TestClient(app, base_url='http://cmbora.localhost').get('/emendas')
checa(ct.status_code in (200, 404) and 'Emendas parlamentares' not in ct.text, 'Câmara: página como antes')
for b in (B, CM):
    db.exe(b, "DELETE FROM emendas WHERE objeto LIKE 'Objeto teste %%'")
print('ERROS', erros or 'nenhum')
