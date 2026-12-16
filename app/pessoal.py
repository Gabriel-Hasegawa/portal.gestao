"""Pessoal (09/12/2026, PNTP 6.1 a 6.5).

6.1/6.2 — servidores e remuneração: folha do Fiorilli, mês a mês (o coletor completa os meses do ano que faltam).
6.3     — padrão remuneratório: cargos da folha com a referência salarial e o valor inicial do cargo (Fiorilli).
6.4/6.5 — estagiários e terceirizados: cadastro no painel (Pessoal), com a declaração de inexistência por ano e a
          conferência da lista (config 'pessoal_listas' {lista: {'conferido': data, 'declaracoes': {ano: texto}}})."""
from datetime import date, timedelta
from . import db

LISTAS = {
    'estagiarios': dict(titulo='Estagiários', um='estagiário', criterio='6.4', tabela='estagiarios',
                        exige=(('nome', 'nome'), ('inicio', 'data de contratação'), ('fim', 'data de término do contrato')),
                        campos=('nome', 'instituicao', 'curso', 'lotacao', 'carga_horaria', 'bolsa', 'inicio', 'fim', 'desligamento', 'obs')),
    'terceirizados': dict(titulo='Terceirizados', um='terceirizado', criterio='6.5', tabela='terceirizados',
                          exige=(('nome', 'nome completo'), ('funcao', 'função ou atividade'), ('empresa', 'empresa empregadora')),
                          campos=('nome', 'funcao', 'empresa', 'empresa_cnpj', 'contrato', 'lotacao', 'inicio', 'fim', 'obs')),
}
ATIVO_SQL = "(extract(year from inicio) <= %s AND (coalesce(desligamento, fim) IS NULL OR extract(year from coalesce(desligamento, fim)) >= %s))"


def cfg(b):
    return db.cfg(b, 'pessoal_listas', {}) or {}


def _salvar_cfg(b, c):
    db.set_cfg(b, 'pessoal_listas', c)


def declaracoes(b, lista):
    return (cfg(b).get(lista) or {}).get('declaracoes', {})


def declaracao(b, lista, ano):
    return declaracoes(b, lista).get(str(ano), '')


def declarar(b, lista, ano, texto):
    c = cfg(b)
    d = c.setdefault(lista, {}).setdefault('declaracoes', {})
    if texto:
        d[str(ano)] = texto
    else:
        d.pop(str(ano), None)
    _salvar_cfg(b, c)


def conferir(b, lista, quando=None):
    """Marca a lista como conferida (em dia) hoje: vale para a atualidade do PNTP e para a data mostrada no portal."""
    c = cfg(b)
    c.setdefault(lista, {})['conferido'] = (quando or date.today()).isoformat()
    _salvar_cfg(b, c)
    db.exe(b, f"UPDATE {LISTAS[lista]['tabela']} SET coletado_em=now()")


def conferido(b, lista):
    v = (cfg(b).get(lista) or {}).get('conferido')
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        return None


def falta(lista, x):
    return [rot for k, rot in LISTAS[lista]['exige'] if x.get(k) in (None, '')]


def listar(b, lista, ano=None, so_falta=False):
    t = LISTAS[lista]['tabela']
    w, p = '', []
    if ano:
        w, p = ' WHERE ' + ATIVO_SQL, [ano, ano]
    xs = db.todos(b, f'SELECT * FROM {t}{w} ORDER BY nome, inicio DESC', p)
    for x in xs:
        x['falta'] = falta(lista, x)
    return [x for x in xs if x['falta']] if so_falta else xs


def um(b, lista, xid):
    x = db.um(b, f"SELECT * FROM {LISTAS[lista]['tabela']} WHERE id=%s", (xid,))
    if x:
        x['falta'] = falta(lista, x)
    return x


def pntp(b, lista, hoje):
    """6.4 ou 6.5: lista do ano com os campos exigidos (ou declaração de inexistência do ano), conferida nos últimos 30 dias,
    e os três anos anteriores com lista ou declaração."""
    L = LISTAS[lista]
    dec = declaracoes(b, lista)
    atuais = listar(b, lista, hoje.year)
    incomp = [x for x in atuais if x['falta']]
    nome = L['titulo'].lower()
    if atuais:
        disp = not incomp
        txt = (f"{len(atuais)} {nome} ativos em {hoje.year}, todos com {', '.join(r for _, r in L['exige'])}" if disp else
               f"{len(incomp)} de {len(atuais)} cadastros de {hoje.year} incompletos: " + '; '.join(f"{x['nome'] or 'sem nome'} (falta {', '.join(x['falta'])})" for x in incomp[:4]))
    elif dec.get(str(hoje.year)):
        disp, txt = True, f"declaração de inexistência de {hoje.year}: {dec[str(hoje.year)]}"
    else:
        disp, txt = False, f"nenhum {L['um']} cadastrado em {hoje.year} e sem declaração de inexistência"
    ult = db.um(b, f"SELECT max(coletado_em) t FROM {L['tabela']}")['t']
    datas = [d for d in (conferido(b, lista), ult.date() if ult else None) if d]
    rec = max(datas) if datas else None
    atual = bool(rec) and rec >= hoje - timedelta(days=30)
    falta_ano = [a for a in range(hoje.year - 3, hoje.year) if not listar(b, lista, a) and not dec.get(str(a))]
    mot = {'disponibilidade': txt,
           'atualidade': (f"lista conferida ou alterada em {rec:%d/%m/%Y} (até 30 dias)" if atual else
                          f"última conferência em {rec:%d/%m/%Y}: confira a lista (botão “A lista está em dia”) a cada mês" if rec else
                          'a lista nunca foi conferida: use o botão “A lista está em dia” no painel'),
           'serie': ('anos anteriores com lista ou declaração' if not falta_ano else f"faltam {', '.join(map(str, falta_ano))} (cadastro ou declaração de inexistência)"),
           'gravacao': 'CSV e JSON na página', 'filtro': 'filtros de ano e busca por nome'}
    return dict(itens=dict(disponibilidade=disp, atualidade=disp and atual, serie=not falta_ano, gravacao=True, filtro=True),
                det=f"{L['titulo']}: {txt}.", link=f'/transparencia/{lista}', motivos=mot, em_dia=atual)


# ---------------- folha (6.1 a 6.3) ----------------
def cobertura(b, desde):
    """Meses da folha guardados por ano (para mostrar o que falta)."""
    return {r['ano']: r['meses'] for r in db.todos(b, 'SELECT ano, array_agg(DISTINCT mes ORDER BY mes) meses FROM servidores WHERE ano >= %s GROUP BY ano ORDER BY ano DESC', (desde,))}


def ultimo_mes(b, ano=None):
    r = db.um(b, 'SELECT ano, mes FROM servidores' + (' WHERE ano=%s' if ano else '') + ' ORDER BY ano DESC, mes DESC LIMIT 1', (ano,) if ano else ())
    return (r['ano'], r['mes']) if r else (None, None)


def padrao(b, ano=None, mes=None):
    """Padrão remuneratório: cada cargo da folha do mês com a referência salarial, o valor inicial, a carga horária e quantos
    ocupam o cargo. (A remuneração de cada pessoa fica na base Pessoal e remuneração.)"""
    if not (ano and mes):
        ano, mes = ultimo_mes(b, ano)
    if not ano:
        return None, None, []
    linhas = db.todos(b, """SELECT cargo, referencia, valor_inicial, mode() WITHIN GROUP (ORDER BY carga_horaria) carga_horaria,
                                   string_agg(DISTINCT nullif(vinculo, ''), ', ') vinculos, string_agg(DISTINCT nullif(ato_cargo, ''), ', ') atos, count(*) ocupantes
                            FROM servidores WHERE ano=%s AND mes=%s AND cargo<>'' GROUP BY cargo, referencia, valor_inicial ORDER BY cargo, valor_inicial NULLS LAST""", (ano, mes))
    return ano, mes, linhas


def pntp_63(b, hoje):
    from . import padrao_leis as PL
    pl = PL.pntp(b, hoje)  # 16/12/2026: cargos e referências pela lei
    if pl:
        return pl
    ano, mes, linhas = padrao(b)
    if not linhas:
        return dict(itens={i: False for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')},
                    det='Sem folha coletada para montar o padrão remuneratório.', link='/transparencia/padrao-remuneratorio',
                    motivos={'disponibilidade': 'sem folha de pagamento coletada'})
    com = sum(1 for l in linhas if l['valor_inicial'] is not None)
    fim = (date(ano, mes, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    disp, atual = com > 0, fim >= hoje - timedelta(days=45)
    txt = (f"{len(linhas)} cargos/referências da folha de {mes:02d}/{ano}, {com} com o valor inicial do cargo" +
           (f" ({len(linhas) - com} sem valor inicial no sistema de folha)" if com < len(linhas) else ''))
    return dict(itens=dict(disponibilidade=disp, atualidade=disp and atual, serie=True, gravacao=True, filtro=True),
                det=f'Padrão remuneratório: {txt}.', link='/transparencia/padrao-remuneratorio',
                motivos={'disponibilidade': txt, 'atualidade': f'folha de {mes:02d}/{ano}' + ('' if atual else ' (mais de 45 dias)'),
                         'serie': 'não exigido', 'gravacao': 'CSV na página', 'filtro': 'não exigido'})
