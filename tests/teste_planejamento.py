# Pedido de 08/12/2026 (PNTP 11.5, 11.6, 11.8 a 11.10): RREO e RGF com todos os anexos lidos do Siconfi (API simulada) e
# cadastro do PPA, da LDO e da LOA no painel (Transparência → Planejamento e LRF, uma aba por tipo). Dados FICTÍCIOS.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, planejamento as PL
from app.coletores import siconfi as S
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B, CM = 'bd_pm_bora', 'bd_cm_bora'
hoje = config.hoje(); ANO = hoje.year

# ---------- Siconfi: todos os anexos ----------
pedidos = []
def falso(caminho, params):
    pedidos.append((caminho, dict(params)))
    a, per = params['an_exercicio'], params['nr_periodo']
    if caminho == 'rreo':
        return [{'anexo': 'RREO-Anexo 01', 'instituicao': 'Pref', 'rotulo': 'Padrão', 'cod_conta': 'R1', 'conta': 'RECEITAS CORRENTES', 'coluna': 'PREVISÃO INICIAL', 'valor': 1000 + per, 'periodicidade': 'B'},
                {'anexo': 'RREO-Anexo 01', 'instituicao': 'Pref', 'rotulo': 'Padrão', 'cod_conta': 'R1', 'conta': 'RECEITAS CORRENTES', 'coluna': 'RECEITAS REALIZADAS', 'valor': 500.5, 'periodicidade': 'B'},
                {'anexo': 'RREO-Anexo 02', 'instituicao': 'Pref', 'rotulo': 'Padrão', 'cod_conta': 'D1', 'conta': 'Saúde', 'coluna': 'DESPESAS EMPENHADAS', 'valor': 70, 'periodicidade': 'B'}]
    if params.get('in_periodicidade') != 'Q':
        return []
    return [{'anexo': 'RGF-Anexo 01', 'instituicao': 'Pref', 'rotulo': 'Padrão', 'cod_conta': 'P1', 'conta': 'DESPESA BRUTA COM PESSOAL (I)', 'coluna': '<MR-1>', 'valor': 10, 'periodicidade': 'Q'},
            {'anexo': 'RGF-Anexo 01', 'instituicao': 'Pref', 'rotulo': 'Padrão', 'cod_conta': 'P1', 'conta': 'DESPESA BRUTA COM PESSOAL (I)', 'coluna': '<MR>', 'valor': 11, 'periodicidade': 'Q'},
            {'anexo': 'RGF-Anexo 02', 'instituicao': 'Pref', 'rotulo': 'Padrão', 'cod_conta': 'DC', 'conta': 'DÍVIDA CONSOLIDADA - DC (I)', 'coluna': 'SALDO DO EXERCÍCIO ANTERIOR', 'valor': 0, 'periodicidade': 'Q'}]
orig = S._itens
S._itens = falso
try:
    db.exe(B, "DELETE FROM relatorios_fiscais WHERE fonte='siconfi'")
    p = {'ibge': '3507209', 'rgf_poder': 'E'}
    r1 = S.lrf(B, p, 'RREO', hoje)
    n_rreo = len(pedidos)
    checa(r1[0] == 'rreo' and r1[1] and r1[2] > 0, f'RREO lido: {r1}')
    an = {r['anexo'] for r in db.todos(B, "SELECT DISTINCT anexo FROM relatorios_fiscais WHERE demonstrativo='RREO'")}
    checa(an == {'Anexo 01', 'Anexo 02'}, f'anexos do RREO sem o prefixo: {an}')
    checa(all('no_anexo' not in q for _, q in pedidos), 'pede todos os anexos de uma vez')
    pedidos.clear()
    S.lrf(B, p, 'RREO', hoje)
    checa(len(pedidos) == 2, f'na leitura seguinte só relê os dois últimos períodos: {len(pedidos)} de {n_rreo}')
    pedidos.clear()
    r2 = S.lrf(B, p, 'RGF', hoje)
    checa(r2[1] and r2[2] > 0 and all(q.get('in_periodicidade') in ('Q', 'S') and q.get('co_poder') == 'E' for _, q in pedidos), f'RGF lido: {r2}')
    pdc = {r['periodicidade'] for r in db.todos(B, "SELECT DISTINCT periodicidade FROM relatorios_fiscais WHERE demonstrativo='RGF'")}
    checa(pdc == {'Q'}, f'RGF quadrimestral: {pdc}')
    pedidos.clear()
    S.lrf(B, p, 'RGF', hoje)
    checa(all(q.get('in_periodicidade') == 'Q' for _, q in pedidos), 'periodicidade conhecida: não tenta o semestre')
    pedidos.clear()
    S.lrf(B, p, 'RREO', hoje, anos=[ANO - 3], todos=True)
    checa(len(pedidos) == 6, f'carga de ano anterior: os seis bimestres ({len(pedidos)})')
finally:
    S._itens = orig
checa(PL.rotulo_coluna('<MR>', 'RGF', 2026, 2) == 'ago/2026' and PL.rotulo_coluna('<MR-11>', 'RGF', 2026, 1) == 'mai/2025', 'colunas <MR> viram mês/ano')
checa(PL.prazo('RREO', 2026, 6).isoformat() == '2027-01-30' and PL.prazo('RGF', 2026, 1).isoformat() == '2026-05-30', 'prazos da LRF')

pt = TestClient(app, base_url='http://pmbora.localhost')
a, per = PL.ultimo_devido('RGF', hoje)
t = pt.get(f'/transparencia/relatorios-fiscais?relatorio=RGF&ano={a}&periodo={per}&anexo=Anexo 01')
checa(t.status_code == 200 and 'DESPESA BRUTA COM PESSOAL' in t.text and 'Anexo 02' in t.text and '<MR' not in t.text, f'página do RGF com os anexos ({t.status_code})')
t = pt.get('/transparencia/relatorios-fiscais')
checa(t.status_code == 200 and 'RECEITAS CORRENTES' in t.text and '500,50' in t.text, 'página do RREO (padrão do Executivo)')
c = pt.get('/transparencia/relatorios-fiscais/anexo.csv?relatorio=RREO')
checa(c.status_code == 200 and 'RECEITAS CORRENTES' in c.text and 'conta,' in c.text, 'CSV do anexo')
checa(pt.get('/transparencia/relatorios-fiscais.csv').status_code == 200, 'CSV da base inteira continua')

# ---------- PPA, LDO e LOA ----------
for b in (B,):
    db.exe(b, 'DELETE FROM planejamento')
    db.exe(b, "DELETE FROM legislacao WHERE ementa LIKE '%%(TESTEPLAN)%%'")
lei = lambda n, ano, ementa, pdf='': db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa, pdf_url) VALUES ('importado','Lei',%s,%s,%s,%s,%s) RETURNING id",
                                           (n, ano, f'{ano}-12-10', ementa + ' (TESTEPLAN)', pdf))['id']
ppa = lei('9902', ANO - 1, f'Dispõe sobre o Plano Plurianual do Município para o período de {ANO} a {ANO + 3}', 'https://exemplo.invalid/ppa.pdf')
ldo = lei('9903', ANO - 1, f'Dispõe sobre as diretrizes orçamentárias para a elaboração da Lei Orçamentária Anual do exercício de {ANO}', 'https://exemplo.invalid/ldo.pdf')
loa = lei('9904', ANO - 1, f'Estima a receita e fixa a despesa do Município para o exercício de {ANO}', 'https://exemplo.invalid/loa.pdf')
alt = lei('9910', ANO, f'Altera a Lei nº 9902 que dispõe sobre o Plano Plurianual {ANO} a {ANO + 3}')
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/planejamento/ppa')
checa(t.status_code == 200 and all(f'/admin/planejamento/{x}"' in t.text for x in ('ppa', 'ldo', 'loa', 'rreo', 'rgf')), 'painel: abas PPA, LDO, LOA, RREO e RGF')
checa('Planejamento e LRF' in t.text and 'Lei nº 9902' in t.text or '9902' in t.text, 'painel: sugestão do PPA vinda da Legislação')
checa(f'/admin/planejamento/novo/ppa?leg={alt}' not in t.text, 'ato que altera não é sugerido como PPA')
s = [x['id'] for x in PL.sugestoes(B, 'loa')]
checa(loa in s and ldo not in s, f'LOA sugerida sem confundir com a LDO: {s}')
f = pm.get(f'/admin/planejamento/novo/ppa?leg={ppa}')
checa(f.status_code == 200 and f'value="{ANO}"' in f.text and f'value="{ANO + 3}"' in f.text, 'cadastro a partir da sugestão já vem com o período')
c = tok(pm, '/admin/planejamento/ppa')
r = pm.post('/admin/planejamento/salvar', data={'csrf': c, 'tipo': 'ppa', 'ano_inicio': ANO, 'ano_fim': ANO + 2, 'legislacao_id': ppa})
checa('quatro anos' in r.text and not db.um(B, 'SELECT 1 x FROM planejamento'), 'PPA precisa de quatro anos')
r = pm.post('/admin/planejamento/salvar', data={'csrf': c, 'tipo': 'ppa', 'ano_inicio': ANO, 'ano_fim': ANO + 3, 'legislacao_id': ppa, 'alt_legislacao_id': alt, 'novo_titulo_1': 'Anexo de Metas Teste'},
            files={'novo_arquivo_1': ('anexo.pdf', b'%PDF-1.4 teste anexo de metas', 'application/pdf')})
x = db.um(B, "SELECT * FROM planejamento WHERE tipo='ppa'")
checa(x and x['ano_fim'] == ANO + 3 and x['legislacao_id'] == ppa, f'PPA salvo ({r.status_code})')
an = db.todos(B, 'SELECT * FROM planejamento_anexos WHERE planejamento_id=%s', (x['id'],)) if x else []
checa(len(an) == 1 and an[0]['titulo'] == 'Anexo de Metas Teste' and an[0]['url'].startswith('/legislacao/arquivo/'), f'anexo guardado: {an}')
checa(x and db.um(B, 'SELECT 1 x FROM planejamento_atos WHERE planejamento_id=%s AND legislacao_id=%s', (x['id'], alt)), 'alteração ligada ao PPA')
if an:
    checa(pt.get(an[0]['url']).status_code == 200, 'anexo do planejamento servido pelo portal')
r = pm.post('/admin/planejamento/salvar', data={'csrf': c, 'tipo': 'ldo', 'ano_inicio': ANO})
checa('escolha o ato' in r.text, 'sem ato legal não salva')
r = pm.post('/admin/planejamento/sugestoes', data={'csrf': c, 'tipo': 'ldo'})
r = pm.post('/admin/planejamento/sugestoes', data={'csrf': c, 'tipo': 'loa'})
checa(db.um(B, "SELECT 1 x FROM planejamento WHERE tipo='ldo' AND ano_inicio=%s AND legislacao_id=%s", (ANO, ldo)) and
      db.um(B, "SELECT 1 x FROM planejamento WHERE tipo='loa' AND ano_inicio=%s AND legislacao_id=%s", (ANO, loa)), 'LDO e LOA cadastradas de uma vez pelas sugestões')
r = pm.post('/admin/planejamento/salvar', data={'csrf': c, 'tipo': 'loa', 'ano_inicio': ANO - 1, 'ato': 'Lei nº 800, de 15/12/' + str(ANO - 2), 'ato_data': f'{ANO - 2}-12-15',
                                                'novo_titulo_1': 'LOA anterior', 'novo_link_1': 'https://exemplo.invalid/loa-ant.pdf'})
checa(db.um(B, "SELECT 1 x FROM planejamento WHERE tipo='loa' AND ano_inicio=%s AND ato LIKE 'Lei nº 800%%'", (ANO - 1,)), 'LOA com ato descrito e link')
t = pt.get('/transparencia/planejamento')
checa(t.status_code == 200 and f'{ANO} a {ANO + 3}' in t.text and 'Anexo de Metas Teste' in t.text and 'em vigor' in t.text and 'Lei nº 800' in t.text, 'página pública do planejamento')
checa('href="/transparencia/planejamento"' in pt.get('/transparencia').text + pt.get('/transparencia/tema/planejamento').text, 'planejamento na Transparência (cartão ou assunto)')
checa(pm.get('/admin/planejamento/rgf').status_code == 200 and 'Relatório completo' in pm.get('/admin/planejamento/rreo').text, 'painel: abas RREO e RGF')
a, per = PL.ultimo_devido('RREO', hoje)
r = pm.post('/admin/planejamento/lrf', data={'csrf': c, 'dem': 'RREO', 'ano': a, 'periodo': per}, files={'arquivo': ('rreo.pdf', b'%PDF-1.4 rreo completo', 'application/pdf')})
pd = db.um(B, "SELECT * FROM planejamento_anexos WHERE demonstrativo='RREO'")
checa(pd and pd['ano'] == a and pd['periodo'] == per, 'relatório completo do RREO juntado')
checa(pd and pd['url'] in pt.get(f'/transparencia/relatorios-fiscais?relatorio=RREO&ano={a}&periodo={per}').text, 'PDF aparece no portal junto dos números')

# ---------- autoavaliação ----------
o = db.um('plataforma', 'SELECT * FROM orgaos WHERE banco=%s', (B,))
R = pntp_auto.medir(o, hoje, rotas={'/_p/busca'})
checa(R['11.5']['itens'] and R['11.5']['itens']['disponibilidade'] and R['11.5']['itens']['atualidade'] and 'motivos' in R['11.5'], f"11.5 automático: {R['11.5']}")
checa(R['11.6']['itens'] and R['11.6']['itens']['atualidade'], f"11.6 automático: {R['11.6']}")
checa(R['11.8']['itens']['disponibilidade'] and R['11.9']['itens']['disponibilidade'] and R['11.10']['itens']['disponibilidade'], f"11.8 a 11.10: {R['11.8']} {R['11.9']} {R['11.10']}")
checa(not R['11.10']['itens']['serie'] and str(ANO - 2) in R['11.10']['motivos']['serie'], f"11.10: série aponta o ano que falta: {R['11.10']['motivos']}")
db.exe(B, "DELETE FROM planejamento WHERE tipo='ldo'")
R = pntp_auto.medir(o, hoje, rotas={'/_p/busca'})
checa(not R['11.9']['itens']['disponibilidade'] and 'nenhum LDO' in R['11.9']['det'].lower() or 'LDO' in R['11.9']['det'], 'sem LDO: critério não atendido')
t = pm.get('/admin/pntp').text
checa('/admin/planejamento/ppa' in t and '/admin/planejamento/rgf' in t, 'autoavaliação leva ao lugar de cadastrar')
# Câmara: só RGF
cm = TestClient(app, base_url='http://cmbora.localhost')
checa(cm.get('/transparencia/planejamento').status_code == 404, 'Câmara: sem página do planejamento')
checa(cm.get('/transparencia/relatorios-fiscais').status_code == 200, 'Câmara: relatórios fiscais (RGF)')
db.exe(B, 'DELETE FROM planejamento'); db.exe(B, 'DELETE FROM planejamento_anexos')
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE '%%(TESTEPLAN)%%'")
print('ERROS', erros or 'nenhum')
t = pt.get('/transparencia/relatorios-fiscais?ano=2026')
for x in ('Base legal:', 'Fonte:', 'atualizado em', 'Baixar CSV', 'Baixar JSON'):
    checa(x in t.text, f'página dos relatórios: falta "{x}"')
checa(pt.get('/dados/relatorios-fiscais.json').status_code == 200, 'JSON da base')
print('ERROS2', erros or 'nenhum')
