"""Renúncia de receitas (09/12/2026, PNTP 16.1 a 16.4).

A API de dados abertos da Fiorilli não tem listagem de renúncia: o portal da Fiorilli mostra só um relatório montado
das deduções da receita ("não há renúncia ... no exercício"). Por isso o cadastro é do órgão, em Painel → Renúncia de
receitas:
- desonerações (16.1 a 16.3): espécie (isenção, anistia, remissão...), tributo, benefício, fundamentação legal (ato da
  Legislação do portal ou texto), valores previsto e realizado no ano e os beneficiários;
- incentivo à cultura e ao esporte (16.4): projeto aprovado, beneficiário e valor aprovado.
No ano sem nenhuma, o órgão publica a declaração de inexistência daquele ano; quem escolhe o ano no portal vê a
declaração no lugar da lista. A conferência ("A lista está em dia") vale para a atualidade."""
import re
from datetime import date, timedelta
from . import db, config

ESPECIES = ['Isenção', 'Anistia', 'Remissão', 'Redução de alíquota', 'Redução de base de cálculo', 'Crédito presumido', 'Subsídio', 'Outra']
TRIBUTOS = ['IPTU', 'ISSQN', 'ITBI', 'Taxas', 'Contribuição de melhoria', 'Outro']
AREAS = ['Cultura', 'Esporte']
LISTAS = {
    'desoneracoes': dict(titulo='Desonerações tributárias', tabela='renuncias', um='desoneração',
                         decl_txt='não concedeu renúncia de receita (isenção, anistia, remissão, subsídio, crédito presumido ou redução de alíquota ou de base de cálculo) e, por isso, não há valores previstos ou realizados nem beneficiários a divulgar'),
    'incentivos': dict(titulo='Incentivo à cultura e ao esporte', tabela='incentivos_cultura', um='projeto',
                       decl_txt='não aprovou projeto de incentivo à cultura ou ao esporte com renúncia de receita'),
}
JANELA = 30


def hoje():
    return config.hoje()


# ---------------- declarações e conferência ----------------
def _cfg(b):
    return db.cfg(b, 'renuncias', {}) or {}


def _parte(b, lista):
    return _cfg(b).get(lista) or {}


def declaracoes(b, lista):
    return {str(k): v for k, v in (_parte(b, lista).get('decl') or {}).items()}


def _gravar(b, lista, parte):
    c = _cfg(b)
    c[lista] = parte
    db.set_cfg(b, 'renuncias', c)


def declarar(b, lista, ano, texto, quem):
    p = _parte(b, lista)
    d = p.get('decl') or {}
    d[str(ano)] = {'texto': (texto or '').strip()[:600], 'em': hoje().isoformat(), 'por': (quem or '')[:120]}
    p['decl'] = d
    p['conferido'] = hoje().isoformat()
    _gravar(b, lista, p)


def retirar(b, lista, ano):
    p = _parte(b, lista)
    (p.get('decl') or {}).pop(str(ano), None)
    _gravar(b, lista, p)


def conferir(b, lista):
    p = _parte(b, lista)
    p['conferido'] = hoje().isoformat()
    _gravar(b, lista, p)


def conferido(b, lista):
    p = _parte(b, lista)
    datas = []
    for v in [p.get('conferido')] + [x.get('em') for x in (p.get('decl') or {}).values()]:
        try:
            datas.append(date.fromisoformat(str(v)[:10]))
        except (TypeError, ValueError):
            pass
    t = db.um(b, f"SELECT max(alterado_em) t FROM {LISTAS[lista]['tabela']}")['t']
    if t:
        datas.append(t.date())
    return max(datas) if datas else None


def texto_declaracao(nome_orgao, lista, ano, dec):
    base = f"Em {ano}, {nome_orgao} {LISTAS[lista]['decl_txt']}."
    extra = (dec.get('texto') or '').strip()
    return base + (f' {extra}' if extra else '')


def data_br(iso):
    s = str(iso or '')[:10]
    return f'{s[8:10]}/{s[5:7]}/{s[:4]}' if len(s) == 10 else ''


# ---------------- dados ----------------
def documento(d):
    """CNPJ aparece inteiro; CPF, mascarado (LGPD): ***.456.789-**."""
    n = re.sub(r'\D', '', d or '')
    if len(n) == 14:
        return f'{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}'
    if len(n) == 11:
        return f'***.{n[3:6]}.{n[6:9]}-**'
    return (d or '').strip()[:40]


def rotulo_ato(a):
    return f"{a['tipo']}" + (f" nº {a['numero']}" if a.get('numero') else '') + (f"/{a['ano']}" if a.get('ano') else '')


def _atos(b, ids):
    ids = [i for i in ids if i]
    if not ids:
        return {}
    try:
        return {a['id']: dict(a, rotulo=rotulo_ato(a)) for a in db.todos(b, 'SELECT id, tipo, numero, ano, ementa, pdf_url FROM legislacao WHERE id = ANY(%s)', (ids,))}
    except Exception:
        return {}


def falta_desoneracao(x):
    f = []
    if not x.get('ato') and not (x.get('fundamento') or '').strip():
        f.append('fundamentação legal')
    if x.get('previsto') is None:
        f.append('valor previsto')
    if x.get('realizado') is None:
        f.append('valor realizado')
    if not x.get('beneficiarios'):
        f.append('beneficiários')
    return f


def falta_incentivo(x):
    f = []
    if not (x.get('beneficiario') or '').strip():
        f.append('beneficiário')
    if x.get('valor_aprovado') is None:
        f.append('valor aprovado')
    return f


def desoneracoes(b, ano=None, rid=None):
    w, p = [], []
    if ano:
        w.append('ano = %s'); p.append(ano)
    if rid:
        w.append('id = %s'); p.append(rid)
    xs = [dict(x) for x in db.todos(b, 'SELECT * FROM renuncias' + (' WHERE ' + ' AND '.join(w) if w else '') + ' ORDER BY ano DESC, tributo, especie, beneficio', p)]
    if not xs:
        return xs
    bens = {}
    for r in db.todos(b, 'SELECT * FROM renuncia_beneficiarios WHERE renuncia_id = ANY(%s) ORDER BY renuncia_id, ordem, id', ([x['id'] for x in xs],)):
        bens.setdefault(r['renuncia_id'], []).append(dict(r, doc=documento(r['documento'])))
    atos = _atos(b, [x['legislacao_id'] for x in xs])
    for x in xs:
        x['beneficiarios'] = bens.get(x['id'], [])
        x['ato'] = atos.get(x['legislacao_id'])
        x['norma'] = x['ato']['rotulo'] if x['ato'] else x['fundamento']
        x['falta'] = falta_desoneracao(x)
    return xs


def incentivos(b, ano=None, iid=None):
    w, p = [], []
    if ano:
        w.append('ano = %s'); p.append(ano)
    if iid:
        w.append('id = %s'); p.append(iid)
    xs = [dict(x) for x in db.todos(b, 'SELECT * FROM incentivos_cultura' + (' WHERE ' + ' AND '.join(w) if w else '') + ' ORDER BY ano DESC, area, projeto', p)]
    atos = _atos(b, [x['legislacao_id'] for x in xs])
    for x in xs:
        x['ato'] = atos.get(x['legislacao_id'])
        x['norma'] = x['ato']['rotulo'] if x['ato'] else x['fundamento']
        x['doc'] = documento(x['documento'])
        x['falta'] = falta_incentivo(x)
    return xs


def por_especie(xs):
    """16.2: previsto e realizado somados por tributo e espécie de benefício."""
    g = {}
    for x in xs:
        k = (x['tributo'] or '—', x['especie'] or '—')
        t = g.setdefault(k, {'tributo': k[0], 'especie': k[1], 'previsto': 0, 'realizado': 0, 'n': 0})
        t['previsto'] += x['previsto'] or 0
        t['realizado'] += x['realizado'] or 0
        t['n'] += 1
    return sorted(g.values(), key=lambda t: (t['tributo'], t['especie']))


def anos(b):
    h = hoje().year
    xs = set(range(h, h - 5, -1))
    for lista, L in LISTAS.items():
        xs |= {x['ano'] for x in db.todos(b, f"SELECT DISTINCT ano FROM {L['tabela']}")}
        xs |= {int(a) for a in declaracoes(b, lista) if a.isdigit()}
    return sorted((a for a in xs if 2000 <= a <= h + 1), reverse=True)


def tem_no_ano(b, lista, ano):
    return bool(db.um(b, f"SELECT 1 x FROM {LISTAS[lista]['tabela']} WHERE ano=%s LIMIT 1", (ano,)))


def coberto(b, lista, ano, dec=None):
    dec = declaracoes(b, lista) if dec is None else dec
    return str(ano) in dec or tem_no_ano(b, lista, ano)


# ---------------- PNTP ----------------
def pntp(b, h=None):
    h = h or hoje()
    link = '/transparencia/renuncia-de-receitas'
    R = {}
    for lista, crits in (('desoneracoes', ('16.1', '16.2', '16.3')), ('incentivos', ('16.4',))):
        dec = declaracoes(b, lista)
        xs = desoneracoes(b, h.year) if lista == 'desoneracoes' else incentivos(b, h.year)
        declarado = str(h.year) in dec and not xs
        rec = conferido(b, lista)
        atual = bool(rec) and rec >= h - timedelta(days=JANELA)
        falta_ano = [a for a in range(h.year - 3, h.year) if not coberto(b, lista, a, dec)]
        m_atual = (f'lista conferida ou alterada em {rec:%d/%m/%Y} (até {JANELA} dias)' if atual else
                   f'última conferência em {rec:%d/%m/%Y}: confira a lista (botão “A lista está em dia”) a cada mês' if rec else
                   'a lista nunca foi conferida: use o botão “A lista está em dia” no painel')
        m_serie = 'anos anteriores com cadastro ou declaração' if not falta_ano else f"faltam {', '.join(map(str, falta_ano))} (cadastro ou declaração de inexistência)"
        for k in crits:
            if declarado:
                disp, txt = True, f'declaração de inexistência de {h.year}'
            elif not xs:
                disp, txt = False, f"nada cadastrado em {h.year} e sem declaração de inexistência (Painel → Renúncia de receitas)"
            else:
                campo = {'16.1': 'fundamentação legal', '16.2': ('valor previsto', 'valor realizado'), '16.3': 'beneficiários', '16.4': None}[k]
                ruins = [x for x in xs if (any(c in x['falta'] for c in campo) if isinstance(campo, tuple) else (campo in x['falta'] if campo else x['falta']))]
                nome = 'projeto' if k == '16.4' else 'desoneração'
                if ruins:
                    disp = False
                    txt = f"{len(ruins)} de {len(xs)} {nome}(ões) de {h.year} sem " + (', '.join(campo) if isinstance(campo, tuple) else campo or ', '.join(ruins[0]['falta']))
                else:
                    disp = True
                    txt = {'16.1': f'{len(xs)} desoneração(ões) de {h.year} com a fundamentação legal de cada uma',
                           '16.2': f'previsto e realizado de {h.year} por tributo e espécie de benefício',
                           '16.3': f'beneficiários de {len(xs)} desoneração(ões) de {h.year}',
                           '16.4': f'{len(xs)} projeto(s) de {h.year} com beneficiário e valor aprovado'}[k]
            so_disp = k == '16.1'
            R[k] = dict(itens=dict(disponibilidade=disp, atualidade=disp and (atual or so_disp), serie=(not falta_ano) or so_disp, gravacao=True, filtro=True),
                        det=f'Renúncia de receitas: {txt}.', link=link + ('#incentivos' if k == '16.4' else ''),
                        motivos={'disponibilidade': txt, 'atualidade': m_atual, 'serie': m_serie, 'gravacao': 'CSV na página', 'filtro': 'filtro de ano'}, em_dia=atual)
    return R
