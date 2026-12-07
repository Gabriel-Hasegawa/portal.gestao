"""Métricas da Transparência com série histórica (07/12/2026).

Os coletores leem só o ano corrente e substituem o que a fonte devolve. Aqui cada métrica é APURADA a partir das bases já
coletadas (receitas, despesas, empenhos, contratos, licitações, diárias, pessoal, RGF, repasses) e o número de cada mês e
de cada ano fica gravado em `serie_historica`. Assim a série continua no ar mesmo que a fonte deixe de devolver anos antigos.

Regras:
- Nada é estimado. Ano sem dado na base de origem fica sem número (lacuna), nunca zero.
- Período encerrado fica FECHADO: o mês, 60 dias depois do fim; o ano, em 30/04 do ano seguinte (prazo das contas anuais,
  LRF, art. 51). Fechado não é sobrescrito: se a fonte mudar depois, a diferença vira uma REVISÃO que o órgão aceita ou
  recusa no painel, com motivo; as aceitas aparecem na página da métrica.
- Anos anteriores entram pela CARGA HISTÓRICA (painel ou linha de comando), que roda os mesmos coletores para o ano pedido.

Linha de comando (só no servidor):
  python -m app.serie_historica apurar [slug]
  python -m app.serie_historica carga <slug> 2021-2025
"""
import calendar, csv, io, sys, traceback
from datetime import date, datetime, timedelta
from decimal import Decimal
from html import escape
from markupsafe import Markup
from . import config, db

LAI, LRF, L4320, L14133 = 'LAI (Lei 12.527/2011)', 'LRF (LC 101/2000)', 'Lei 4.320/1964', 'Lei 14.133/2021'
DIAS_FECHA_MES = 60

# ---------- períodos ----------
def ultimo_dia(ano, mes):
    return date(ano, mes, calendar.monthrange(ano, mes)[1])

def fecha_em(ano, mes):
    """Data a partir da qual o período não muda mais sem revisão."""
    return date(ano + 1, 4, 30) if mes == 0 else ultimo_dia(ano, mes) + timedelta(days=DIAS_FECHA_MES)

def meses_ate(ano, hoje):
    return 12 if ano < hoje.year else (hoje.month if ano == hoje.year else 0)

def _f(v):
    return None if v is None else float(v)

# ---------- consultas de apoio ----------
def _n(b, sql, p=()):
    return (db.um(b, sql, p) or {}).get('n') or 0

def _fonte_pref(b, tabela, ano, ordem):
    """Algumas bases têm a mesma informação vinda de duas fontes (ex.: licitações do sistema e do PNCP): usa uma só."""
    tem = {r['fonte'] for r in db.todos(b, f'SELECT DISTINCT fonte FROM {tabela} WHERE ano=%s', (ano,))}
    return next((f for f in ordem if f in tem), next(iter(sorted(tem)), None))

def _por_mes(b, sql, p, ano, hoje):
    """[(mes, valor, quantidade)] só até o mês corrente."""
    lim = meses_ate(ano, hoje)
    return [(int(r['mes']), _f(r['v']), r.get('q')) for r in db.todos(b, sql, p) if r['mes'] and 1 <= int(r['mes']) <= lim]

def _L(mes, valor, qtd=None, recorte='', origem=''):
    return {'mes': mes, 'recorte': recorte, 'valor': None if valor is None else round(float(valor), 2), 'quantidade': None if qtd is None else int(qtd), 'origem': origem}

# ---------- cálculo de cada métrica: devolve a lista de linhas, ou None se o ano não tem dado na origem ----------
def c_receita_arrecadada(b, ano, hoje):
    lim = meses_ate(ano, hoje)
    fm = [(int(r['mes']), _f(r['receita'])) for r in db.todos(b, 'SELECT mes, receita FROM fin_mensal WHERE ano=%s AND receita IS NOT NULL ORDER BY mes', (ano,)) if r['mes'] <= lim]
    origem = 'Sistema contábil — movimento de cada mês'
    if not fm:
        fm = _por_mes(b, 'SELECT mes, sum(arrecadado) v FROM receitas WHERE ano=%s AND mes BETWEEN 1 AND 12 AND soma GROUP BY mes', (ano,), ano, hoje)
        fm = [(m, v) for m, v, _ in fm]
        origem = 'Receitas — linhas mensais'
    acum = db.um(b, 'SELECT count(*) n, sum(arrecadado) v FROM receitas WHERE ano=%s AND mes=0 AND soma', (ano,))
    linhas = [_L(m, v, origem=origem) for m, v in fm]
    completo = fm and {m for m, _ in fm} == set(range(1, lim + 1))
    if completo:
        linhas.append(_L(0, sum(v or 0 for _, v in fm), origem=origem))
    elif acum and acum['n']:
        linhas.append(_L(0, acum['v'], origem='Receitas — acumulado no ano'))
    elif fm:
        linhas.append(_L(0, sum(v or 0 for _, v in fm), origem=origem + ' (meses disponíveis)'))
    return linhas or None

def c_receita_prevista(b, ano, hoje):
    r = db.um(b, 'SELECT count(*) n, sum(atualizado) v FROM receitas WHERE ano=%s AND mes=0 AND soma', (ano,))
    if not r['n']:
        r = db.um(b, 'SELECT count(*) n, sum(atualizado) v FROM receitas WHERE ano=%s AND soma AND mes=(SELECT max(mes) FROM receitas WHERE ano=%s AND soma)', (ano, ano))
    return [_L(0, r['v'], origem='Receitas — previsão atualizada')] if r['n'] and r['v'] is not None else None

def c_receita_realizacao(b, ano, hoje):
    arr, prev = _CACHE.get((b, 'receita_arrecadada', ano)), _CACHE.get((b, 'receita_prevista', ano))
    if arr is None or not prev:
        return None
    return [_L(0, arr / prev * 100, origem='Arrecadada ÷ previsão atualizada')]

def c_despesa_empenhada(b, ano, hoje):
    lim = meses_ate(ano, hoje)
    fm = [(int(r['mes']), _f(r['v'])) for r in db.todos(b, 'SELECT mes, despesa_empenhada v FROM fin_mensal WHERE ano=%s AND despesa_empenhada IS NOT NULL', (ano,)) if r['mes'] <= lim]
    origem = 'Sistema contábil — movimento de cada mês'
    if not fm and _n(b, 'SELECT count(*) n FROM empenhos WHERE ano=%s', (ano,)):
        fm = [(m, v) for m, v, _ in _por_mes(b, 'SELECT extract(month from data)::int mes, sum(empenhado) v FROM empenhos WHERE ano=%s AND data IS NOT NULL GROUP BY 1', (ano,), ano, hoje)]
        origem = 'Empenhos — pela data do empenho (anulações descontadas)'
    linhas = [_L(m, v, origem=origem) for m, v in fm]
    du = db.um(b, 'SELECT count(*) n, sum(empenhado) v FROM despesas_unidade WHERE ano=%s', (ano,))
    if du['n']:
        linhas.append(_L(0, du['v'], origem='Despesas por unidade — acumulado no ano'))
    elif fm:
        linhas.append(_L(0, sum(v or 0 for _, v in fm), origem=origem))
    for r in db.todos(b, "SELECT funcao, sum(empenhado) v, count(*) q FROM empenhos WHERE ano=%s AND funcao<>'' GROUP BY funcao ORDER BY 2 DESC", (ano,)):
        linhas.append(_L(0, r['v'], r['q'], recorte=r['funcao'], origem='Empenhos por função de governo'))
    return linhas or None

def _so_unidade(campo, nome):
    def fn(b, ano, hoje):
        if not _n(b, 'SELECT count(*) n FROM despesas_unidade WHERE ano=%s', (ano,)):
            return None
        linhas = [_L(0, db.um(b, f'SELECT sum({campo}) v FROM despesas_unidade WHERE ano=%s', (ano,))['v'], origem=f'Despesas por unidade — {nome}')]
        for r in db.todos(b, f'SELECT unidade, sum({campo}) v FROM despesas_unidade WHERE ano=%s AND {campo} IS NOT NULL GROUP BY unidade ORDER BY 2 DESC', (ano,)):
            linhas.append(_L(0, r['v'], recorte=r['unidade'], origem=f'Despesas por unidade — {nome}'))
        return linhas
    return fn

def c_despesa_paga(b, ano, hoje):
    lim = meses_ate(ano, hoje)
    fm = [(int(r['mes']), _f(r['v'])) for r in db.todos(b, 'SELECT mes, despesa_paga v FROM fin_mensal WHERE ano=%s AND despesa_paga IS NOT NULL', (ano,)) if r['mes'] <= lim]
    linhas = [_L(m, v, origem='Sistema contábil — movimento de cada mês') for m, v in fm]
    du = db.um(b, 'SELECT count(*) n, sum(pago) v FROM despesas_unidade WHERE ano=%s', (ano,))
    if du['n']:
        linhas.append(_L(0, du['v'], origem='Despesas por unidade — acumulado no ano'))
    elif fm:
        linhas.append(_L(0, sum(v or 0 for _, v in fm), origem='Sistema contábil — soma dos meses'))
    return linhas or None

def c_execucao(b, ano, hoje):
    emp, dot = _CACHE.get((b, 'despesa_empenhada', ano)), _CACHE.get((b, 'dotacao_atualizada', ano))
    return [_L(0, emp / dot * 100, origem='Empenhado ÷ dotação atualizada')] if emp is not None and dot else None

def c_resultado(b, ano, hoje):
    rec, emp = _CACHE.get((b, 'receita_arrecadada', ano)), _CACHE.get((b, 'despesa_empenhada', ano))
    return [_L(0, rec - emp, origem='Receita arrecadada − despesa empenhada')] if rec is not None and emp is not None else None

def c_restos(b, ano, hoje):
    r = db.um(b, 'SELECT count(*) n, sum(coalesce(empenhado,0) - coalesce(pago,0)) v FROM restos_pagar WHERE ano=%s', (ano,))
    return [_L(0, r['v'], r['n'], origem='Restos a pagar — inscrito menos pago')] if r['n'] else None

def c_fornecedores(b, ano, hoje):
    """Só pessoa jurídica (com CNPJ): pessoa física nunca entra em ranking (LGPD)."""
    tot = db.um(b, "SELECT count(DISTINCT credor_cnpj) q, sum(empenhado) v FROM empenhos WHERE ano=%s AND credor_cnpj<>''", (ano,))
    if not tot['q']:
        return None
    linhas = [_L(0, tot['v'], tot['q'], origem='Empenhos a pessoas jurídicas')]
    for r in db.todos(b, "SELECT max(credor) credor, credor_cnpj, sum(empenhado) v, count(*) q FROM empenhos WHERE ano=%s AND credor_cnpj<>'' GROUP BY credor_cnpj ORDER BY 3 DESC LIMIT 15", (ano,)):
        linhas.append(_L(0, r['v'], r['q'], recorte=f"{r['credor']} ({r['credor_cnpj']})", origem='Empenhos a pessoas jurídicas'))
    return linhas

def c_contratos_assinados(b, ano, hoje):
    if not _n(b, 'SELECT count(*) n FROM contratos WHERE ano=%s', (ano,)):
        return None
    o = 'Contratos — pela data de assinatura'
    linhas = [_L(m, v, q, origem=o) for m, v, q in _por_mes(b, 'SELECT extract(month from assinatura)::int mes, sum(valor) v, count(*) q FROM contratos WHERE ano=%s AND assinatura IS NOT NULL GROUP BY 1', (ano,), ano, hoje)]
    t = db.um(b, 'SELECT sum(valor) v, count(*) q FROM contratos WHERE ano=%s', (ano,))
    linhas.append(_L(0, t['v'], t['q'], origem='Contratos do exercício'))
    for r in db.todos(b, "SELECT coalesce(nullif(modalidade,''),'Não informada') m, sum(valor) v, count(*) q FROM contratos WHERE ano=%s GROUP BY 1 ORDER BY 2 DESC NULLS LAST", (ano,)):
        linhas.append(_L(0, r['v'], r['q'], recorte=r['m'], origem='Contratos por modalidade'))
    return linhas

def c_contratos_vigentes(b, ano, hoje):
    """Estoque no último dia de cada mês (início ≤ dia ≤ fim). Usa contratos de qualquer exercício já coletado."""
    if not _n(b, 'SELECT count(*) n FROM contratos WHERE ano<=%s AND inicio IS NOT NULL AND fim IS NOT NULL', (ano,)):
        return None
    lim, linhas = meses_ate(ano, hoje), []
    for m in range(1, lim + 1):
        d = min(ultimo_dia(ano, m), hoje)
        r = db.um(b, 'SELECT count(*) q, sum(valor) v FROM contratos WHERE inicio<=%s AND fim>=%s', (d, d))
        linhas.append(_L(m, r['v'] or 0, r['q'], origem='Contratos com vigência no último dia do mês'))
    if linhas:
        linhas.append(dict(linhas[-1], mes=0))
    return linhas or None

def c_contratacao_direta(b, ano, hoje):
    t = db.um(b, "SELECT count(*) q, sum(valor) v, count(*) FILTER (WHERE modalidade ILIKE '%%dispensa%%' OR modalidade ILIKE '%%inexig%%') qd, "
                 "sum(valor) FILTER (WHERE modalidade ILIKE '%%dispensa%%' OR modalidade ILIKE '%%inexig%%') vd FROM contratos WHERE ano=%s", (ano,))
    if not t['q'] or not t['v']:
        return None
    return [_L(0, (_f(t['vd']) or 0) / float(t['v']) * 100, t['qd'], origem='Contratos por dispensa ou inexigibilidade ÷ total contratado')]

def c_licitacoes(b, ano, hoje):
    f = _fonte_pref(b, 'licitacoes', ano, ('fiorilli', 'govbr', 'pncp'))
    if not f:
        return None
    o = f'Licitações — pela data do processo (fonte: {f})'
    linhas = [_L(m, v, q, origem=o) for m, v, q in _por_mes(b, 'SELECT extract(month from data)::int mes, sum(valor) v, count(*) q FROM licitacoes WHERE ano=%s AND fonte=%s AND data IS NOT NULL GROUP BY 1', (ano, f), ano, hoje)]
    t = db.um(b, 'SELECT sum(valor) v, count(*) q FROM licitacoes WHERE ano=%s AND fonte=%s', (ano, f))
    linhas.append(_L(0, t['v'], t['q'], origem=o))
    for r in db.todos(b, "SELECT coalesce(nullif(modalidade,''),'Não informada') m, sum(valor) v, count(*) q FROM licitacoes WHERE ano=%s AND fonte=%s GROUP BY 1 ORDER BY 3 DESC", (ano, f)):
        linhas.append(_L(0, r['v'], r['q'], recorte=r['m'], origem='Licitações por modalidade'))
    return linhas

def c_diarias(b, ano, hoje):
    if not _n(b, 'SELECT count(*) n FROM diarias WHERE ano=%s', (ano,)):
        return None
    o = 'Diárias — pela data do pagamento (anulações descontadas)'
    linhas = [_L(m, v, q, origem=o) for m, v, q in _por_mes(b, 'SELECT extract(month from data)::int mes, sum(coalesce(valor,0)-coalesce(anulado,0)) v, count(*) q FROM diarias WHERE ano=%s AND data IS NOT NULL GROUP BY 1', (ano,), ano, hoje)]
    t = db.um(b, 'SELECT sum(coalesce(valor,0)-coalesce(anulado,0)) v, count(*) q FROM diarias WHERE ano=%s', (ano,))
    linhas.append(_L(0, t['v'], t['q'], origem='Diárias do exercício'))
    for r in db.todos(b, "SELECT coalesce(nullif(unidade,''),'Não informada') u, sum(coalesce(valor,0)-coalesce(anulado,0)) v, count(*) q FROM diarias WHERE ano=%s GROUP BY 1 ORDER BY 2 DESC", (ano,)):
        linhas.append(_L(0, r['v'], r['q'], recorte=r['u'], origem='Diárias por unidade'))
    return linhas

def c_diarias_camara(b, ano, hoje):
    if not _n(b, 'SELECT count(*) n FROM diarias_legislativo WHERE ano=%s', (ano,)):
        return None
    o = 'Diárias e verbas — pela data de início'
    linhas = [_L(m, v, q, origem=o) for m, v, q in _por_mes(b, 'SELECT extract(month from inicio)::int mes, sum(valor) v, count(*) q FROM diarias_legislativo WHERE ano=%s AND inicio IS NOT NULL GROUP BY 1', (ano,), ano, hoje)]
    t = db.um(b, 'SELECT sum(valor) v, count(*) q FROM diarias_legislativo WHERE ano=%s', (ano,))
    linhas.append(_L(0, t['v'], t['q'], origem='Diárias e verbas do exercício'))
    for r in db.todos(b, "SELECT coalesce(nullif(cargo,''),'Não informado') c, sum(valor) v, count(*) q FROM diarias_legislativo WHERE ano=%s GROUP BY 1 ORDER BY 2 DESC", (ano,)):
        linhas.append(_L(0, r['v'], r['q'], recorte=r['c'], origem='Diárias e verbas por cargo'))
    return linhas

def c_folha(b, ano, hoje):
    meses = _por_mes(b, 'SELECT mes, sum(proventos) v, count(DISTINCT registro) q FROM servidores WHERE ano=%s GROUP BY mes', (ano,), ano, hoje)
    if not meses:
        return None
    o = 'Pessoal — remuneração bruta do mês'
    return [_L(m, v, q, origem=o) for m, v, q in meses] + [_L(0, sum(v or 0 for _, v, _ in meses), origem=o + f' (soma de {len(meses)} mês(es) coletado(s))')]

def c_servidores(b, ano, hoje):
    meses = _por_mes(b, 'SELECT mes, count(DISTINCT registro) v, count(DISTINCT registro) q FROM servidores WHERE ano=%s GROUP BY mes', (ano,), ano, hoje)
    if not meses:
        return None
    linhas = [_L(m, v, q, origem='Pessoal — vínculos na folha do mês') for m, v, q in meses]
    return linhas + [dict(linhas[-1], mes=0)]

def c_pessoal_rcl(b, ano, hoje):
    rs = db.todos(b, "SELECT periodo, max(valor) v FROM relatorios_fiscais WHERE demonstrativo='RGF' AND ano=%s AND conta LIKE 'DESPESA TOTAL COM PESSOAL%%' "
                     "AND coluna LIKE '%%\\%%%%' GROUP BY periodo ORDER BY periodo", (ano,))
    rs = [r for r in rs if r['v'] is not None and 1 <= r['periodo'] <= 3]
    if not rs:
        return None
    linhas = [_L(r['periodo'] * 4, r['v'], origem=f"RGF Anexo 1 — {r['periodo']}º quadrimestre (Siconfi)") for r in rs]
    return linhas + [dict(linhas[-1], mes=0)]

def c_duodecimo(b, ano, hoje):
    meses = _por_mes(b, 'SELECT mes, sum(coalesce(repasse,0)-coalesce(devolucao,0)) v, count(*) q FROM transferencias WHERE ano=%s AND mes IS NOT NULL GROUP BY mes', (ano,), ano, hoje)
    if not meses:
        return None
    o = 'Repasses recebidos da Prefeitura (repasse menos devolução)'
    return [_L(m, v, q, origem=o) for m, v, q in meses] + [_L(0, sum(v or 0 for _, v, _ in meses), origem=o)]

# ---------- catálogo ----------
# fmt: moeda | qtd | pct.  anual: soma (o ano é a soma dos meses) | estoque (o ano é o último mês) | ano (só o ano)
# limite: linha de referência legal (pct), por tipo de órgão
EX, LG, AMBOS = ('executivo',), ('legislativo',), ('executivo', 'legislativo')
def _m(chave, grupo, titulo, fmt, anual, tipos, fn, desc, legal, base='', nota='', recorte='', limite=None, destaque=False, qtd=''):
    return chave, dict(chave=chave, grupo=grupo, titulo=titulo, fmt=fmt, anual=anual, tipos=tipos, fn=fn, desc=desc, legal=legal, base=base, nota=nota,
                       recorte=recorte, limite=limite or {}, destaque=destaque, qtd=qtd)

GRUPOS = [('receitas', 'Receitas'), ('despesas', 'Despesas'), ('contratacoes', 'Contratos e licitações'), ('diarias', 'Diárias'), ('pessoal', 'Pessoal'), ('repasses', 'Repasses')]
METRICAS = dict([
    _m('receita_arrecadada', 'receitas', 'Receita arrecadada', 'moeda', 'soma', EX, c_receita_arrecadada,
       'Quanto entrou nos cofres do município, sem dupla contagem (já descontadas as deduções, como o FUNDEB).',
       f'{LRF}, arts. 48, 48-A, II, e 53; {LAI}, art. 8º, § 1º, II.', base='receitas', destaque=True),
    _m('receita_prevista', 'receitas', 'Receita prevista (atualizada)', 'moeda', 'ano', EX, c_receita_prevista,
       'Previsão de arrecadação do ano na lei orçamentária, com as atualizações do exercício.', f'{LRF}, arts. 12 e 48; {L4320}, art. 51.', base='receitas'),
    _m('receita_realizacao', 'receitas', 'Realização da receita', 'pct', 'ano', EX, c_receita_realizacao,
       'Receita arrecadada em relação à previsão atualizada do ano.', f'{LRF}, arts. 9º e 13.', base='receitas', destaque=True,
       nota='No ano em andamento, o percentual sobe mês a mês até o fim do exercício.'),
    _m('despesa_empenhada', 'despesas', 'Despesa empenhada', 'moeda', 'soma', EX, c_despesa_empenhada,
       'Despesas já comprometidas (empenhadas), por mês e por função de governo (saúde, educação, etc.).',
       f'{LRF}, art. 48-A, I; {LAI}, art. 8º, § 1º, III; {L4320}, arts. 58 a 61.', base='empenhos', recorte='Função de governo', destaque=True),
    _m('despesa_liquidada', 'despesas', 'Despesa liquidada', 'moeda', 'ano', EX, _so_unidade('liquidado', 'liquidado'),
       'Despesas em que o bem foi entregue ou o serviço prestado e conferido (liquidação), por unidade orçamentária.',
       f'{LRF}, art. 48-A, I; {L4320}, art. 63.', base='despesas', recorte='Unidade orçamentária'),
    _m('despesa_paga', 'despesas', 'Despesa paga', 'moeda', 'soma', EX, c_despesa_paga,
       'Valores efetivamente pagos aos credores.', f'{LRF}, art. 48-A, I; {L4320}, art. 64.', base='despesas', destaque=True),
    _m('dotacao_atualizada', 'despesas', 'Orçamento autorizado (dotação atualizada)', 'moeda', 'ano', EX, _so_unidade('dotacao_atualizada', 'dotação atualizada'),
       'Quanto o orçamento do ano autoriza gastar, com os créditos adicionais, por unidade orçamentária.', f'{L4320}, arts. 40 a 46; {LRF}, art. 48.', base='despesas',
       recorte='Unidade orçamentária'),
    _m('execucao_orcamentaria', 'despesas', 'Execução do orçamento', 'pct', 'ano', EX, c_execucao,
       'Despesa empenhada em relação ao orçamento autorizado.', f'{LRF}, arts. 8º e 9º.', base='despesas'),
    _m('resultado_orcamentario', 'despesas', 'Resultado orçamentário', 'moeda', 'ano', EX, c_resultado,
       'Receita arrecadada menos despesa empenhada no ano. Positivo: superávit; negativo: déficit.', f'{L4320}, art. 102; {LRF}, art. 1º, § 1º.', destaque=True,
       nota='No ano em andamento, o resultado é parcial e muda até o encerramento do exercício.'),
    _m('restos_pagar', 'despesas', 'Restos a pagar em aberto', 'moeda', 'ano', EX, c_restos,
       'Despesas de anos anteriores ainda não pagas (inscrito menos pago).', f'{LRF}, art. 42; {L4320}, art. 36.', base='restos-a-pagar', qtd='empenhos'),
    _m('maiores_fornecedores', 'despesas', 'Maiores fornecedores (empenhado)', 'moeda', 'ano', EX, c_fornecedores,
       'Empresas que mais receberam empenhos no ano. Pessoas físicas não entram neste ranking (LGPD).', f'{LAI}, art. 8º, § 1º, III; {LRF}, art. 48-A, I.',
       base='empenhos', recorte='Fornecedor (pessoa jurídica)', qtd='fornecedores'),
    _m('contratos_assinados', 'contratacoes', 'Contratos assinados', 'moeda', 'soma', EX, c_contratos_assinados,
       'Quantidade e valor dos contratos assinados, por mês e por modalidade.', f'{L14133}, arts. 94 e 174; {LAI}, art. 8º, § 1º, IV.',
       base='contratos', recorte='Modalidade', destaque=True, qtd='contratos'),
    _m('contratos_vigentes', 'contratacoes', 'Contratos vigentes', 'moeda', 'estoque', EX, c_contratos_vigentes,
       'Contratos em vigor no último dia de cada mês e o valor somado deles.', f'{L14133}, arts. 105 a 107 e 174; {LAI}, art. 8º, § 1º, IV.', base='contratos', qtd='contratos',
       nota='Conta os contratos de todos os exercícios já coletados. Antes da carga dos anos anteriores, contratos antigos ainda vigentes podem faltar.'),
    _m('contratacao_direta', 'contratacoes', 'Contratação direta', 'pct', 'ano', EX, c_contratacao_direta,
       'Parte do valor contratado no ano por dispensa ou inexigibilidade de licitação.', f'{L14133}, arts. 72 a 75; {LAI}, art. 8º, § 1º, IV.', base='contratos',
       destaque=True, qtd='contratos diretos'),
    _m('licitacoes', 'contratacoes', 'Licitações abertas', 'moeda', 'soma', EX, c_licitacoes,
       'Processos de compra iniciados, com o valor estimado, por mês e por modalidade.', f'{L14133}, arts. 54 e 174; {LAI}, art. 8º, § 1º, IV.',
       base='licitacoes', recorte='Modalidade', destaque=True, qtd='processos',
       nota='Quando a mesma licitação vem do sistema da Prefeitura e do PNCP, conta-se uma fonte só (a do sistema).'),
    _m('diarias', 'diarias', 'Diárias pagas', 'moeda', 'soma', EX, c_diarias,
       'Quantidade e valor das diárias, por mês e por unidade.', f'{LAI}, art. 8º; {LRF}, art. 48-A, I.', base='diarias', recorte='Unidade', destaque=True, qtd='diárias'),
    _m('diarias_camara', 'diarias', 'Diárias e verbas da Câmara', 'moeda', 'soma', LG, c_diarias_camara,
       'Diárias, adiantamentos e verbas pagos a vereadores e servidores, por mês e por cargo.', f'PNTP 2026, critério 20.10; {LAI}, art. 8º.',
       base='diarias-camara', recorte='Cargo', destaque=True, qtd='lançamentos'),
    _m('folha_bruta', 'pessoal', 'Folha de pagamento (bruta)', 'moeda', 'soma', EX, c_folha,
       'Soma da remuneração bruta dos servidores em cada mês.', f'{LAI}, art. 8º; STF, ARE 652.777 (Tema 483).', base='servidores', destaque=True, qtd='vínculos',
       nota='A série mensal da folha começa no primeiro mês coletado; meses anteriores entram pela carga histórica.'),
    _m('servidores', 'pessoal', 'Servidores na folha', 'qtd', 'estoque', EX, c_servidores,
       'Número de vínculos na folha de cada mês.', f'{LAI}, art. 8º.', base='servidores'),
    _m('pessoal_rcl', 'pessoal', 'Despesa com pessoal ÷ receita corrente líquida', 'pct', 'estoque', AMBOS, c_pessoal_rcl,
       'Percentual informado no Relatório de Gestão Fiscal de cada quadrimestre.', f'{LRF}, arts. 19, 20, 22, 54 e 59, § 1º, II.', base='relatorios-fiscais', destaque=True,
       limite={'executivo': 54.0, 'legislativo': 6.0}),
    _m('duodecimo', 'repasses', 'Repasses da Prefeitura (duodécimo)', 'moeda', 'soma', LG, c_duodecimo,
       'Valores repassados pela Prefeitura à Câmara em cada mês, descontadas as devoluções.', 'Constituição, arts. 29-A e 168; LRF, art. 48-A, I.',
       base='transferencias', destaque=True),
])
ORDEM = list(METRICAS)  # as derivadas (realização, execução, resultado) vêm depois das que usam

def do_orgao(o):
    return {k: m for k, m in METRICAS.items() if o['tipo'] in m['tipos']}

# ---------- gravação com fechamento e revisões ----------
_CACHE = {}  # (banco, métrica, ano) -> valor anual apurado nesta rodada (para as derivadas)

def _difere(a, b):
    va, vb = a.get('valor'), b.get('valor')
    if (va is None) != (vb is None) or (va is not None and abs(float(va) - float(vb)) > 0.005):
        return True
    return (a.get('quantidade') or 0) != (b.get('quantidade') or 0)

def gravar(b, metrica, ano, linhas, hoje):
    """Grava o que mudou. Período fechado não é sobrescrito: a diferença vira revisão pendente. Devolve (gravadas, revisões)."""
    existentes = {(r['mes'], r['recorte']): r for r in db.todos(b, 'SELECT * FROM serie_historica WHERE metrica=%s AND ano=%s', (metrica, ano))}
    novas = {(l['mes'], l['recorte']): l for l in linhas}
    g = rv = 0
    with db.conn(b) as c, c.transaction():
        for k, l in novas.items():
            mes, rec = k
            e = existentes.get(k)
            if e and e['fechado']:
                if _difere(e, l):
                    pend = c.execute("SELECT id, valor_novo, qtd_nova FROM serie_historica_revisoes WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=%s AND situacao='pendente'",
                                     (metrica, ano, mes, rec)).fetchone()
                    if pend is None:
                        c.execute('INSERT INTO serie_historica_revisoes (metrica, ano, mes, recorte, valor_antes, valor_novo, qtd_antes, qtd_nova, origem) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                                  (metrica, ano, mes, rec, e['valor'], l['valor'], e['quantidade'], l['quantidade'], l['origem']))
                        rv += 1
                    elif _difere({'valor': pend['valor_novo'], 'quantidade': pend['qtd_nova']}, l):
                        c.execute('UPDATE serie_historica_revisoes SET valor_novo=%s, qtd_nova=%s, origem=%s, detectada_em=now() WHERE id=%s', (l['valor'], l['quantidade'], l['origem'], pend['id']))
                else:  # a fonte voltou ao valor fechado: a revisão pendente perde o sentido
                    c.execute("DELETE FROM serie_historica_revisoes WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=%s AND situacao='pendente'", (metrica, ano, mes, rec))
                continue
            parcial = ano == hoje.year and (mes == 0 or mes == hoje.month)
            fechado = not parcial and hoje > fecha_em(ano, mes)
            if e and not _difere(e, l) and e['parcial'] == parcial and e['fechado'] == fechado and e['origem'] == l['origem']:
                continue
            c.execute("""INSERT INTO serie_historica (metrica, ano, mes, recorte, valor, quantidade, origem, parcial, fechado, apurado_em) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
                         ON CONFLICT (metrica, ano, mes, recorte) DO UPDATE SET valor=EXCLUDED.valor, quantidade=EXCLUDED.quantidade, origem=EXCLUDED.origem,
                         parcial=EXCLUDED.parcial, fechado=EXCLUDED.fechado, apurado_em=now()""",
                      (metrica, ano, mes, rec, l['valor'], l['quantidade'], l['origem'][:300], parcial, fechado))
            g += 1
        for k, e in existentes.items():  # recorte ou mês que sumiu da origem: sai, se o período ainda estiver aberto
            if k not in novas and not e['fechado']:
                c.execute('DELETE FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=%s', (metrica, ano, k[0], k[1]))
    return g, rv

def anos_com_dados(b):
    fontes = ['receitas', 'despesas_unidade', 'empenhos', 'contratos', 'licitacoes', 'diarias', 'servidores', 'relatorios_fiscais', 'fin_mensal', 'transferencias',
              'restos_pagar', 'diarias_legislativo']
    return sorted({r['ano'] for r in db.todos(b, ' UNION '.join(f'SELECT DISTINCT ano FROM {t}' for t in fontes))})

def apurar(o, anos=None, hoje=None):
    """Apura todas as métricas do órgão para os anos pedidos (padrão: todos os anos com dado). Devolve um resumo."""
    hoje = hoje or config.hoje()
    b = o['banco']
    anos = sorted(set(anos or anos_com_dados(b)))
    tot = {'anos': anos, 'gravadas': 0, 'revisoes': 0, 'lacunas': 0, 'erros': []}
    for ano in anos:
        if ano > hoje.year:
            continue
        for k, m in do_orgao(o).items():
            try:
                linhas = m['fn'](b, ano, hoje)
            except Exception as e:
                tot['erros'].append(f'{k} {ano}: {type(e).__name__}: {e}'[:300])
                traceback.print_exc()
                continue
            if linhas is None:
                tot['lacunas'] += 1
                _CACHE.pop((b, k, ano), None)
                continue
            if db.ENSAIO.get() is not None:
                continue
            g, rv = gravar(b, k, ano, linhas, hoje)
            tot['gravadas'] += g; tot['revisoes'] += rv
            atual = db.um(b, "SELECT valor FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=0 AND recorte=''", (k, ano))
            _CACHE[(b, k, ano)] = _f(atual['valor']) if atual else None
    if db.ENSAIO.get() is None:
        db.set_cfg(b, 'serie_historica', {'apurado_em': datetime.now().isoformat(timespec='seconds'), 'resumo': {k: v for k, v in tot.items() if k != 'erros'},
                                          'erros': tot['erros'][:20]})
    return tot

def decidir_revisao(b, rid, aceitar, motivo, usuario):
    r = db.um(b, "SELECT * FROM serie_historica_revisoes WHERE id=%s AND situacao='pendente'", (rid,))
    if not r:
        return None
    with db.conn(b) as c, c.transaction():
        if aceitar:
            c.execute("""INSERT INTO serie_historica (metrica, ano, mes, recorte, valor, quantidade, origem, parcial, fechado, apurado_em) VALUES (%s,%s,%s,%s,%s,%s,%s,FALSE,TRUE,now())
                         ON CONFLICT (metrica, ano, mes, recorte) DO UPDATE SET valor=EXCLUDED.valor, quantidade=EXCLUDED.quantidade, origem=EXCLUDED.origem, apurado_em=now()""",
                      (r['metrica'], r['ano'], r['mes'], r['recorte'], r['valor_novo'], r['qtd_nova'], r['origem'][:300]))
        c.execute('UPDATE serie_historica_revisoes SET situacao=%s, motivo=%s, usuario=%s, decidida_em=now() WHERE id=%s',
                  ('aceita' if aceitar else 'recusada', motivo[:1000], usuario[:120], rid))
    return r

# ---------- carga histórica (anos anteriores) ----------
def _fontes(o):
    return {f['fonte']: f['params'] or {} for f in db.todos(db.LOCAL, 'SELECT fonte, params FROM fontes WHERE orgao_id=%s AND ativo', (o['id'],))}

def carregar_ano(o, ano, hoje=None):
    """Roda os coletores do órgão para um ano já encerrado e apura as métricas. Devolve [(base, ok, n, msg)]."""
    hoje = hoje or config.hoje()
    if not (2000 <= ano < hoje.year):
        raise ValueError('A carga histórica é para anos encerrados (o ano corrente vem da coleta normal).')
    from .coletores import fiorilli, govbr, siconfi, financas, comum
    b, fim, res, fs = o['banco'], date(ano, 12, 31), [], _fontes(o)
    comum.ORGAO.set(o['slug'])
    def passo(nome, fn):
        try:
            n = fn()
            res.append((nome, True, n or 0, f'{n or 0} registro(s) de {ano}'))
        except Exception as e:
            res.append((nome, False, 0, f'{type(e).__name__}: {e}'[:300]))
    if 'fiorilli' in fs and fs['fiorilli'].get('base'):
        p = fs['fiorilli']
        for base in p.get('bases', []):
            if base == 'emendas' or base not in fiorilli.BASES:
                continue
            if base == 'servidores':
                passo('fiorilli:servidores', lambda: sum(fiorilli.servidores(b, p, ano, fim, mes_fixo=m) for m in range(1, 13)))
            else:
                passo(f'fiorilli:{base}', lambda base=base: fiorilli.BASES[base](b, p, ano, fim))
        if o['tipo'] == 'executivo' and p.get('empresa'):
            def mensal():
                n = 0
                for m in range(1, 13):
                    v = financas.ler_mes(p, ano, m)
                    if v['receita'] is None and v['despesa_paga'] is None:
                        continue
                    db.exe(b, """INSERT INTO fin_mensal (ano, mes, receita, despesa_paga, despesa_empenhada, parcial, coletado_em) VALUES (%s,%s,%s,%s,%s,FALSE,now())
                                 ON CONFLICT (ano, mes) DO UPDATE SET receita=EXCLUDED.receita, despesa_paga=EXCLUDED.despesa_paga,
                                 despesa_empenhada=EXCLUDED.despesa_empenhada, parcial=FALSE, coletado_em=now()""",
                           (ano, m, v['receita'], v['despesa_paga'], v['despesa_empenhada']))
                    n += 1
                return n
            passo('fiorilli:mensal', mensal)
    if 'govbr' in fs and fs['govbr'].get('base'):
        p = fs['govbr']
        pt, cache = govbr.Portal(p['base']), {}
        try:
            for base in p.get('bases', []):
                if base in govbr.BASES and base != 'servidores':
                    passo(f'govbr:{base}', lambda base=base: govbr.via_xml(pt, o, p, base, ano, fim, cache, forcar_completa=True)[0])
        finally:
            pt.fechar()
    if 'siconfi' in fs and fs['siconfi'].get('rgf_poder') and fs['siconfi'].get('ibge'):
        p = fs['siconfi']
        def rgf():
            n = 0
            for per in (1, 2, 3):
                itens = siconfi._itens('rgf', {'an_exercicio': ano, 'in_periodicidade': 'Q', 'nr_periodo': per, 'co_tipo_demonstrativo': 'RGF', 'no_anexo': 'RGF-Anexo 01',
                                               'co_esfera': 'M', 'co_poder': p['rgf_poder'], 'id_ente': p['ibge']})
                if itens:
                    n += comum.gravar(b, 'relatorios_fiscais', siconfi._linhas(itens, 'RGF', 'Anexo 01', ano, per, p['rgf_poder']))
            return n
        passo('siconfi:rgf_anexo01', rgf)
    for nome, ok, n, msg in res:
        comum.registrar(o['slug'], f'carga:{nome}', ok, n, msg)
    if not res:
        res.append(('fontes', False, 0, 'o órgão não tem fonte automática ativa (Fiorilli, GOVBR ou Siconfi) para a carga'))
    apurar(o, [ano], hoje)
    return res

def pedir_carga(b, anos, quem):
    n = 0
    for a in anos:
        if not db.um(b, "SELECT 1 FROM serie_historica_cargas WHERE ano=%s AND situacao IN ('pendente','rodando')", (a,)):
            db.exe(b, 'INSERT INTO serie_historica_cargas (ano, pedido_por) VALUES (%s,%s)', (a, quem[:120])); n += 1
    return n

def rodar_carga_pendente(o):
    """Worker: executa a carga pendente mais antiga do órgão (uma por chamada)."""
    b = o['banco']
    db.exe(b, "UPDATE serie_historica_cargas SET situacao='falha', mensagem='interrompida (o serviço reiniciou durante a carga)', fim=now() "
              "WHERE situacao='rodando' AND inicio < now() - interval '3 hours'")
    c = db.um(b, "UPDATE serie_historica_cargas SET situacao='rodando', inicio=now() WHERE id=(SELECT id FROM serie_historica_cargas WHERE situacao='pendente' ORDER BY id LIMIT 1) RETURNING *")
    if not c:
        return None
    try:
        res = carregar_ano(o, c['ano'])
        ok = any(x[1] for x in res)
        msg = '; '.join(f"{x[0]}: {'ok' if x[1] else 'falhou'} ({x[3]})" if not x[1] else f'{x[0]}: {x[2]}' for x in res)
    except Exception as e:
        ok, msg = False, f'{type(e).__name__}: {e}'
    db.exe(b, 'UPDATE serie_historica_cargas SET situacao=%s, mensagem=%s, fim=now() WHERE id=%s', ('ok' if ok else 'falha', msg[:2000], c['id']))
    return c['ano'], ok, msg

# ---------- leitura para as telas ----------
def linhas(b, metrica, ano=None, mes=None, recorte=''):
    w, p = ['metrica=%s'], [metrica]
    if ano is not None:
        w.append('ano=%s'); p.append(ano)
    if mes is not None:
        w.append('mes=%s'); p.append(mes)
    if recorte is not None:
        w.append('recorte=%s'); p.append(recorte)
    return db.todos(b, f"SELECT * FROM serie_historica WHERE {' AND '.join(w)} ORDER BY ano, mes, valor DESC NULLS LAST", p)

def anos_da_serie(b):
    return [r['ano'] for r in db.todos(b, 'SELECT DISTINCT ano FROM serie_historica ORDER BY ano DESC')]

def comparacao(b, m, ano, hoje):
    """Valor do ano e comparação com o anterior. No ano em andamento, compara o mesmo período (jan até o último mês com dado)."""
    atual = db.um(b, "SELECT * FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=0 AND recorte=''", (m['chave'], ano))
    if not atual:
        return None
    r = {'linha': atual, 'valor': _f(atual['valor']), 'qtd': atual['quantidade'], 'ant': None, 'periodo': str(ano), 'periodo_ant': str(ano - 1), 'var': None}
    meses = {x['mes']: x for x in linhas(b, m['chave'], ano) if x['mes']}
    if atual['parcial'] and m['anual'] == 'soma' and meses:
        ult = max(meses)
        ant = {x['mes']: x for x in linhas(b, m['chave'], ano - 1) if x['mes'] and x['mes'] <= ult}
        if set(ant) == set(range(1, ult + 1)) and set(meses) == set(range(1, ult + 1)):
            r['ant'] = sum(_f(x['valor']) or 0 for x in ant.values())
            r['valor'] = sum(_f(x['valor']) or 0 for x in meses.values())
            r['periodo'] = f'jan–{MES_CURTO[ult]}/{ano}'; r['periodo_ant'] = f'jan–{MES_CURTO[ult]}/{ano - 1}'
    elif not atual['parcial'] or m['anual'] == 'estoque':
        a = db.um(b, "SELECT valor FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=''",
                  (m['chave'], ano - 1, max(meses) if (atual['parcial'] and meses) else 0))
        if a and a['valor'] is not None:
            r['ant'] = _f(a['valor'])
            if atual['parcial'] and meses:
                r['periodo'] = f'{MES_CURTO[max(meses)]}/{ano}'; r['periodo_ant'] = f'{MES_CURTO[max(meses)]}/{ano - 1}'
    if r['ant'] is not None and r['valor'] is not None:
        if m['fmt'] == 'pct':
            r['var'] = ('pp', r['valor'] - r['ant'])
        elif r['ant'] and (r['ant'] > 0) == (r['valor'] > 0 or r['valor'] == 0):
            r['var'] = ('%', (r['valor'] - r['ant']) / abs(r['ant']) * 100)
    return r

def comparacao_mes(b, m, ano, mes):
    """Valor de um mês e o mesmo mês do ano anterior. Métrica só anual: devolve o ano, marcado com so_anual."""
    if m['anual'] == 'ano':
        r = comparacao(b, m, ano, config.hoje())
        if r:
            r['so_anual'] = True
        return r
    atual = db.um(b, "SELECT * FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=''", (m['chave'], ano, mes))
    if not atual:
        return None
    ant = db.um(b, "SELECT valor FROM serie_historica WHERE metrica=%s AND ano=%s AND mes=%s AND recorte=''", (m['chave'], ano - 1, mes))
    r = {'linha': atual, 'valor': _f(atual['valor']), 'qtd': atual['quantidade'], 'ant': _f(ant['valor']) if ant else None,
         'periodo': f'{MES_CURTO[mes]}/{ano}', 'periodo_ant': f'{MES_CURTO[mes]}/{ano - 1}', 'var': None, 'so_anual': False}
    if r['ant'] is not None and r['valor'] is not None:
        if m['fmt'] == 'pct':
            r['var'] = ('pp', r['valor'] - r['ant'])
        elif r['ant'] and (r['ant'] > 0) == (r['valor'] > 0 or r['valor'] == 0):
            r['var'] = ('%', (r['valor'] - r['ant']) / abs(r['ant']) * 100)
    return r

def revisoes_aceitas(b, metrica):
    return db.todos(b, "SELECT * FROM serie_historica_revisoes WHERE metrica=%s AND situacao='aceita' ORDER BY decidida_em DESC LIMIT 50", (metrica,))

# ---------- formatação ----------
MES_CURTO = ['ano', 'jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

def _num_br(v, casas=2):
    return f'{v:,.{casas}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')

def fmt(m, v, curto=False):
    if v is None:
        return '—'
    v = float(v)
    if m['fmt'] == 'pct':
        return _num_br(v, 1 if curto else 2) + '%'
    if m['fmt'] == 'qtd':
        return _num_br(v, 0)
    if not curto:
        return 'R$ ' + _num_br(v)
    a = abs(v)
    for lim, suf in ((1e9, ' bi'), (1e6, ' mi'), (1e3, ' mil')):
        if a >= lim:
            return ('−' if v < 0 else '') + 'R$ ' + _num_br(a / lim, 1) + suf
    return ('−' if v < 0 else '') + 'R$ ' + _num_br(a, 0)

def fmt_var(var):
    if not var:
        return ''
    tipo, v = var
    sinal = '+' if v > 0 else ('−' if v < 0 else '')
    return f"{sinal}{_num_br(abs(v), 1)}{' p.p.' if tipo == 'pp' else '%'}"

# ---------- gráficos SVG (no servidor, com tabela equivalente na página) ----------
COR_A, COR_B, COR_TXT, COR_EIXO, COR_LIM = '#0072B2', '#B34700', '#17212B', '#6B7684', '#6B7684'

def _e(s):
    return escape(str(s), quote=True)

def _escala(vals):
    lo, hi = min(vals + [0]), max(vals + [0])
    if hi == lo:
        hi = lo + 1
    return lo, hi + (hi - lo) * 0.14, lo - (hi - lo) * 0.04 if lo < 0 else lo

def grafico_anual(m, serie, uid='ga', limite=None):
    """Barras por ano (todos os anos da série). Rótulo de valor em cada barra quando cabem até 10 anos; senão só no último e no maior."""
    s = [x for x in serie if x['valor'] is not None]
    if not s:
        return None
    W, H, ml, mr, mt, mb = 640, 280, 12, 12, 30, 46
    vals = [float(x['valor']) for x in s] + ([limite] if limite else [])
    lo, hi, _ = _escala(vals)
    lo = min(lo, 0)
    rng = hi - lo
    base_y = lambda v: mt + (hi - v) / rng * (H - mt - mb)
    zero = base_y(0)
    passo = (W - ml - mr) / len(s)
    lb = min(56, passo - 2)
    maior = max(range(len(s)), key=lambda i: float(s[i]['valor']))
    desc = '; '.join(f"{x['ano']}: {fmt(m, x['valor'])}{' (parcial)' if x['parcial'] else ''}" for x in s)
    p = [f'<svg class="grafico" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{uid}-t {uid}-d" xmlns="http://www.w3.org/2000/svg">',
         f'<title id="{uid}-t">{_e(m["titulo"])}: série anual</title><desc id="{uid}-d">{_e(desc)}</desc>']
    for i, x in enumerate(s):
        v = float(x['valor']); cx = ml + passo * i + passo / 2
        y0, y1 = sorted((zero, base_y(v)))
        h = max(y1 - y0, 1)
        r = min(4, lb / 2, h)
        # ponta arredondada só do lado do dado, base reta no eixo
        if v >= 0:
            d = f'M{cx - lb / 2:.1f},{y0 + h:.1f} V{y0 + r:.1f} Q{cx - lb / 2:.1f},{y0:.1f} {cx - lb / 2 + r:.1f},{y0:.1f} H{cx + lb / 2 - r:.1f} Q{cx + lb / 2:.1f},{y0:.1f} {cx + lb / 2:.1f},{y0 + r:.1f} V{y0 + h:.1f} Z'
        else:
            d = f'M{cx - lb / 2:.1f},{y0:.1f} V{y1 - r:.1f} Q{cx - lb / 2:.1f},{y1:.1f} {cx - lb / 2 + r:.1f},{y1:.1f} H{cx + lb / 2 - r:.1f} Q{cx + lb / 2:.1f},{y1:.1f} {cx + lb / 2:.1f},{y1 - r:.1f} V{y0:.1f} Z'
        tip = f"{x['ano']}: {fmt(m, v)}{' (parcial)' if x['parcial'] else ''}"
        p.append(f'<g class="marca"><title>{_e(tip)}</title><rect x="{cx - passo / 2:.1f}" y="{mt}" width="{passo:.1f}" height="{H - mt - mb}" fill="transparent"/>'
                 f'<path d="{d}" fill="{COR_A}"{" fill-opacity=\".55\"" if x["parcial"] else ""}/></g>')
        if len(s) <= 10 or i in (maior, len(s) - 1):
            ty = (y0 - 6) if v >= 0 else (y1 + 15)
            p.append(f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="{COR_TXT}">{_e(fmt(m, v, curto=True))}</text>')
        p.append(f'<text x="{cx:.1f}" y="{H - mb + 18}" text-anchor="middle" font-size="13" fill="{COR_TXT}">{x["ano"]}</text>')
        if x['parcial']:
            p.append(f'<text x="{cx:.1f}" y="{H - mb + 33}" text-anchor="middle" font-size="11" fill="{COR_EIXO}">parcial</text>')
    p.append(f'<line x1="{ml}" y1="{zero:.1f}" x2="{W - mr}" y2="{zero:.1f}" stroke="{COR_EIXO}" stroke-width="1"/>')
    if limite:
        yl = base_y(limite)
        p.append(f'<line x1="{ml}" y1="{yl:.1f}" x2="{W - mr}" y2="{yl:.1f}" stroke="{COR_LIM}" stroke-width="1.5" stroke-dasharray="6 4"/>'
                 f'<text x="{W - mr}" y="{yl - 6:.1f}" text-anchor="end" font-size="12" fill="{COR_TXT}">Limite legal {_e(fmt(m, limite, True))}</text>')
    p.append('</svg>')
    return Markup(''.join(p))

def grafico_mensal(m, ano, atual, anterior, uid='gm', limite=None):
    """Barras agrupadas por mês: o ano escolhido (azul) ao lado do anterior (laranja-escuro), com legenda e dica em cada barra."""
    a = {x['mes']: x for x in atual if x['mes'] and x['valor'] is not None}
    b = {x['mes']: x for x in anterior if x['mes'] and x['valor'] is not None}
    if not a:
        return None
    meses = [i for i in range(1, 13) if i in a or i in b]
    W, H, ml, mr, mt, mb = 640, 290, 12, 12, 40, 40
    vals = [float(x['valor']) for x in list(a.values()) + list(b.values())] + ([limite] if limite else [])
    lo, hi, _ = _escala(vals)
    lo = min(lo, 0); rng = hi - lo
    y = lambda v: mt + (hi - v) / rng * (H - mt - mb)
    zero = y(0)
    passo = (W - ml - mr) / 12
    lb = min(18, (passo - 8) / 2)
    desc = '; '.join(f"{MES_CURTO[i]}: {ano} {fmt(m, a[i]['valor']) if i in a else 'sem dado'}, {ano - 1} {fmt(m, b[i]['valor']) if i in b else 'sem dado'}" for i in meses)
    p = [f'<svg class="grafico" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{uid}-t {uid}-d" xmlns="http://www.w3.org/2000/svg">',
         f'<title id="{uid}-t">{_e(m["titulo"])}: {ano} comparado a {ano - 1}, mês a mês</title><desc id="{uid}-d">{_e(desc)}</desc>',
         f'<rect x="{ml}" y="8" width="12" height="12" rx="2" fill="{COR_A}"/><text x="{ml + 18}" y="18" font-size="13" fill="{COR_TXT}">{ano}</text>',
         f'<rect x="{ml + 70}" y="8" width="12" height="12" rx="2" fill="{COR_B}"/><text x="{ml + 88}" y="18" font-size="13" fill="{COR_TXT}">{ano - 1}</text>']
    for i in range(1, 13):
        cx = ml + passo * (i - 1) + passo / 2
        for x, cor, dx, rot in ((b.get(i), COR_B, -lb / 2 - 1, ano - 1), (a.get(i), COR_A, lb / 2 + 1, ano)):
            if not x:
                continue
            v = float(x['valor']); y0, y1 = sorted((zero, y(v))); h = max(y1 - y0, 1); r = min(3, lb / 2, h)
            xx = cx + dx - lb / 2
            d = (f'M{xx:.1f},{y0 + h:.1f} V{y0 + r:.1f} Q{xx:.1f},{y0:.1f} {xx + r:.1f},{y0:.1f} H{xx + lb - r:.1f} Q{xx + lb:.1f},{y0:.1f} {xx + lb:.1f},{y0 + r:.1f} V{y0 + h:.1f} Z'
                 if v >= 0 else f'M{xx:.1f},{y0:.1f} V{y1 - r:.1f} Q{xx:.1f},{y1:.1f} {xx + r:.1f},{y1:.1f} H{xx + lb - r:.1f} Q{xx + lb:.1f},{y1:.1f} {xx + lb:.1f},{y1 - r:.1f} V{y0:.1f} Z')
            tip = f"{MES_CURTO[i]}/{rot}: {fmt(m, v)}{' (parcial)' if x['parcial'] else ''}"
            p.append(f'<g class="marca"><title>{_e(tip)}</title><rect x="{xx - 2:.1f}" y="{mt}" width="{lb + 4:.1f}" height="{H - mt - mb}" fill="transparent"/>'
                     f'<path d="{d}" fill="{cor}"{" fill-opacity=\".55\"" if x["parcial"] else ""}/></g>')
        p.append(f'<text x="{cx:.1f}" y="{H - mb + 18}" text-anchor="middle" font-size="12" fill="{COR_TXT}">{MES_CURTO[i]}</text>')
        if i in a and a[i]['parcial']:
            p.append(f'<text x="{cx:.1f}" y="{H - mb + 32}" text-anchor="middle" font-size="10" fill="{COR_EIXO}">parcial</text>')
    p.append(f'<line x1="{ml}" y1="{zero:.1f}" x2="{W - mr}" y2="{zero:.1f}" stroke="{COR_EIXO}" stroke-width="1"/>')
    if limite:
        yl = y(limite)
        p.append(f'<line x1="{ml}" y1="{yl:.1f}" x2="{W - mr}" y2="{yl:.1f}" stroke="{COR_LIM}" stroke-width="1.5" stroke-dasharray="6 4"/>'
                 f'<text x="{W - mr}" y="{yl - 6:.1f}" text-anchor="end" font-size="12" fill="{COR_TXT}">Limite legal {_e(fmt(m, limite, True))}</text>')
    p.append('</svg>')
    return Markup(''.join(p))

# ---------- exportação ----------
CAMPOS = ['metrica', 'titulo', 'grupo', 'ano', 'mes', 'recorte', 'valor', 'quantidade', 'unidade', 'parcial', 'fechado', 'origem', 'apurado_em']

def registros(o, metrica=None, ano=None):
    b = o['banco']
    mets = do_orgao(o)
    w, p = ['metrica = ANY(%s)'], [list(mets)]
    if metrica:
        w, p = ['metrica=%s'], [metrica]
    if ano:
        w.append('ano=%s'); p.append(ano)
    out = []
    for r in db.todos(b, f"SELECT * FROM serie_historica WHERE {' AND '.join(w)} ORDER BY metrica, ano, mes, recorte", p):
        m = mets.get(r['metrica'])
        if not m:
            continue
        out.append({'metrica': r['metrica'], 'titulo': m['titulo'], 'grupo': dict(GRUPOS)[m['grupo']], 'ano': r['ano'], 'mes': r['mes'], 'recorte': r['recorte'],
                    'valor': _f(r['valor']), 'quantidade': r['quantidade'], 'unidade': {'moeda': 'R$', 'pct': '%', 'qtd': 'quantidade'}[m['fmt']],
                    'parcial': r['parcial'], 'fechado': r['fechado'], 'origem': r['origem'], 'apurado_em': r['apurado_em'].isoformat(timespec='seconds')})
    return out

def csv_texto(regs):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CAMPOS)
    for x in regs:
        w.writerow(['' if x[c] is None else x[c] for c in CAMPOS])
    return '﻿' + buf.getvalue()

# ---------- linha de comando ----------
def _anos(txt):
    out = set()
    for parte in txt.split(','):
        if '-' in parte:
            a, z = parte.split('-'); out |= set(range(int(a), int(z) + 1))
        elif parte:
            out.add(int(parte))
    return sorted(out)

if __name__ == '__main__':
    from . import orgaos
    args = sys.argv[1:]
    if not args or args[0] not in ('apurar', 'carga'):
        sys.exit(__doc__)
    if args[0] == 'apurar':
        for o in orgaos.todos():
            if len(args) < 2 or o['slug'] == args[1]:
                print(o['slug'], apurar(o))
    else:
        if len(args) < 3:
            sys.exit('uso: python -m app.serie_historica carga <slug> 2021-2025')
        o = orgaos.por_slug(args[1]) or sys.exit('órgão não encontrado')
        for a in _anos(args[2]):
            for x in carregar_ano(o, a):
                print(a, *x)
    db.fechar()
