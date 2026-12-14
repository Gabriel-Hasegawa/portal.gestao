"""Finanças da PRÓPRIA Câmara no painel de indicadores (fonte 'financas_camara', 11/12/2026).

Bloco "Dinheiro público da Câmara": orçamento (dotação atualizada), empenhado, liquidado e pago da Câmara, mês a mês, e o
duodécimo recebido da Prefeitura. A origem é escolhida no painel administrativo:
  origem='auto'       (14/12/2026, padrão) o dado da Câmara tem prioridade; o que ela não tiver (despesa ou duodécimo)
                       vem dos dados abertos da Prefeitura; as emendas impositivas também vêm da Prefeitura quando a
                       Câmara não tem cadastro próprio no exercício;
  origem='prefeitura'  API pública de dados abertos do sistema contábil da Prefeitura (Fiorilli, VersaoJson), em modo
                       consolidado, filtrando a unidade da Câmara (parâmetro `unidade`, padrão CAMARA) e as transferências
                       em que a Câmara paga ou recebe;
  origem='camara'      o que já foi coletado do portal da transparência da própria Câmara (GOVBR): despesas por unidade e
                       transferências gravadas no banco da Câmara.
Se a origem escolhida falha, fica o último resumo válido e o aviso da falha (sem trocar de origem).
O resumo fica em cfg 'financas_camara' do banco da Câmara."""
import calendar, re, unicodedata
from datetime import date
from .. import config, db
from .comum import buscar, num

CFG = 'financas_camara'
ORIGENS = {'auto': 'Automático (Câmara primeiro; o que faltar, da Prefeitura)', 'prefeitura': 'Dados abertos da Prefeitura (sistema contábil, consolidado)', 'camara': 'Dados abertos da Câmara (portal da transparência dela)'}


def _norm(s):
    s = unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s).strip()


def _fio(p, caminho, params):
    d = buscar('fiorilli', p['base'].rstrip('/') + '/' + caminho, params)
    return d if isinstance(d, list) else []


def _per(p, ano, mes_ini, mes_fim, dia_fim):
    return {'DiaInicioPeriodo': '01', 'MesInicialPeriodo': f'{mes_ini:02d}', 'DiaFinalPeriodo': f'{dia_fim:02d}', 'MesFinalPeriodo': f'{mes_fim:02d}',
            'Ano': str(ano), 'Empresa': str(p['empresa']), 'MostraDadosConsolidado': 'True', 'ConectarExercicio': str(ano)}


def _ate(ano, hoje):
    return hoje if ano == hoje.year else date(ano, 12, 31)


def _soma_unid(rows, unidade):
    u = _norm(unidade or 'camara')
    sel = [r for r in rows if u in _norm(r.get('DESCRICAO'))]
    if not sel:
        return None
    s = lambda k: round(sum(num(r.get(k)) or 0 for r in sel), 2)
    return {'dotacao': s('DOTACAO_ATUALIZADA'), 'empenhada': s('EMPENHADO'), 'liquidada': s('LIQUIDADO'), 'paga': s('PAGO')}


def _duodecimo(movs):
    """movs: [{mes, pagadora, recebedora, previsto, repasse, devolucao}] → recebido, devolvido, previsto (máximo de cada mês), por mês."""
    rec = [m for m in movs if 'camara' in _norm(m.get('recebedora'))]
    dev = [m for m in movs if 'camara' in _norm(m.get('pagadora'))]
    if not rec and not dev:
        return None
    prev_mes = {}
    for m in rec:
        if m.get('mes') and m.get('previsto'):
            prev_mes[m['mes']] = max(prev_mes.get(m['mes'], 0), float(m['previsto']))
    por_mes = {}
    for m in rec:
        if m.get('mes'):
            por_mes[m['mes']] = round(por_mes.get(m['mes'], 0) + float(m.get('repasse') or 0), 2)
    return {'recebido': round(sum(float(m.get('repasse') or 0) for m in rec), 2),
            'devolvido': round(sum(float(m.get('devolucao') or 0) for m in movs if m in rec or m in dev), 2),
            'previsto': round(sum(prev_mes.values()), 2) or None, 'por_mes': por_mes}


def de_prefeitura(o, p, hoje):
    if not p.get('base') or not p.get('empresa'):
        raise ValueError('informe a API de dados abertos da Prefeitura e o código da entidade (painel → fonte "Finanças da Câmara")')
    ano = hoje.year
    ate = _ate(ano, hoje)
    tot = _soma_unid(_fio(p, 'Despesas/', dict(_per(p, ano, 1, ate.month, ate.day), Listagem='DespesasPorUnidade')), p.get('unidade'))
    if not tot:
        return None
    serie = []
    for mes in range(1, ate.month + 1):
        parcial = mes == ate.month and ate.day < calendar.monthrange(ano, mes)[1]
        dia = ate.day if mes == ate.month else calendar.monthrange(ano, mes)[1]
        m = _soma_unid(_fio(p, 'Despesas/', dict(_per(p, ano, mes, mes, dia), Listagem='DespesasPorUnidade')), p.get('unidade')) or {}
        serie.append({'n': mes, 'parcial': parcial, 'empenhada': m.get('empenhada'), 'paga': m.get('paga')})
    tr = _fio(p, 'Transferencias/', {'Listagem': 'Transf', 'Empresa': str(p['empresa']), 'MostraDadosConsolidado': 'False', 'ConectarExercicio': str(ano)})
    duo = _duodecimo([{'mes': int(num(r.get('MES')) or 0) or None, 'pagadora': r.get('ENTIDADE_PAGADORA'), 'recebedora': r.get('ENTIDADE_RECEBEDORA'),
                       'previsto': num(r.get('PREVISTO')), 'repasse': num(r.get('REPASSE')), 'devolucao': num(r.get('DEVOLUCAO'))} for r in tr])
    return {'origem': 'prefeitura', 'ano': ano, 'ate': ate.isoformat(), 'periodo': f"até {ate.strftime('%d/%m/%Y')}",
            'fonte': 'dados abertos do sistema contábil da Prefeitura (consulta consolidada, unidade da Câmara)', 'link': p.get('link') or p['base'],
            'despesa': tot, 'duodecimo': duo, 'serie': serie}


def de_camara(o, p, hoje):
    b, ano = o['banco'], hoje.year
    d = db.um(b, 'SELECT count(*) n, sum(dotacao_atualizada) dot, sum(empenhado) emp, sum(liquidado) liq, sum(pago) pag FROM despesas_unidade WHERE ano=%s', (ano,))
    if not d['n']:
        return None
    f = lambda v: round(float(v), 2) if v is not None else None
    movs = db.todos(b, "SELECT mes, pagadora, recebedora, previsto, repasse, devolucao FROM transferencias WHERE ano=%s AND coalesce(fonte, '')<>%s", (ano, FONTE_REP))
    return {'origem': 'camara', 'ano': ano, 'ate': hoje.isoformat(), 'periodo': f"até {hoje.strftime('%d/%m/%Y')}",
            'fonte': 'portal da transparência da Câmara (dados coletados pelo portal)', 'link': '/transparencia',
            'despesa': {'dotacao': f(d['dot']), 'empenhada': f(d['emp']), 'liquidada': f(d['liq']), 'paga': f(d['pag'])},
            'duodecimo': _duodecimo([dict(m) for m in movs]), 'serie': []}


def de_auto(o, p, hoje):
    """Câmara primeiro; da Prefeitura só o que faltar. Devolve (resumo ou None, aviso da Prefeitura)."""
    rc = de_camara(o, p, hoje)
    rp, aviso = None, ''
    if p.get('base') and p.get('empresa') and (not rc or not rc.get('duodecimo')):
        try:
            rp = de_prefeitura(o, p, hoje)
        except Exception as e:
            aviso = f'{type(e).__name__}: {str(e)[:120]}'
    if rc:
        if not rc.get('duodecimo') and rp and rp.get('duodecimo'):
            rc['duodecimo'] = rp['duodecimo']
            rc['fonte_duodecimo'] = rp['fonte']
            rc['fonte'] += '; duodécimo: ' + rp['fonte']
        rc['origem'] = 'auto'
        return rc, aviso
    if rp:
        rp['origem'] = 'auto'
        return rp, aviso
    return None, aviso


FONTE_REP = 'financas_camara'  # 14/12/2026: cópias de repasses (recurso retirado; o filtro abaixo fica por segurança)


def emendas_prefeitura(o, p, hoje):
    """Emendas impositivas dos vereadores lidas da API da Prefeitura (Fiorilli), só se a Câmara não tiver cadastro próprio no
    exercício (o dado da Câmara tem prioridade). Devolve (ok, n, mensagem) ou None quando não se aplica."""
    if (p.get('emendas') or 'prefeitura') == 'nao' or (p.get('origem') or 'auto') == 'camara':
        return None
    if not (p.get('base') and p.get('empresa')):
        return None
    b, ano = o['banco'], hoje.year
    proprias = db.um(b, "SELECT count(*) n FROM emendas WHERE split_part(numero, '/', 2)=%s AND coalesce(fonte, '') NOT ILIKE 'Fiorilli%%'", (str(ano),))['n']
    if proprias:
        return (True, proprias, f'emendas: {proprias} do cadastro da própria Câmara em {ano} (prioridade dela; Prefeitura não consultada)')
    from . import fiorilli as FI
    n = FI.emendas(b, {'base': p['base'], 'empresa': str(p['empresa']), '_tipo': 'legislativo'}, ano, hoje)
    return (True, n, f'emendas: {n} emenda(s) impositiva(s) de {ano} lidas da API da Prefeitura')


def atual(b):
    return db.cfg(b, CFG, {}) or {}


def pendencias(o):
    from .. import consultas as CS
    f = CS.fonte_do(o, 'financas_camara') or {}
    p = f.get('params') or {}
    if (p.get('origem') or 'auto') in ('prefeitura', 'auto') and not (p.get('base') and p.get('empresa')):
        return ['informar a API de dados abertos da Prefeitura e o código da entidade']
    return []


def coletar(o, p, hoje=None):
    hoje = hoje or config.hoje()
    if o['tipo'] != 'legislativo':
        return [('resumo', False, 0, 'só para a Câmara')]
    b = o['banco']
    origem = p.get('origem') or 'auto'
    guardado = atual(b)
    extra = []
    try:
        em = emendas_prefeitura(o, p, hoje)
        if em:
            extra.append(('emendas',) + em)
    except Exception as e:
        extra.append(('emendas', False, 0, f'emendas da Prefeitura: {type(e).__name__}: {str(e)[:150]}'))
    aviso = ''
    try:
        if origem == 'auto':
            r, aviso = de_auto(o, p, hoje)
        else:
            r = de_prefeitura(o, p, hoje) if origem == 'prefeitura' else de_camara(o, p, hoje)
        erro = '' if r else ('a unidade da Câmara não veio na consulta consolidada da Prefeitura' if origem == 'prefeitura'
                             else 'ainda não há despesas da Câmara coletadas do portal dela' + (f' e a Prefeitura falhou ({aviso})' if aviso else '' if p.get('base') and p.get('empresa') else ' e a API da Prefeitura não foi informada') if origem == 'auto'
                             else 'ainda não há despesas da Câmara coletadas do portal dela')
    except Exception as e:
        r, erro = None, f'{type(e).__name__}: {str(e)[:150]}'
    if not r:
        guardado.update({'falha_em': config.agora().isoformat(), 'falha_msg': erro, 'falha_origem': origem})
        db.set_cfg(b, CFG, guardado)
        return [('resumo', False, 0, f'{ORIGENS[origem]}: {erro}' + ('; mantido o último resumo válido' if guardado.get('resumo') else ''))] + extra
    r['coletado_em'] = config.agora().isoformat()
    novo = {'resumo': r}
    velho = guardado.get('resumo') or {}
    if velho.get('ano') and velho['ano'] < r['ano']:  # 14/12/2026: virada do ano, o exercício encerrado fica guardado
        novo['anterior'] = velho
    elif (guardado.get('anterior') or {}).get('ano', r['ano']) < r['ano']:
        novo['anterior'] = guardado['anterior']
    db.set_cfg(b, CFG, novo)
    dp = r['despesa']
    du = r.get('duodecimo') or {}
    txt = f"{ORIGENS[origem]}: {r['periodo']}, pago R$ {dp['paga']:,.2f}" + (f", duodécimo recebido R$ {du['recebido']:,.2f}" if du.get('recebido') is not None else '')
    return [('resumo', True, len(r['serie']) or 1, txt.replace(',', 'X').replace('.', ',').replace('X', '.') + (f'; Prefeitura: {aviso}' if aviso else ''))] + extra
