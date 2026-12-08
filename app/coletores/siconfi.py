"""Coletor do Siconfi (Tesouro Nacional): RREO Anexo 14 (saúde e educação), RGF Anexo 01 (pessoal) e extrato de entregas.
Desde 08/12/2026 (PNTP 11.5 e 11.6) também todos os anexos do RREO (Executivo, bimestres) e do RGF (quadrimestres ou semestres) de
cada período encerrado: lrf().

Parâmetros (fonte='siconfi'): ibge, rreo (bool: coleta RREO Anexo 14), rgf_poder ('E' Executivo, 'L' Legislativo)."""
import re
from datetime import date, timedelta
from .. import config, db
from .comum import buscar, num, txt, chave, gravar, guardar_publico

FONTE = 'siconfi'
API = 'https://apidatalake.tesouro.gov.br/ords/siconfi/tt/'

def _itens(caminho, params):
    d = buscar(FONTE, API + caminho, params)
    return d.get('items', []) if isinstance(d, dict) else []

def _linhas(itens, dem, anexo, ano, per, poder=''):
    return [{'chave': chave('sic', dem, anexo, ano, per, poder, i.get('instituicao'), i.get('rotulo'), i.get('cod_conta'), i.get('conta'), i.get('coluna')),
             'fonte': FONTE, 'ano': ano, 'demonstrativo': dem, 'anexo': anexo, 'periodo': per, 'periodicidade': txt(i.get('periodicidade'), 4),
             'poder': poder, 'instituicao': txt(i.get('instituicao'), 200), 'rotulo': txt(i.get('rotulo'), 200), 'conta': txt(i.get('conta'), 400),
             'coluna': txt(i.get('coluna'), 200), 'valor': num(i.get('valor'))} for i in itens]

def ultimo(fn, ano):
    """Procura o período mais recente com dados: ano corrente do fim para o começo, depois o ano anterior."""
    for a, pers in ((ano, range(6, 0, -1)), (ano - 1, range(6, 0, -1))):
        for per in pers:
            itens = fn(a, per)
            if itens:
                return a, per, itens
    return None, None, []

def coletar(orgao, p, hoje=None):
    hoje = hoje or config.hoje()
    b, res = orgao['banco'], []
    ent = _itens('extrato_entregas', {'id_ente': p['ibge'], 'an_referencia': hoje.year})
    guardar_publico(p['ibge'], 'siconfi_entregas', hoje.year, ent)
    res.append(('siconfi_entregas', True, len(ent), f'{len(ent)} entregas do município em {hoje.year}'))
    if p.get('rreo'):
        a, per, itens = ultimo(lambda a, per: _itens('rreo', {'an_exercicio': a, 'nr_periodo': per, 'co_tipo_demonstrativo': 'RREO', 'no_anexo': 'RREO-Anexo 14', 'id_ente': p['ibge']}), hoje.year)
        n = gravar(b, 'relatorios_fiscais', _linhas(itens, 'RREO', 'Anexo 14', a, per)) if itens else 0
        msg = f'RREO Anexo 14 de {a}, {per}º bimestre: {n} linhas' if itens else 'RREO Anexo 14 não encontrado'
        # o período mais recente pode vir sem as linhas de saúde e educação: guarda também o último que as tem
        tem_minimos = lambda its: any('Aplicado' in (i.get('coluna') or '') and ('Saúde' in (i.get('conta') or '') or 'Manutenção' in (i.get('conta') or '')) for i in its)
        if itens and not tem_minimos(itens):
            for a2, per2 in [(a, x) for x in range(per - 1, 0, -1)] + [(a - 1, x) for x in range(6, 0, -1)]:
                its = _itens('rreo', {'an_exercicio': a2, 'nr_periodo': per2, 'co_tipo_demonstrativo': 'RREO', 'no_anexo': 'RREO-Anexo 14', 'id_ente': p['ibge']})
                if its and tem_minimos(its):
                    n2 = gravar(b, 'relatorios_fiscais', _linhas(its, 'RREO', 'Anexo 14', a2, per2))
                    msg += f'; mínimos de saúde e educação do {per2}º bimestre de {a2} ({n2} linhas)'
                    break
        res.append(('rreo_anexo14', bool(itens), n, msg))
    if p.get('rgf_poder'):
        pod = p['rgf_poder']
        q = lambda a, per: _itens('rgf', {'an_exercicio': a, 'in_periodicidade': 'Q', 'nr_periodo': per, 'co_tipo_demonstrativo': 'RGF', 'no_anexo': 'RGF-Anexo 01', 'co_esfera': 'M', 'co_poder': pod, 'id_ente': p['ibge']}) if per <= 3 else []
        a, per, itens = ultimo(q, hoje.year)
        n = gravar(b, 'relatorios_fiscais', _linhas(itens, 'RGF', 'Anexo 01', a, per, pod)) if itens else 0
        res.append(('rgf_anexo01', bool(itens), n, f'RGF Anexo 01 ({pod}) de {a}, {per}º quadrimestre: {n} linhas' if itens else 'RGF não encontrado'))
        if itens and orgao['tipo'] == 'legislativo':
            atualizar_financas(b, a, per, itens)
    # 08/12/2026: todos os anexos (PNTP 11.5 e 11.6); o RREO é só do Executivo
    if orgao['tipo'] == 'executivo':
        res.append(lrf(b, p, 'RREO', hoje))
    if p.get('rgf_poder'):
        res.append(lrf(b, p, 'RGF', hoje))
    return res

def _fim(ano, meses, per):
    m = meses * per
    return date(ano + (m == 12), m % 12 + 1, 1) - timedelta(days=1)

def lrf(b, p, dem, hoje, anos=None, todos=False):
    """Todos os anexos do RREO ou do RGF dos períodos encerrados (08/12/2026). Sem `anos`: ano corrente e anterior, relendo só
    os dois últimos períodos e os que ainda não estão completos; com `todos`, relê todos os períodos dos anos dados (carga)."""
    pod = '' if dem == 'RREO' else p['rgf_poder']
    anos = anos or [hoje.year - 1, hoje.year]
    if dem == 'RREO':
        pdcs = ['B']
    else:
        conh = db.um(b, "SELECT periodicidade FROM relatorios_fiscais WHERE demonstrativo='RGF' AND periodicidade IN ('Q','S') ORDER BY ano DESC, coletado_em DESC LIMIT 1")
        pdcs = [conh['periodicidade']] if conh else ['Q', 'S']
    # períodos encerrados, do mais antigo para o mais novo
    cand = []
    for pdc in pdcs:
        meses, n = {'B': (2, 6), 'Q': (4, 3), 'S': (6, 2)}[pdc]
        cand += [(a, per, pdc) for a in anos for per in range(1, n + 1) if _fim(a, meses, per) < hoje]
    cand.sort(key=lambda c: (c[0], _fim(c[0], {'B': 2, 'Q': 4, 'S': 6}[c[2]], c[1])))
    feitos = {(r['ano'], r['periodo']): r['n'] for r in db.todos(b, 'SELECT ano, periodo, count(DISTINCT anexo) n FROM relatorios_fiscais WHERE demonstrativo=%s GROUP BY ano, periodo', (dem,))}
    completo = 1 if pod == 'L' else 2  # a Câmara só tem o Anexo 01 no RGF
    recentes = set(cand[-2:]) if not todos else set(cand)
    total, lidos, erros = 0, [], 0
    for a, per, pdc in cand:
        if (a, per, pdc) not in recentes and feitos.get((a, per), 0) >= completo:
            continue
        prm = {'an_exercicio': a, 'nr_periodo': per, 'co_tipo_demonstrativo': dem, 'id_ente': p['ibge']}
        if dem == 'RGF':
            prm.update(in_periodicidade=pdc, co_esfera='M', co_poder=pod)
        try:
            itens = _itens(dem.lower(), prm)
        except Exception:
            erros += 1
            continue
        if not itens:
            continue
        grupos = {}
        for i in itens:
            grupos.setdefault(re.sub(r'^(RREO|RGF)-', '', i.get('anexo') or '').strip() or 'Anexo', []).append(i)
        for anexo, its in grupos.items():
            total += gravar(b, 'relatorios_fiscais', _linhas(its, dem, anexo, a, per, pod))
        lidos.append(f'{per}º/{a}')
    nome = 'rreo' if dem == 'RREO' else 'rgf'
    msg = (f"{dem}: {len(lidos)} período(s) lidos ({', '.join(lidos)}), {total} linhas" if lidos else f'{dem}: nenhum período novo no Siconfi') + (f'; {erros} falha(s) de leitura' if erros else '')
    return (nome, erros == 0 or bool(lidos), total, msg)

def atualizar_financas(b, ano, per, itens):
    """Atualiza a despesa com pessoal da Câmara (bloco 'Quanto custa a Câmara') a partir do RGF."""
    v = next((num(i['valor']) for i in itens if i['conta'].startswith('DESPESA TOTAL COM PESSOAL') and i['coluna'] == 'Valor'), None)
    pct = next((num(i['valor']) for i in itens if i['conta'].startswith('DESPESA TOTAL COM PESSOAL') and i['coluna'].startswith('%')), None)
    if v is None or pct is None:
        return
    fin = db.cfg(b, 'financas', {}) or {}
    dtp = [x for x in fin.get('dtp', []) if x[0] != ano]
    dtp.append([ano, f'{per}º quadr.', v, pct])
    fin['dtp'] = sorted(dtp)
    fin['fonte'] = f'Siconfi (RGF do Legislativo, {per}º quadrimestre de {ano}), coleta automática'
    db.set_cfg(b, 'financas', fin)
