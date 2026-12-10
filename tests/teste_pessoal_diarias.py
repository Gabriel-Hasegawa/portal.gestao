# Pedido de 09/12/2026 (PNTP 6.1 a 6.5, 7.1 e 7.2): folha completa no ano, padrão remuneratório, estagiários e terceirizados
# com declaração de inexistência, diárias lidas do histórico e tabela de valores das diárias. APIs simuladas, dados FICTÍCIOS.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, pessoal as PS, diarias as DI
from app.coletores import fiorilli as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B, CM = 'bd_pm_bora', 'bd_cm_bora'
hoje = config.hoje(); ANO = hoje.year
for b in (B, CM):
    for t in ('estagiarios', 'terceirizados', 'diarias_complemento', 'diarias_tabelas'):
        db.exe(b, f'DELETE FROM {t}')
    db.set_cfg(b, 'pessoal_listas', {})

# ---------- leitura do histórico ----------
ref = date(2026, 12, 7)
a = DI.analisar('Ref. as diárias dos dias 27 e 30 de novembro e 01, 02 e 03 de dezembro, conforme documentação em anexo.', ref)
checa(a['quantidade'] == 5 and a['saida'] == date(2026, 11, 27) and a['retorno'] == date(2026, 12, 3) and not a['destino'], f'datas por extenso: {a}')
a = DI.analisar('Ref. as diárias dos dias 27 de nnovembro e 02 de dezembro, conforme documentação em anexo.', ref)
checa(a['quantidade'] == 2 and a['saida'] == date(2026, 11, 27), f'mês com letra repetida: {a}')
a = DI.analisar('Ref. a diária do dia 05/03 , conforme documentação em anexo.', date(2026, 3, 9))
checa(a['quantidade'] == 1 and a['saida'] == date(2026, 3, 5), f'dd/mm: {a}')
a = DI.analisar(DI.MODELO, ref)
checa(a['quantidade'] == 3 and a['saida'] == date(2026, 12, 3) and a['retorno'] == date(2026, 12, 5) and a['destino'] == 'Bauru/SP'
      and a['finalidade'].startswith('acompanhar paciente'), f'modelo com rótulos: {a}')
a = DI.analisar('Diária do dia 10 de setembro para levar pacientes a Jaú/SP.', date(2026, 9, 15))
checa(a['destino'] == 'Jaú/SP' and a['quantidade'] == 1, f'destino sem rótulo: {a}')
a = DI.analisar('Ref. as diárias dos dias 16, 19, 20 e 23, conforme documentação em anexo.', date(2026, 6, 25))
checa(a['quantidade'] == 4 and a['saida'] == date(2026, 6, 16) and a['retorno'] == date(2026, 6, 23), f'dias sem o mês: {a}')
a = DI.analisar('Ref. as diárias dos dias 28, 29 e 30, conforme documentação em anexo.', date(2026, 7, 2))
checa(a['saida'] == date(2026, 6, 28), f'dias sem o mês, do mês anterior: {a}')
a = DI.analisar('Ref. a diária do dia 30 de dezembro', date(2027, 1, 5))
checa(a['saida'] == date(2026, 12, 30), f'virada do ano: {a}')

# ---------- folha: meses que faltam no ano e padrão remuneratório ----------
P = {'base': 'http://fiorilli.invalid/transparencia/VersaoJson/', 'empresa': '2'}
pedidos = []
def api(fonte, url, params):
    if 'Pessoal/' in url:
        m = int(params['MesFinalPeriodo'])
        pedidos.append(m)
        if m > hoje.month:
            return []
        return [{'REGISTRO': 'T901', 'CONTRATO': '1', 'NOME': 'MARIA TESTE DA SILVA', 'CARGO': 'Motorista', 'VINCULO': 'Celetista', 'UNIDADE': 'SAUDE', 'DATAADMISSAO': '01/02/2020',
                 'PROVENTOS': '3000,00', 'HORASEMANAL': '40', 'REFSALATUAL': '1401', 'NOMEREFSALATUAL': 'MOTORISTA', 'VALORINICIALCARGO': '2500,50', 'NUMDOCCRIACAOCARGO': '286/1991'},
                {'REGISTRO': 'T902', 'CONTRATO': '1', 'NOME': 'JOSE TESTE', 'CARGO': 'Motorista', 'VINCULO': 'Celetista', 'UNIDADE': 'SAUDE', 'DATAADMISSAO': '01/02/2021',
                 'PROVENTOS': '3100,00', 'HORASEMANAL': '40', 'REFSALATUAL': '1401', 'NOMEREFSALATUAL': 'MOTORISTA', 'VALORINICIALCARGO': '2500,50', 'NUMDOCCRIACAOCARGO': '0/0'}]
    if 'Despesas/' in url and params.get('Listagem') == 'Diarias':
        d = hoje.strftime('%d/%m/%Y') + ' 00:00:00'
        return [{'PKEMP': '1', 'NUMEROLIQUIDACAO': '1', 'ORDEMPAGAMENTO': '1', 'DATA': d, 'NEMPG': '9001', 'FAVORECIDO': 'MARIA TESTE DA SILVA - SERVIDOR PUBLICO', 'CARGO': '',
                 'NOMEUNIDADE': 'SAUDE', 'DESCRICAO': f'Diárias de {hoje:%d/%m/%Y} a {hoje:%d/%m/%Y} (1 diária). Destino: Bauru/SP. Motivo: levar paciente ao hospital.', 'VALOR': '50', 'VALORANULADO': '0', 'QUANT': ''},
                {'PKEMP': '2', 'NUMEROLIQUIDACAO': '1', 'ORDEMPAGAMENTO': '2', 'DATA': d, 'NEMPG': '9002', 'FAVORECIDO': 'JOSE TESTE', 'CARGO': 'Motorista',
                 'NOMEUNIDADE': 'SAUDE', 'DESCRICAO': f'Ref. a diária do dia {hoje.day} de {DI_MES}, conforme documentação em anexo.', 'VALOR': '50', 'VALORANULADO': '0', 'QUANT': ''}]
    return []
DI_MES = [k for k, v in DI.MESES.items() if v == hoje.month][0]
o_b = F.buscar
F.buscar = api
try:
    db.exe(B, "DELETE FROM servidores WHERE ano=%s", (ANO,))
    db.exe(B, "DELETE FROM diarias WHERE ano=%s", (ANO,))
    n = F.servidores(B, P, ANO, hoje)
    meses = sorted(x['mes'] for x in db.todos(B, 'SELECT DISTINCT mes FROM servidores WHERE ano=%s', (ANO,)))
    checa(meses == list(range(1, hoje.month + 1)), f'folha: todos os meses do ano ({meses}, pedidos {pedidos})')
    s = db.um(B, "SELECT * FROM servidores WHERE ano=%s AND registro='T901' ORDER BY mes DESC LIMIT 1", (ANO,))
    checa(s and float(s['valor_inicial']) == 2500.5 and 'MOTORISTA' in s['referencia'] and s['ato_cargo'] == '286/1991', f'referência e valor inicial: {s}')
    pedidos.clear()
    F.servidores(B, P, ANO, hoje)
    checa(len(pedidos) <= 2, f'meses já guardados não são pedidos de novo: {pedidos}')
    F.diarias(B, P, ANO, hoje)
    X = {x['empenho']: x for x in db.todos(B, 'SELECT * FROM diarias WHERE ano=%s', (ANO,))}
    m1, m2 = X.get(f'9001/{ANO}') or {}, X.get(f'9002/{ANO}') or {}
    checa(m1.get('destino') == 'Bauru/SP' and m1.get('quantidade') == 1 and m1.get('finalidade') == 'levar paciente ao hospital' and m1.get('cargo') == 'Motorista'
          and m1.get('cargo_origem') == 'folha', f'diária completa com cargo da folha: {m1}')
    checa(m2.get('saida') == hoje and not m2.get('destino') and DI.falta(m2) == ['destino', 'motivo'], f'diária sem destino: {m2} {DI.falta(m2)}')
finally:
    F.buscar = o_b

# ---------- painel ----------
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/pessoal/estagiarios')
checa(t.status_code == 200 and '/admin/pessoal/terceirizados' in t.text and '/admin/pessoal/folha' in t.text and 'declaração de inexistência' in t.text, f'aba Estagiários ({t.status_code})')
t = pm.get('/admin/pessoal/folha')
checa(t.status_code == 200 and 'Meses da folha' in t.text, f'aba Folha ({t.status_code})')
c = tok(pm, '/admin/pessoal/estagiarios')
r = pm.post('/admin/pessoal/salvar', data={'csrf': c, 'aba': 'estagiarios', 'nome': '', 'inicio': f'{ANO}-02-01'})
checa('nome' in r.text and not db.um(B, 'SELECT 1 x FROM estagiarios'), 'estagiário sem nome não salva')
r = pm.post('/admin/pessoal/salvar', data={'csrf': c, 'aba': 'estagiarios', 'nome': 'Ana Estagiária Teste', 'instituicao': 'Faculdade Teste', 'curso': 'Direito',
                                           'lotacao': 'Procuradoria', 'carga_horaria': '30', 'bolsa': '1.000,00', 'inicio': f'{ANO - 1}-08-01', 'fim': f'{ANO}-07-31'})
e = db.um(B, 'SELECT * FROM estagiarios')
checa(e and e['ano'] == ANO - 1 and float(e['bolsa']) == 1000, f'estagiário salvo: {e}')
for a_ in (ANO - 3,):
    pm.post('/admin/pessoal/declarar', data={'csrf': c, 'aba': 'estagiarios', 'ano': a_})
r = pm.post('/admin/pessoal/declarar', data={'csrf': c, 'aba': 'estagiarios', 'ano': ANO})
checa('não cabe' in r.text and str(ANO) not in PS.declaracoes(B, 'estagiarios'), 'declaração não cabe em ano com estagiário')
pm.post('/admin/pessoal/conferir', data={'csrf': c, 'aba': 'estagiarios'})
r = pm.post('/admin/pessoal/salvar', data={'csrf': c, 'aba': 'terceirizados', 'nome': 'Carlos Terceiro', 'funcao': '', 'empresa': 'Limpa Tudo Ltda', 'inicio': f'{ANO}-01-01'})
checa('função' in r.text and not db.um(B, 'SELECT 1 x FROM terceirizados'), 'terceirizado sem função não salva')
for a_ in range(ANO - 3, ANO + 1):
    pm.post('/admin/pessoal/declarar', data={'csrf': c, 'aba': 'terceirizados', 'ano': a_})
checa(len(PS.declaracoes(B, 'terceirizados')) == 4, f"declarações de terceirizados: {PS.declaracoes(B, 'terceirizados')}")
# diárias: pagamentos, complemento e tabela de valores
t = pm.get('/admin/diarias/pagamentos')
checa(t.status_code == 200 and 'Destino:' in t.text and '/admin/diarias/completar/' in t.text and 'Tabela de valores' in t.text, f'Diárias → Pagamentos ({t.status_code})')
c = tok(pm, '/admin/diarias/pagamentos')
r = pm.post('/admin/diarias/completar', data={'csrf': c, 'id': m2['id'], 'destino': 'Marília/SP', 'finalidade': 'Curso de capacitação'})
y = db.um(B, 'SELECT * FROM diarias WHERE id=%s', (m2['id'],))
checa(y['destino'] == 'Marília/SP' and not DI.falta(y), f'complemento à mão: {y}')
F.buscar = api
try:
    F.diarias(B, P, ANO, hoje)
finally:
    F.buscar = o_b
y = db.um(B, 'SELECT * FROM diarias WHERE id=%s', (m2['id'],))
checa(y['destino'] == 'Marília/SP' and y['finalidade'] == 'Curso de capacitação', 'a coleta não desfaz o complemento')
t = pm.get('/admin/diarias/valores?novo=1')
checa(t.status_code == 200 and 'data-ato-busca' in t.text, f'nova tabela de valores com busca na Legislação ({t.status_code})')
lid = (db.um(B, 'SELECT id FROM legislacao ORDER BY id LIMIT 1') or {}).get('id')
r = pm.post('/admin/diarias/valores/salvar', data={'csrf': c, 'inicio': f'{ANO - 5}-01-01', 'norma': 'Decreto Teste nº 1/2021', 'legislacao_id': lid or '',
            'cat_0': 'Prefeito e secretários', 'de_0': '150,00', 'fe_0': '300,00', 'fp_0': '', 'cat_1': 'Demais servidores', 'de_1': '50,00', 'fe_1': '120,00', 'cat_2': '', 'de_2': ''})
xs = DI.tabelas(B)
checa(len(xs) == 1 and len(xs[0]['valores']) == 2 and float(xs[0]['valores'][1]['dentro_estado']) == 50 and xs[0]['fim'] is None, f'tabela de valores salva: {xs}')
r = pm.post('/admin/diarias/valores/salvar', data={'csrf': c, 'inicio': f'{ANO}-01-01', 'norma': 'Decreto Teste nº 9/' + str(ANO), 'cat_0': 'Todos', 'de_0': '80,00'})
xs = DI.tabelas(B)
checa(len(xs) == 2 and xs[1]['fim'] == date(ANO - 1, 12, 31), f'tabela anterior termina na véspera da nova: {[(x["inicio"], x["fim"]) for x in xs]}')

# ---------- portal ----------
pt = TestClient(app, base_url='http://pmbora.localhost')
t = pt.get('/transparencia/estagiarios')
checa(t.status_code == 200 and 'Ana Estagiária Teste' in t.text and 'Faculdade Teste' in t.text and 'Baixar CSV' in t.text, f'base Estagiários ({t.status_code})')
checa('Ana Estagiária Teste' in pt.get(f'/transparencia/estagiarios?ano={ANO - 1}').text, 'filtro de ano pelo período do contrato')
t = pt.get(f'/transparencia/estagiarios?ano={ANO - 3}')
checa('Ana Estagiária Teste' not in t.text and 'Declaração de inexistência' in t.text, 'ano com declaração mostra a declaração')
t = pt.get(f'/transparencia/terceirizados?ano={ANO}')
checa(t.status_code == 200 and 'Declaração de inexistência' in t.text and 'Não houve terceirizados' in t.text, f'terceirizados: declaração ({t.status_code})')
checa('Ana Estagiária Teste' in pt.get('/transparencia/estagiarios.csv').text, 'CSV de estagiários')
t = type('T', (), {'text': pt.get('/transparencia/tema/pessoal').text + pt.get('/transparencia/tema/diarias').text})
checa(all(f'href="{h}' in t.text for h in ('/transparencia/estagiarios', '/transparencia/terceirizados', '/transparencia/padrao-remuneratorio', '/transparencia/diarias-valores')), 'cartões na Transparência')
t = pt.get('/transparencia/padrao-remuneratorio')
checa(t.status_code == 200 and 'Motorista' in t.text and '2.500,50' in t.text and 'Baixar CSV' in t.text, f'padrão remuneratório ({t.status_code})')
checa('Motorista' in pt.get('/transparencia/padrao-remuneratorio.csv').text, 'CSV do padrão remuneratório')
t = pt.get('/transparencia/diarias-valores')
checa(t.status_code == 200 and 'Decreto Teste nº 9/' in t.text and '80,00' in t.text and 'Tabelas de outros períodos' in t.text, f'valores das diárias ({t.status_code})')
checa('150,00' in pt.get(f'/transparencia/diarias-valores?ano={ANO - 2}').text, 'valores de um ano anterior')
t = pt.get('/transparencia/diarias')
checa('Bauru/SP' in t.text and 'Marília/SP' in t.text and 'Destino' in t.text, 'base Diárias com destino')

# ---------- autoavaliação ----------
pm_o = db.um('plataforma', 'SELECT * FROM orgaos WHERE banco=%s', (B,))
R = pntp_auto.medir(pm_o, hoje, rotas={'/_p/busca'})
checa(R['6.4']['itens']['disponibilidade'] and R['6.4']['itens']['atualidade'], f"6.4: {R['6.4']}")
checa(not R['6.4']['itens']['serie'] and str(ANO - 2) in R['6.4']['motivos']['serie'] and str(ANO - 1) not in R['6.4']['motivos']['serie'], f"6.4: série ({R['6.4']['motivos']['serie']})")
checa(all(R['6.5']['itens'].values()), f"6.5 pelas declarações: {R['6.5']}")
checa(R['6.3']['itens']['disponibilidade'], f"6.3: {R['6.3']}")
checa(R['7.1']['itens']['disponibilidade'] and R['7.1']['itens']['atualidade'], f"7.1 medido pelos dados: {R['7.1']}")
checa(R['7.2']['itens']['disponibilidade'] and R['7.2']['itens']['serie'], f"7.2: {R['7.2']}")
t = pm.get('/admin/pntp').text
checa('/admin/pessoal/estagiarios' in t and '/admin/diarias/valores' in t, 'autoavaliação leva ao lugar de cadastrar')
# Câmara
cm = TestClient(app, base_url='http://cmbora.localhost')
entrar(cm, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
checa(cm.get('/admin/diarias/pagamentos').status_code == 404, 'Câmara: sem a aba de pagamentos coletados')
t = cm.get('/admin/diarias')
checa(t.status_code == 200 and '/admin/diarias/valores' in t.text, 'Câmara: Diárias e verbas com a aba Tabela de valores')
checa(cm.get('/admin/diarias/valores').status_code == 200 and cm.get('/admin/pessoal/terceirizados').status_code == 200, 'Câmara: tabela de valores e pessoal')
for b in (B, CM):
    for t_ in ('estagiarios', 'terceirizados', 'diarias_complemento', 'diarias_tabelas'):
        db.exe(b, f'DELETE FROM {t_}')
    db.set_cfg(b, 'pessoal_listas', {})
print('ERROS', erros or 'nenhum')
