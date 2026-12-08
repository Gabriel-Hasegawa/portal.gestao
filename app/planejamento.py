"""Planejamento e LRF (08/12/2026, PNTP 11.5, 11.6, 11.8 a 11.10).

- PPA, LDO e LOA: cadastro no painel (Transparência → Planejamento e LRF), com o período (PPA: quadriênio; LDO e LOA: o
  exercício), o ato legal (da Legislação do portal ou descrito), as alterações e os anexos. Sugestões vêm da Legislação.
- RREO e RGF: os números de todos os anexos vêm do Siconfi (coletor siconfi.lrf, tabela relatorios_fiscais); o painel pode
  juntar o relatório completo (PDF) de cada período. Prazos da LRF: 30 dias depois do fim do bimestre (RREO, art. 52) e do
  quadrimestre ou semestre (RGF, arts. 54, 55 e 63)."""
import re
from datetime import date, timedelta
from . import db

TIPOS = {'ppa': 'PPA — Plano Plurianual', 'ldo': 'LDO — Lei de Diretrizes Orçamentárias', 'loa': 'LOA — Lei Orçamentária Anual'}
CURTO = {'ppa': 'PPA', 'ldo': 'LDO', 'loa': 'LOA', 'rreo': 'RREO', 'rgf': 'RGF'}
LRF = {'rreo': 'RREO — Relatório Resumido da Execução Orçamentária', 'rgf': 'RGF — Relatório de Gestão Fiscal'}
LEGAL = {'ppa': 'Constituição, art. 165, I e § 1º; LRF (LC 101/2000), art. 48.', 'ldo': 'Constituição, art. 165, II e § 2º; LRF, arts. 4º e 48.',
         'loa': 'Constituição, art. 165, III e §§ 5º a 8º; LRF, arts. 5º e 48; Lei 4.320/1964, art. 2º.',
         'rreo': 'Constituição, art. 165, § 3º; LRF, arts. 48, 52 e 53.', 'rgf': 'LRF, arts. 48, 54, 55 e 63, II, b.'}
# ementas da Legislação que costumam ser PPA, LDO e LOA (para sugerir o cadastro)
PADRAO = {'ppa': r'plano\s+plurianual|\mp\.?\s?p\.?\s?a\M',
          'ldo': r'diretrizes\s+or[cç]ament|diretrizes\s+(a\s+serem\s+observadas|para\s+a\s+elabora)',
          'loa': r'estima\s+a\s+receita|or[cç]amento\s+(geral|anual)\s+do\s+munic|lei\s+or[cç]ament[aá]ria\s+anual\s+(do|para\s+o)\s+exerc[ií]cio\s+de\s+\d'}
NAO_E = r'altera|abertura\s+de\s+cr[eé]dito|remanejamento|suplementar|comiss[aã]o|nomea'
NOME_PER = {'rreo': 'bimestre', 'rgf': 'quadrimestre'}
MESES = ['', 'jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


# ---------------- PPA, LDO e LOA ----------------
def _ato(b, lid):
    return db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (lid,)) if lid else None

def completar(b, x):
    x['ato_leg'] = _ato(b, x['legislacao_id'])
    x['alteracoes'] = db.todos(b, """SELECT l.id, l.tipo, l.numero, l.ano, l.ementa, l.data, l.pdf_url FROM planejamento_atos a JOIN legislacao l ON l.id=a.legislacao_id
                                     WHERE a.planejamento_id=%s ORDER BY l.data NULLS LAST, l.id""", (x['id'],))
    x['anexos'] = db.todos(b, 'SELECT * FROM planejamento_anexos WHERE planejamento_id=%s ORDER BY id', (x['id'],))
    x['periodo_txt'] = periodo_txt(x)
    x['ato_txt'] = ato_txt(x)
    x['documento'] = bool((x['ato_leg'] or {}).get('pdf_url') or x['anexos'])
    return x

def periodo_txt(x):
    return f"{x['ano_inicio']} a {x['ano_fim']}" if x['ano_fim'] != x['ano_inicio'] else f"exercício de {x['ano_inicio']}"

def ato_txt(x):
    a = x.get('ato_leg')
    if a:
        return f"{a['tipo']}{' nº ' + a['numero'] if a['numero'] else ''}{'/' + str(a['ano']) if a['ano'] else ''}" + (f", de {a['data']:%d/%m/%Y}" if a.get('data') else '')
    return x.get('ato') or ''

def listar(b, tipo=None):
    sql = 'SELECT * FROM planejamento' + (' WHERE tipo=%s' if tipo else '') + ' ORDER BY tipo, ano_inicio DESC'
    return [completar(b, x) for x in db.todos(b, sql, (tipo,) if tipo else ())]

def um(b, pid):
    x = db.um(b, 'SELECT * FROM planejamento WHERE id=%s', (pid,))
    return completar(b, x) if x else None

def vigente(b, tipo, ano):
    x = db.um(b, 'SELECT * FROM planejamento WHERE tipo=%s AND ano_inicio <= %s AND ano_fim >= %s ORDER BY ano_inicio DESC LIMIT 1', (tipo, ano, ano))
    return completar(b, x) if x else None

def anos_de(ementa, tipo):
    """Período lido da ementa: (início, fim) ou None."""
    e = ementa or ''
    m = re.search(r'(20\d\d|19\d\d)\s*(?:a|/|-|–|e)\s*(20\d\d|19\d\d)', e)
    if tipo == 'ppa' and m and int(m.group(2)) - int(m.group(1)) in (3, 4):
        return int(m.group(1)), int(m.group(2))
    m = re.search(r'exerc[ií]cio(?:\s+financeiro)?\s+de\s+(\d)\.?(\d{3})', e, re.I)
    if tipo != 'ppa' and m:
        a = int(m.group(1) + m.group(2))
        return a, a
    return None

def sugestoes(b, tipo, limite=30):
    """Atos da Legislação que parecem ser o PPA, a LDO ou a LOA e ainda não estão cadastrados."""
    usados = {r['legislacao_id'] for r in db.todos(b, 'SELECT legislacao_id FROM planejamento WHERE legislacao_id IS NOT NULL')}
    usados |= {r['legislacao_id'] for r in db.todos(b, 'SELECT legislacao_id FROM planejamento_atos')}
    cad = {(r['tipo'], r['ano_inicio']) for r in db.todos(b, 'SELECT tipo, ano_inicio FROM planejamento')}
    out = []
    for l in db.todos(b, "SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE ementa ~* %s AND NOT ementa ~* %s AND tipo ILIKE 'lei%%' "
                         "ORDER BY ano DESC NULLS LAST, id DESC LIMIT 200", (PADRAO[tipo], NAO_E)):
        if tipo == 'loa' and re.search(PADRAO['ldo'], l['ementa'] or '', re.I):
            continue  # "diretrizes ... na elaboração da Lei Orçamentária Anual" é LDO
        per = anos_de(l['ementa'], tipo)
        if l['id'] in usados or (per and (tipo, per[0]) in cad):
            continue
        out.append(dict(l, periodo=per))
        if len(out) >= limite:
            break
    return out


# ---------------- RREO e RGF ----------------
def _fim_mes(a, m):
    return (date(a + (m == 12), m % 12 + 1, 1) - timedelta(days=1))

def prazo(dem, ano, per, periodicidade='Q'):
    """Último dia para publicar o período (30 dias depois do fim)."""
    meses = 2 if dem == 'RREO' else (6 if periodicidade == 'S' else 4)
    return _fim_mes(ano, meses * per) + timedelta(days=30)

def ultimo_devido(dem, hoje, periodicidade='Q'):
    """(ano, período) mais recente cujo prazo já venceu."""
    n = 6 if dem == 'RREO' else (2 if periodicidade == 'S' else 3)
    for a in (hoje.year, hoje.year - 1):
        for p in range(n, 0, -1):
            if prazo(dem, a, p, periodicidade) <= hoje:
                return a, p
    return hoje.year - 1, n

def periodos(b, dem):
    """Períodos com dados do Siconfi: [{ano, periodo, periodicidade, anexos, coletado, pdfs}] do mais novo para o mais antigo."""
    rs = db.todos(b, """SELECT ano, periodo, max(periodicidade) periodicidade, count(DISTINCT anexo) anexos, max(coletado_em) coletado
                        FROM relatorios_fiscais WHERE demonstrativo=%s GROUP BY ano, periodo ORDER BY ano DESC, periodo DESC""", (dem,))
    pdfs = {}
    for a in db.todos(b, 'SELECT * FROM planejamento_anexos WHERE planejamento_id IS NULL AND demonstrativo=%s ORDER BY id', (dem,)):
        pdfs.setdefault((a['ano'], a['periodo']), []).append(a)
    vistos = set()
    for r in rs:
        r['pdfs'] = pdfs.get((r['ano'], r['periodo']), [])
        vistos.add((r['ano'], r['periodo']))
    for (a, p), l in pdfs.items():  # PDF de período ainda sem dados do Siconfi
        if (a, p) not in vistos:
            rs.append({'ano': a, 'periodo': p, 'periodicidade': '', 'anexos': 0, 'coletado': None, 'pdfs': l})
    return sorted(rs, key=lambda r: (r['ano'], r['periodo']), reverse=True)

def nome_periodo(dem, per, periodicidade=''):
    if dem == 'RREO':
        return f'{per}º bimestre'
    return f"{per}º {'semestre' if periodicidade == 'S' else 'quadrimestre'}"

def rotulo_coluna(c, dem, ano, per, periodicidade='Q'):
    """<MR> e <MR-n> (meses de referência do RGF) viram o nome do mês."""
    m = re.fullmatch(r'<MR(?:-(\d+))?>', c or '')
    if not m:
        return c
    fim = (2 if dem == 'RREO' else (6 if periodicidade == 'S' else 4)) * per
    k = fim - int(m.group(1) or 0)
    a, mm = (ano, k) if k >= 1 else (ano - 1, k + 12)
    return f'{MESES[mm]}/{a}' if 1 <= mm <= 12 else c

def demonstrativo(b, dem, ano, per, anexo):
    """Tabela de um anexo: (colunas, linhas[(conta, {coluna: valor})]) na ordem do Siconfi."""
    rs = db.todos(b, """SELECT conta, coluna, valor, rotulo, periodicidade, id FROM relatorios_fiscais WHERE demonstrativo=%s AND ano=%s AND periodo=%s AND anexo=%s
                        ORDER BY id""", (dem, ano, per, anexo))
    cols, linhas, idx = [], [], {}
    for r in rs:
        c = rotulo_coluna(r['coluna'], dem, ano, per, r['periodicidade'] or 'Q')
        if r['rotulo'] and r['rotulo'] != 'Padrão':
            c = f"{c} ({r['rotulo']})"
        if c not in cols:
            cols.append(c)
        if r['conta'] not in idx:
            idx[r['conta']] = len(linhas)
            linhas.append((r['conta'], {}))
        linhas[idx[r['conta']]][1][c] = r['valor']
    return cols, linhas

def anexos_do(b, dem, ano, per):
    return [r['anexo'] for r in db.todos(b, 'SELECT DISTINCT anexo FROM relatorios_fiscais WHERE demonstrativo=%s AND ano=%s AND periodo=%s ORDER BY anexo', (dem, ano, per))]


# ---------------- PNTP ----------------
ITENS = ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')

def pntp_lrf(b, dem, hoje, link):
    pers = {(r['ano'], r['periodo']): r for r in db.todos(b, """SELECT ano, periodo, max(periodicidade) periodicidade FROM relatorios_fiscais
                                                               WHERE demonstrativo=%s GROUP BY ano, periodo""", (dem,))}
    pdc = next((r['periodicidade'] for r in pers.values() if r['periodicidade'] in ('Q', 'S')), 'Q') if dem == 'RGF' else 'B'
    a, p = ultimo_devido(dem, hoje, pdc)
    atual = (a, p) in pers
    disp = any(k[0] in (hoje.year, hoje.year - 1) for k in pers)
    falta_ano = [x for x in range(hoje.year - 3, hoje.year) if not any(k[0] == x for k in pers)]
    nome = nome_periodo(dem, p, pdc)
    ult = max(pers) if pers else None
    mot = {'disponibilidade': (f"{len([k for k in pers if k[0] == hoje.year])} período(s) de {hoje.year} publicados com os anexos, lidos do Siconfi" if disp
                               else 'nenhum período publicado: confira a coleta do Siconfi (Integrações)'),
           'atualidade': (f"{nome} de {a} publicado (prazo: {prazo(dem, a, p, pdc):%d/%m/%Y})" if atual else
                          f"falta o {nome} de {a} (prazo: {prazo(dem, a, p, pdc):%d/%m/%Y})" + (f"; o último no portal é o {nome_periodo(dem, ult[1], pdc)} de {ult[0]}" if ult else '')),
           'serie': ('anos anteriores publicados: ' + ', '.join(str(x) for x in range(hoje.year - 3, hoje.year)) if not falta_ano else
                     f"faltam {', '.join(map(str, falta_ano))}: peça a carga desses anos em Série histórica"),
           'gravacao': 'cada anexo e a base inteira em CSV e JSON', 'filtro': 'escolha de ano, período e anexo'}
    det = f"{dem} lido do Siconfi: " + (f"último período {nome_periodo(dem, ult[1], pdc)} de {ult[0]}." if ult else 'nada coletado ainda.')
    return dict(itens=dict(disponibilidade=disp, atualidade=atual, serie=not falta_ano, gravacao=disp, filtro=disp), det=det, link=link, motivos=mot)

def pntp_lei(b, tipo, hoje):
    v = vigente(b, tipo, hoje.year)
    nome = CURTO[tipo]
    falta = [a for a in range(hoje.year - 3, hoje.year) if not vigente(b, tipo, a)]
    ok = bool(v and v['documento'])
    if v:
        disp_txt = f"{nome} {v['periodo_txt']}: {v['ato_txt'] or 'ato não informado'}" + ('' if v['documento'] else ' — falta o documento (escolha o ato da Legislação com o PDF ou anexe o arquivo)')
    else:
        disp_txt = f"nenhum {nome} cadastrado para {hoje.year} (Planejamento e LRF → {nome})"
    mot = {'disponibilidade': disp_txt, 'atualidade': (f'{nome} em vigor em {hoje.year}' if ok else f'falta o {nome} em vigor em {hoje.year}'),
           'serie': (f'{nome} dos anos anteriores cadastrados' if not falta else f"faltam {', '.join(map(str, falta))}"),
           'gravacao': 'documento em PDF para baixar' if ok else 'sem documento', 'filtro': 'lista por período'}
    return dict(itens=dict(disponibilidade=ok, atualidade=ok, serie=not falta, gravacao=ok, filtro=ok), det=disp_txt[:1].upper() + disp_txt[1:] + '.',
                link='/transparencia/planejamento', motivos=mot)
