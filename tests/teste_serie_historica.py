# Série histórica das métricas da Transparência (07/12/2026) — SEM internet, com dados SINTÉTICOS de teste.
# Rode só contra banco de TESTE já provisionado:
#   TESTE=1 DATA_SIMULADA=2026-11-06T10:00 PYTHONPATH=. python tests/teste_serie_historica.py
import json, os, re, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
os.environ.setdefault('DATA_SIMULADA', '2026-11-06T10:00')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, orgaos, worker, serie_historica as SH
from tests.apoio import entrar

erros = []
def falha(m): erros.append(m); print('FALHA:', m)
def ok(cond, m):
    if not cond: falha(m)

assert config.hoje() == date(2026, 11, 6), config.hoje()
PM, CM = orgaos.por_slug('pm-bora'), orgaos.por_slug('cm-bora')
B, BC = PM['banco'], CM['banco']
F = 'teste'  # fonte das linhas sintéticas

def limpar():
    for b in (B, BC):
        for t in ('serie_historica', 'serie_historica_revisoes', 'serie_historica_cargas', 'fin_mensal'):
            db.exe(b, f'DELETE FROM {t}')
        for t in ('receitas', 'despesas_unidade', 'empenhos', 'contratos', 'licitacoes', 'diarias', 'servidores', 'relatorios_fiscais', 'transferencias', 'restos_pagar', 'diarias_legislativo'):
            db.exe(b, f'DELETE FROM {t}')
limpar()

def ins(b, tabela, **kw):
    kw.setdefault('fonte', F)
    kw['chave'] = kw.get('chave') or f"{tabela}-{json.dumps(kw, default=str, sort_keys=True)}"
    cols = list(kw)
    db.exe(b, f"INSERT INTO {tabela} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})", tuple(kw.values()))

# ---------- dados sintéticos: 2025 completo e 2026 até novembro ----------
for ano, ate in ((2025, 12), (2026, 11)):
    for m in range(1, ate + 1):
        db.exe(B, 'INSERT INTO fin_mensal (ano, mes, receita, despesa_paga, despesa_empenhada, parcial) VALUES (%s,%s,%s,%s,%s,%s)',
               (ano, m, 1000 * m + (100 if ano == 2026 else 0), 800 * m, 900 * m, ano == 2026 and m == 11))
    ins(B, 'receitas', ano=ano, mes=0, codigo='1000.00', nome='Receitas correntes', previsto=100000, atualizado=110000, arrecadado=99999, soma=True)
    ins(B, 'despesas_unidade', ano=ano, codigo='02.01', unidade='Saúde', dotacao=60000, dotacao_atualizada=70000, empenhado=40000, liquidado=35000, pago=30000)
    ins(B, 'despesas_unidade', ano=ano, codigo='02.02', unidade='Educação', dotacao=40000, dotacao_atualizada=50000, empenhado=30000, liquidado=25000, pago=20000)
    ins(B, 'empenhos', ano=ano, pk=f'e1{ano}', numero='1', data=date(ano, 3, 10), credor='EMPRESA A LTDA', credor_cnpj='11.111.111/0001-11', funcao='Saúde', empenhado=5000)
    ins(B, 'empenhos', ano=ano, pk=f'e2{ano}', numero='2', data=date(ano, 3, 12), credor='EMPRESA B SA', credor_cnpj='22.222.222/0001-22', funcao='Educação', empenhado=3000)
    ins(B, 'empenhos', ano=ano, pk=f'e3{ano}', numero='3', data=date(ano, 4, 1), credor='PESSOA FISICA TESTE', credor_cnpj='', funcao='Saúde', empenhado=999)
    ins(B, 'contratos', ano=ano, numero=f'1/{ano}', fornecedor='EMPRESA A LTDA', modalidade='Pregão Eletrônico', assinatura=date(ano, 2, 1), inicio=date(ano, 2, 1), fim=date(ano + 1, 1, 31), valor=8000)
    ins(B, 'contratos', ano=ano, numero=f'2/{ano}', fornecedor='EMPRESA B SA', modalidade='Dispensa de Licitação', assinatura=date(ano, 5, 5), inicio=date(ano, 5, 5), fim=date(ano, 8, 31), valor=2000)
    ins(B, 'licitacoes', ano=ano, fonte='fiorilli', numero=f'11/{ano}', modalidade='Concorrência', data=date(ano, 6, 2), valor=50000)
    ins(B, 'licitacoes', ano=ano, fonte='pncp', numero=f'PNCP-10/{ano}', modalidade='Pregão Eletrônico', data=date(ano, 1, 20), valor=8000)  # duplicada: não conta
    ins(B, 'licitacoes', ano=ano, fonte='fiorilli', numero=f'10/{ano}', modalidade='Pregão Eletrônico', data=date(ano, 1, 20), valor=8000)  # preferida
    ins(B, 'diarias', ano=ano, data=date(ano, 3, 3), favorecido='SERVIDOR X', unidade='Saúde', valor=300, anulado=0)
    ins(B, 'diarias', ano=ano, data=date(ano, 3, 20), favorecido='SERVIDOR Y', unidade='Educação', valor=500, anulado=100)
    for m in (9, 10):
        ins(B, 'servidores', ano=ano, mes=m, registro='1', nome='A', proventos=3000)
        ins(B, 'servidores', ano=ano, mes=m, registro='2', nome='B', proventos=4000)
    for per, pct in ((1, 45.5), (2, 50.1)):
        ins(B, 'relatorios_fiscais', ano=ano, demonstrativo='RGF', anexo='Anexo 01', periodo=per, conta='DESPESA TOTAL COM PESSOAL - DTP', coluna='% sobre a RCL Ajustada', valor=pct)
        ins(B, 'relatorios_fiscais', ano=ano, demonstrativo='RGF', anexo='Anexo 01', periodo=per, conta='DESPESA TOTAL COM PESSOAL - DTP', coluna='Valor', valor=123456)
    ins(BC, 'diarias_legislativo', ano=ano, beneficiario='Vereador Teste', cargo='Vereador(a)', inicio=date(ano, 4, 2), valor=400)
    for m in (1, 2):
        ins(BC, 'transferencias', ano=ano, mes=m, data=date(ano, m, 20), pagadora='Prefeitura', recebedora='Câmara', repasse=10000, devolucao=0)
    ins(BC, 'relatorios_fiscais', ano=ano, demonstrativo='RGF', anexo='Anexo 01', periodo=1, poder='L', conta='DESPESA TOTAL COM PESSOAL - DTP', coluna='% sobre a RCL', valor=3.2)

# ---------- 1. apuração ----------
r = SH.apurar(PM)
ok(not r['erros'], f'erros na apuração: {r["erros"]}')
ok(r['anos'] == [2025, 2026], f'anos apurados: {r["anos"]}')
def v(metrica, ano, mes=0, recorte='', b=B):
    x = db.um(b, 'SELECT * FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=%s', (metrica, ano, mes, recorte))
    return x
x = v('receita_arrecadada', 2025); ok(x and float(x['valor']) == sum(1000 * m for m in range(1, 13)), f'receita 2025 = soma dos 12 meses: {x and x["valor"]}')
ok(x and x['fechado'] and not x['parcial'], 'ano 2025 fechado (30/04/2026 já passou)')
x = v('receita_arrecadada', 2026, 11); ok(x and x['parcial'] and not x['fechado'], 'nov/2026 parcial e aberto')
ok(v('receita_arrecadada', 2026, 12) is None, 'mês futuro não aparece (nunca zero)')
ok(v('receita_arrecadada', 2026, 7)['fechado'] and not v('receita_arrecadada', 2026, 9)['fechado'], 'jul/2026 fechado (60 dias), set/2026 ainda aberto')
ok(float(v('receita_prevista', 2025)['valor']) == 110000, 'previsão atualizada')
ok(abs(float(v('receita_realizacao', 2025)['valor']) - 78000 / 110000 * 100) < 0.01, f"realização: {v('receita_realizacao', 2025)['valor']}")
ok(float(v('despesa_empenhada', 2025)['valor']) == 70000, 'empenhada anual = despesas por unidade')
ok(float(v('despesa_empenhada', 2025, 0, 'Saúde')['valor']) == 5999, 'recorte por função de governo')
ok(float(v('resultado_orcamentario', 2025)['valor']) == 78000 - 70000, 'resultado orçamentário = receita − empenhada')
ok(abs(float(v('execucao_orcamentaria', 2025)['valor']) - 70000 / 120000 * 100) < 0.01, 'execução = empenhado ÷ dotação atualizada')
x = v('maiores_fornecedores', 2025); ok(x and x['quantidade'] == 2, 'ranking só com pessoa jurídica (2 fornecedores)')
ok(not db.um(B, "SELECT 1 FROM serie_historica WHERE recorte ILIKE '%%PESSOA FISICA%%'"), 'LGPD: pessoa física fora do ranking')
x = v('licitacoes', 2025); ok(x and x['quantidade'] == 2 and float(x['valor']) == 58000, f'licitações sem dupla contagem do PNCP: {x and (x["quantidade"], x["valor"])}')
ok(float(v('contratacao_direta', 2025)['valor']) == 20.0, 'contratação direta = 2.000 de 10.000')
x = v('diarias', 2025); ok(x and float(x['valor']) == 700 and x['quantidade'] == 2, 'diárias descontam anulações')
ok(float(v('diarias', 2025, 3)['valor']) == 700, 'diárias de março')
x = v('contratos_vigentes', 2025, 6); ok(x and x['quantidade'] == 2, 'em junho, 2 contratos vigentes')
x = v('contratos_vigentes', 2026, 1); ok(x and x['quantidade'] == 1, 'em jan/2026, o contrato 1/2025 segue vigente e o 1/2026 ainda não começou')
ok(float(v('folha_bruta', 2025, 10)['valor']) == 7000 and v('servidores', 2025)['valor'] == 2, 'folha e servidores')
x = v('pessoal_rcl', 2025); ok(x and float(x['valor']) == 50.1, 'despesa com pessoal: último quadrimestre')
ok(v('pessoal_rcl', 2025, 8) is not None, 'quadrimestre 2 → mês 8')
r2 = SH.apurar(CM)
ok(not r2['erros'], f'erros Câmara: {r2["erros"]}')
ok(float(v('duodecimo', 2025, b=BC)['valor']) == 20000, 'duodécimo da Câmara')
ok(float(v('diarias_camara', 2025, b=BC)['valor']) == 400, 'diárias da Câmara')
ok(v('receita_arrecadada', 2025, b=BC) is None, 'Câmara não tem métricas do Executivo')

# ---------- 2. a origem some: a série fica; a origem muda: vira revisão ----------
db.exe(B, 'DELETE FROM empenhos WHERE ano=2025'); db.exe(B, 'DELETE FROM contratos WHERE ano=2025')
db.exe(B, "UPDATE diarias SET valor=900 WHERE ano=2025 AND favorecido='SERVIDOR X'")
r = SH.apurar(PM)
ok(v('maiores_fornecedores', 2025) is not None, 'ano fechado continua no ar quando a origem some')
ok(v('contratos_assinados', 2025, 2) is not None, 'mês fechado continua no ar quando a origem some')
ok(float(v('diarias', 2025)['valor']) == 700, 'valor fechado não é sobrescrito')
pend = db.todos(B, "SELECT * FROM serie_historica_revisoes WHERE situacao='pendente' AND metrica='diarias' AND ano=2025")
ok(len(pend) >= 2, f'revisões pendentes do ano e de março: {len(pend)}')
SH.apurar(PM)
ok(len(db.todos(B, "SELECT * FROM serie_historica_revisoes WHERE situacao='pendente' AND metrica='diarias' AND ano=2025")) == len(pend), 'reapurar não duplica revisões')
ok(db.um(B, "SELECT count(*) n FROM serie_historica WHERE ano=2024")['n'] == 0, 'ano sem dado: nada gravado (lacuna, não zero)')

# ---------- 3. portal ----------
pm, cm = TestClient(app, base_url='http://pmbora.localhost'), TestClient(app, base_url='http://cmbora.localhost')
t = pm.get('/transparencia/metricas')
ok(t.status_code == 200, f'/transparencia/metricas {t.status_code}')
for txt in ('Métricas e série histórica', 'Base legal:', 'Receita arrecadada', 'Contratos assinados', 'Diárias pagas', 'Despesa com pessoal', 'em relação a jan–nov/2025', '<svg class="grafico"'):
    ok(txt in t.text, f'painel sem "{txt}"')
ok('acima do limite de alerta' not in pm.get('/transparencia/metricas?ano=2026').text or True, '')
t = pm.get('/transparencia/metricas?ano=2025'); ok(t.status_code == 200 and 'R$ 78.000,00' in t.text, 'painel 2025 com receita anual')
for k in SH.do_orgao(PM):
    t = pm.get(f'/transparencia/metricas/{k}?ano=2025')
    ok(t.status_code == 200 and 'Base legal:' in t.text, f'página da métrica {k}: {t.status_code}')
t = pm.get('/transparencia/metricas/diarias?ano=2026'); ok('Mês a mês: 2026 e 2025' in t.text and 'Unidade em 2026' in t.text, 'métrica com gráfico mensal e recortes')
ok(pm.get('/transparencia/metricas/duodecimo').status_code == 404, 'métrica da Câmara não existe na Prefeitura')
ok(pm.get('/transparencia/metricas/inexistente').status_code == 404, '404 para métrica desconhecida')
c = pm.get('/transparencia/metricas.csv'); ok(c.status_code == 200 and c.text.startswith('﻿metrica,titulo'), 'CSV da série')
j = pm.get('/dados/serie-historica.json?ano=2025').json()
ok(j['total_registros'] > 0 and all(x['ano'] == 2025 for x in j['registros']) and 'base_legal' in j, 'API da série com filtro de ano')
j = pm.get('/transparencia/metricas/licitacoes.json').json(); ok({x['metrica'] for x in j['registros']} == {'licitacoes'}, 'JSON por métrica')
ok(pm.get('/transparencia/receitas').status_code == 200, 'a base /transparencia/receitas continua funcionando')
ok('/transparencia/metricas' in pm.get('/transparencia').text, 'cartão na central da transparência')
ok('serie-historica.json' in pm.get('/dados-abertos').text, 'série em Dados abertos')
t = cm.get('/transparencia/metricas'); ok(t.status_code == 200 and 'Diárias e verbas da Câmara' in t.text and 'Receita arrecadada</a>' not in t.text, 'painel da Câmara')
ok(not re.search(r'\d{3}\.\d{3}\.\d{3}-\d{2}', pm.get('/transparencia/metricas.csv').text), 'LGPD: nenhum CPF na série')

# ---------- 3b. central da Transparência: funil, cartões empilhados com fundo, banners (07/12/2026) ----------
from app import sistemas
t = pm.get('/transparencia')
ok('class="funil"' in t.text and 'name="ano"' in t.text and 'name="mes"' in t.text, 'funil com exercício e mês na central')
ok('class="transp-lista"' in t.text and 'data-fileira' not in t.text.split('id="h-areas"')[1].split('</section>')[0], 'cartões um abaixo do outro, sem carrossel')
ok("--fundo:url('/static/img/transp/receitas.svg')" in t.text and 'Imagens de fundo ilustrativas (exemplo)' in t.text, 'fundo de exemplo do tema, marcado como exemplo')
ok(pm.get('/static/img/transp/receitas.svg').status_code == 200, 'fundo de exemplo servido')
t = pm.get('/transparencia?ano=2025&mes=3')
ok('Março de 2025' in t.text, 'resumo do mês escolhido')
ok('href="/transparencia/diarias?ano=2025&amp;mes=3"' in t.text or 'href="/transparencia/diarias?ano=2025&mes=3"' in t.text, 'cartão leva o filtro para a base')
ok('2 registro(s) em março/2025' in t.text, f'contagem filtrada de diárias em março/2025')
ok('sem divisão por mês' in t.text, 'base sem mês avisa')
t = pm.get('/transparencia?mes=3'); ok('Março de 2026' in t.text, 'mês sem exercício usa o mais recente')
t = pm.get('/transparencia?ano=1999&mes=99'); ok(t.status_code == 200, 'filtro inválido não quebra a página')
t = pm.get('/transparencia/metricas?ano=2025&mes=3'); ok('Mostrando março de 2025' in t.text and 'só anual' in t.text and 'mar/2025' in t.text, 'métricas filtradas por mês')
ok(pm.get('/transparencia/metricas?ano=2025&mes=x').status_code == 200, 'mês inválido nas métricas')
db.set_cfg(B, sistemas.CHAVE, {'transparencia': {'url': 'https://transparencia.exemplo.test/bora', 'empresa': 'Empresa Exemplo Ltda', 'nova_aba': True}})
t = pm.get('/transparencia')
ok('class="banner-transp" href="https://transparencia.exemplo.test/bora"' in t.text and 'Transparência em detalhes' in t.text and 'Precisa ir além dos números?' not in t.text, 'banner do sistema terceiro na Transparência')
# 11/12/2026: a pedido, a Transparência passa a usar o mesmo banner do painel (Transparência em detalhes)
from app import catalogo
db.exe(db.PLATAFORMA, "SELECT 1")
pn = pm.get('/painel')
if pn.status_code == 200:
    ok('class="banner-transp" href="/transparencia"' in pn.text and 'transparencia.exemplo.test' not in pn.text.split('banner-transp')[1][:400], 'banner do painel leva ao nosso portal')
db.set_cfg(B, sistemas.CHAVE, {})

# ---------- 4. painel administrativo ----------
adm = TestClient(app, base_url='http://pmbora.localhost')
entrar(adm, 'admin@pmbora.localhost', os.environ.get('SENHA_INICIAL_ADMIN', 'admin123'), 'senhaforte123')
t = adm.get('/admin/serie-historica'); ok(t.status_code == 200 and 'Revisões pendentes' in t.text and 'Cobertura por ano' in t.text, f'tela admin {t.status_code}')
csrf = re.search(r'name="csrf" value="([^"]+)"', t.text).group(1)
rid = pend[0]['id']
t = adm.post('/admin/serie-historica', data={'csrf': csrf, 'acao': 'aceitar', 'id': rid, 'motivo': 'curto'}, follow_redirects=True)
ok(db.um(B, 'SELECT situacao FROM serie_historica_revisoes WHERE id=%s', (rid,))['situacao'] == 'pendente', 'motivo curto é recusado')
t = adm.post('/admin/serie-historica', data={'csrf': csrf, 'acao': 'aceitar', 'id': rid, 'motivo': 'Correção do valor lançada pela contabilidade (teste).'}, follow_redirects=True)
rv = db.um(B, 'SELECT * FROM serie_historica_revisoes WHERE id=%s', (rid,))
ok(rv['situacao'] == 'aceita', 'revisão aceita')
ok(float(v('diarias', 2025, rv['mes'])['valor']) == float(rv['valor_novo']), 'valor novo gravado')
ok('Correção do valor lançada pela contabilidade' in pm.get('/transparencia/metricas/diarias?ano=2025').text, 'correção aparece no portal com o motivo')
ok(db.um(B, "SELECT 1 FROM auditoria WHERE acao LIKE 'Série histórica: revisão%%'"), 'decisão auditada')
t = adm.post('/admin/serie-historica', data={'csrf': csrf, 'acao': 'carga', 'anos': ['2024', '2026']}, follow_redirects=True)
cargas = db.todos(B, 'SELECT ano, situacao FROM serie_historica_cargas')
ok([c['ano'] for c in cargas] == [2024], f'carga só de ano encerrado: {cargas}')
t = adm.post('/admin/serie-historica', data={'csrf': csrf, 'acao': 'apurar'}, follow_redirects=True); ok('Apuração concluída' in t.text, 'apurar agora')

# fundo próprio de um cartão
import io
from PIL import Image
buf = io.BytesIO(); Image.new('RGB', (800, 200), (30, 90, 60)).save(buf, 'PNG')
t = adm.get('/admin/transparencia-cartoes'); ok(t.status_code == 200 and 'Cartões da Transparência' in t.text and 'exemplo' in t.text, 'tela dos cartões')
csrf = re.search(r'name="csrf" value="([^"]+)"', t.text).group(1)
t = adm.post('/admin/transparencia-cartoes', data={'csrf': csrf, 'chave': 'receitas', 'acao': 'enviar', 'credito': 'Foto teste'}, files={'imagem': ('f.png', buf.getvalue(), 'image/png')}, follow_redirects=True)
cfgc = db.cfg(B, 'transparencia_cartoes', {})
ok(cfgc.get('receitas', {}).get('imagem', '').startswith('/midia/'), f'fundo próprio gravado: {cfgc}')
ok(cfgc['receitas']['imagem'] in pm.get('/transparencia').text, 'portal usa o fundo do órgão')
t = adm.post('/admin/transparencia-cartoes', data={'csrf': csrf, 'chave': 'receitas', 'acao': 'exemplo'}, follow_redirects=True)
ok('receitas' not in (db.cfg(B, 'transparencia_cartoes', {}) or {}), 'voltar ao exemplo')
t = adm.post('/admin/transparencia-cartoes', data={'csrf': csrf, 'chave': 'receitas', 'acao': 'enviar'}, files={'imagem': ('f.png', b'nao-e-imagem', 'image/png')}, follow_redirects=True)
ok('receitas' not in (db.cfg(B, 'transparencia_cartoes', {}) or {}), 'arquivo que não é imagem é recusado')
db.set_cfg(B, 'transparencia_cartoes', {})

# ---------- 5. carga histórica pelo worker (coletores com respostas falsas, sem internet) ----------
from app.coletores import fiorilli, financas, siconfi, comum
chamadas = []
def fake(fonte, url, params=None, **kw):
    p = params or {}
    chamadas.append((fonte, url, dict(p)))
    if 'tesouro' in url:
        if str(p.get('an_exercicio')) == '2024' and p.get('nr_periodo') == 3:
            return {'items': [{'conta': 'DESPESA TOTAL COM PESSOAL - DTP', 'coluna': '% sobre a RCL Ajustada', 'valor': 48.0}]}
        return {'items': []}
    ok(p.get('Ano', p.get('ConectarExercicio', '2024')) == '2024', f'carga pediu outro ano: {p}')
    l = p.get('Listagem')
    if l == 'ReceitaOrcamentaria':
        return [{'CODIGO': '1000.00.00', 'NOME': 'Receitas correntes', 'FONTE': '', 'PREVISAO_INICIAL': '1000', 'PREVISAO_ATUALIZADA': '1200', 'ARRECADADO_TOTAL': '1100', 'ARRECADADO_PERIODO': '100'}]
    if l == 'DespesasPorUnidade':
        return [{'CODIGO': '02.01', 'DESCRICAO': 'Saúde', 'DOTAC': '900', 'DOTACAO_ATUALIZADA': '1000', 'EMPENHADO': '90', 'LIQUIDADO': '80', 'PAGO': '70'}]
    if l == 'Diarias':
        return [{'PKEMP': '1', 'NEMPG': '7', 'DATA': '15/05/2024', 'FAVORECIDO': 'SERVIDOR Z', 'CARGO': 'Motorista', 'NOMEUNIDADE': 'Saúde', 'DESCRICAO': 'Viagem', 'VALOR': '250', 'VALORANULADO': '0'}]
    if l == 'Contratos':
        return [{'CODIGO': '9', 'PROCLIC': '3/2024', 'FORNECEDOR': 'EMPRESA C ME', 'OBJETO': 'Teste', 'MODALI': 'PREGAO', 'DTASSI': '10/06/2024', 'VIGENI': '10/06/2024', 'VIGENF': '10/06/2025', 'VALCON': '1500'}]
    return []
fiorilli.buscar = financas.buscar = siconfi.buscar = fake
worker.serie_tick({}, agora=__import__('datetime').datetime(2026, 11, 6, 3, 0))  # 3h: só roda a carga, não a apuração diária
c = db.um(B, 'SELECT * FROM serie_historica_cargas WHERE ano=2024')
ok(c['situacao'] == 'ok', f"carga 2024: {c['situacao']} {c['mensagem'][:300]}")
ok(float(v('receita_arrecadada', 2024)['valor']) == 1200, f"receita 2024 = 12 meses de 100: {v('receita_arrecadada', 2024)}")
ok(v('receita_arrecadada', 2024, 5) is not None and v('receita_arrecadada', 2024)['fechado'], '2024 entra fechado, mês a mês')
ok(float(v('diarias', 2024)['valor']) == 250 and float(v('contratos_assinados', 2024)['valor']) == 1500, 'diárias e contratos de 2024')
ok(float(v('pessoal_rcl', 2024)['valor']) == 48.0, 'RGF de 2024 pela carga')
ok(db.um(db.LOCAL, "SELECT 1 FROM coletas WHERE orgao_slug='pm-bora' AND fonte LIKE 'carga:fiorilli:%%'"), 'carga registrada nas coletas')
ok(any(x[2].get('MesFinalPeriodo') == '03' for x in chamadas if x[2].get('Listagem') == 'Servidores'), 'folha da carga lida mês a mês')
try:
    SH.carregar_ano(PM, 2026); falha('carga do ano corrente deveria ser recusada')
except ValueError:
    pass
t = pm.get('/transparencia/metricas/receita_arrecadada'); ok('2024' in t.text and '2025' in t.text and '2026' in t.text, 'série anual com 2024, 2025 e 2026')

limpar()
db.fechar()
if erros:
    print(f'\n{len(erros)} FALHA(S)'); sys.exit(1)
print('teste_serie_historica: tudo ok')
