"""Educação (16/12/2026; PNTP 19.1 a 19.3; só Prefeitura).

Cadastro do painel (Transparência › Educação) com quatro partes: documentos (Plano Municipal de Educação, relatórios de
monitoramento, critérios das creches, atos, regimento, atas e pareceres do Conselho do Fundeb), lista de espera das
creches, composição do Conselho do Fundeb e recursos recebidos para a educação.

Importação automática para as mesmas tabelas (o que vem de fora fica igual ao cadastrado, com a origem anotada):
- FNDE, "Liberações — consultas gerais" (SIMAD, página pública sem API): PNAE, PNATE, PDDE, salário-educação e demais
  programas pagos ao CNPJ da Prefeitura, por ordem bancária.
- Tesouro Transparente (CKAN), "Transferências constitucionais para municípios": parcelas mensais do Fundeb.
O plano, a lista de espera e o conselho não têm fonte aberta: são cadastrados no painel."""
import csv, html, io, re, unicodedata
from datetime import date, datetime
import httpx
from . import db, config

DOCS = {'plano': 'Plano Municipal de Educação', 'relatorio_plano': 'Relatório de monitoramento do plano',
        'creche_criterios': 'Critérios de acesso às creches', 'fundeb_ato': 'Ato de nomeação do Conselho do Fundeb',
        'fundeb_regimento': 'Regimento do Conselho do Fundeb', 'fundeb_ata': 'Ata de reunião do Conselho do Fundeb',
        'fundeb_parecer': 'Parecer do Conselho do Fundeb sobre a prestação de contas', 'outro': 'Outro documento'}
GRUPO_DOC = {'plano': 'plano', 'relatorio_plano': 'plano', 'creche_criterios': 'creche', 'outro': 'plano'}
FUNCOES = ['Presidente', 'Vice-presidente', 'Titular', 'Suplente']
FONTES = {'fnde': 'FNDE', 'tesouro': 'Tesouro Nacional', 'cadastro': 'Cadastro'}
FNDE_URL = 'https://www.fnde.gov.br/pls/simad/internet_fnde.liberacoes_result_pc'
TT_PACOTE = 'https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show?id=transferencias-constitucionais-para-municipios'
UF_IBGE = {'11': 'RO', '12': 'AC', '13': 'AM', '14': 'RR', '15': 'PA', '16': 'AP', '17': 'TO', '21': 'MA', '22': 'PI', '23': 'CE', '24': 'RN', '25': 'PB',
           '26': 'PE', '27': 'AL', '28': 'SE', '29': 'BA', '31': 'MG', '32': 'ES', '33': 'RJ', '35': 'SP', '41': 'PR', '42': 'SC', '43': 'RS', '50': 'MS',
           '51': 'MT', '52': 'GO', '53': 'DF'}
MESES = {'JAN': 1, 'FEV': 2, 'MAR': 3, 'ABR': 4, 'MAI': 5, 'JUN': 6, 'JUL': 7, 'AGO': 8, 'SET': 9, 'OUT': 10, 'NOV': 11, 'DEZ': 12}
TRANSPORTE = None  # nos testes: httpx.MockTransport
CFG = 'educacao_importacao'


# ---------- leitura ----------
def documentos(b):
    xs = db.todos(b, 'SELECT * FROM edu_documentos ORDER BY COALESCE(ano, 0) DESC, data DESC NULLS LAST, id DESC')
    for x in xs:
        x['tipo_txt'] = DOCS.get(x['tipo'], x['tipo'])
    return xs


def creches(b):
    return db.todos(b, 'SELECT * FROM edu_creche_espera ORDER BY data_ref DESC, unidade, faixa')


def creche_atual(b):
    """Só a posição mais recente da lista de espera."""
    x = db.um(b, 'SELECT max(data_ref) d FROM edu_creche_espera')
    return (x['d'], db.todos(b, 'SELECT * FROM edu_creche_espera WHERE data_ref=%s ORDER BY unidade, faixa', (x['d'],))) if x and x['d'] else (None, [])


def conselho(b, todos=False):
    hoje = config.hoje()
    xs = db.todos(b, "SELECT * FROM edu_conselho ORDER BY array_position(ARRAY['Presidente','Vice-presidente','Titular','Suplente'], funcao), nome")
    return xs if todos else [x for x in xs if not x['fim'] or x['fim'] >= hoje]


def repasses_anos(b):
    return [r['ano'] for r in db.todos(b, 'SELECT DISTINCT ano FROM edu_repasses ORDER BY ano DESC')]


def repasses(b, ano):
    return db.todos(b, 'SELECT * FROM edu_repasses WHERE ano=%s ORDER BY data DESC NULLS LAST, mes DESC NULLS LAST, programa', (ano,))


def resumo(b, ano):
    """Total por programa no ano (Fundeb somado num item só)."""
    return db.todos(b, """SELECT CASE WHEN fonte='tesouro' THEN 'Fundeb' ELSE programa END programa, min(fonte) fonte, sum(valor) total, count(*) n
                          FROM edu_repasses WHERE ano=%s GROUP BY 1 ORDER BY 3 DESC""", (ano,))


def tem_dados(b):
    try:
        return bool(db.um(b, '''SELECT 1 x FROM edu_documentos UNION ALL SELECT 1 FROM edu_creche_espera UNION ALL SELECT 1 FROM edu_conselho
                                UNION ALL SELECT 1 FROM edu_repasses LIMIT 1'''))
    except Exception:
        return False


# ---------- gravação ----------
TABELAS = {'doc': ('edu_documentos', ('tipo', 'titulo', 'ano', 'data', 'url')),
           'creche': ('edu_creche_espera', ('data_ref', 'unidade', 'faixa', 'quantidade', 'url', 'obs')),
           'conselho': ('edu_conselho', ('nome', 'representacao', 'funcao', 'inicio', 'fim')),
           'repasse': ('edu_repasses', ('ano', 'mes', 'data', 'programa', 'detalhe', 'documento', 'valor'))}


def um(b, parte, rid):
    t, _ = TABELAS[parte]
    return db.um(b, f'SELECT * FROM {t} WHERE id=%s', (rid,))


def salvar(b, parte, d, rid=None, quem=''):
    t, campos = TABELAS[parte]
    vals = [d.get(k) for k in campos]
    if rid:
        db.exe(b, f"UPDATE {t} SET {', '.join(f'{k}=%s' for k in campos)} WHERE id=%s", (*vals, rid))
        return rid
    extra, ev = ('', ())
    if parte == 'repasse':
        extra, ev = ', chave, fonte', (f"cadastro|{d['ano']}|{d.get('programa')}|{d.get('documento')}|{d.get('valor')}|{datetime.now().timestamp()}", 'cadastro')
    return db.exe(b, f"INSERT INTO {t} ({', '.join(campos)}, criado_por{extra}) VALUES ({', '.join(['%s'] * (len(campos) + 1 + len(ev)))}) RETURNING id",
                  (*vals, quem, *ev))['id']


def remover(b, parte, rid):
    t, _ = TABELAS[parte]
    return db.exe(b, f'DELETE FROM {t} WHERE id=%s RETURNING id', (rid,))


# ---------- importação: FNDE ----------
def _txt(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def _valor(s):
    try:
        return float(s.replace('.', '').replace(',', '.'))
    except ValueError:
        return None


def ler_fnde(pagina: str):
    """Linhas da consulta de liberações: data, OB, valor, parcela, programa (as colunas bancárias ficam de fora).
    Cada programa tem o seu cabeçalho (o PNATE, por exemplo, não tem a coluna Parcela): as colunas saem do cabeçalho."""
    out, secao, cab = [], '', None
    for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', pagina):
        tds = [_txt(t) for t in re.findall(r'(?is)<t[dh][^>]*>(.*?)</t[dh]>', tr)]
        cheios = [t for t in tds if t]
        if not cheios:
            continue
        norm = [t.lower() for t in tds]
        if 'ob' in norm and 'valor' in norm:
            cab = {k: norm.index(k) for k in ('ob', 'valor', 'parcela', 'programa') if k in norm}
            cab['data'] = next((n for n, t in enumerate(norm) if t.startswith('data')), 0)
            continue
        m = re.match(r'^(\d{2})/([A-Z]{3})/(\d{4})$', tds[cab['data']] if cab and cab['data'] < len(tds) else cheios[0])
        if m and m.group(2) in MESES:
            g = (lambda k: tds[cab[k]] if cab and k in cab and cab[k] < len(tds) else '')
            v = _valor(g('valor')) if cab else None
            if v is None:
                continue
            out.append(dict(data=date(int(m.group(3)), MESES[m.group(2)], int(m.group(1))), documento=g('ob'), valor=v, parcela=g('parcela'),
                            programa=(g('programa') or secao).rstrip('. '), secao=secao))
        elif len(cheios) == 1 and cheios[0].isupper() and len(cheios[0]) > 6 and 'LIBERA' not in cheios[0]:
            secao = cheios[0]
    return out


def _cliente():
    return httpx.Client(transport=TRANSPORTE, timeout=90, follow_redirects=True, headers={'User-Agent': 'Mozilla/5.0 (portal de transparencia)'})


def importar_fnde(o, ano, cnpj):
    b = o['banco']; mun = (o.get('ibge') or '')[:6]
    uf = UF_IBGE.get((o.get('ibge') or '')[:2], '')
    with _cliente() as c:
        r = c.post(FNDE_URL, data=dict(p_ano=str(ano), p_programa='', p_uf=uf, p_municipio=mun, p_tp_entidade='', p_cgc=cnpj),
                   headers={'Referer': FNDE_URL})
    r.raise_for_status()
    pagina = r.content.decode('latin-1')
    n = 0
    for x in ler_fnde(pagina):
        prog = x['programa']
        sigla = re.match(r'^([A-Z]{3,})(?![a-z])', prog)
        prog_grupo = sigla.group(1) if sigla else prog.split(':')[0].strip()
        ch = f"fnde|{ano}|{x['documento']}|{x['programa']}|{x['parcela']}|{x['valor']:.2f}"
        n += db.exe(b, """INSERT INTO edu_repasses (chave, fonte, ano, mes, data, programa, detalhe, documento, valor, origem)
                          VALUES (%s,'fnde',%s,%s,%s,%s,%s,%s,%s,'FNDE: liberações') ON CONFLICT (chave) DO NOTHING RETURNING id""",
                    (ch, ano, x['data'].month, x['data'], prog_grupo, prog + (f" (parcela {x['parcela']})" if x['parcela'] else ''), f"OB {x['documento']}", x['valor'])) is not None
    return n


# ---------- importação: Fundeb (Tesouro) ----------
def _norm(s):
    return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().upper().strip()


def ler_tesouro(conteudo: bytes, municipio, uf):
    """Parcelas do Fundeb do município no CSV mensal (soma dos três decêndios por item)."""
    try:
        txt = conteudo.decode('utf-8')
    except UnicodeDecodeError:
        txt = conteudo.decode('latin-1')
    alvo = _norm(re.sub(r'\s*[(/].*$|\s+-\s+[A-Z]{2}$', '', municipio or '')); out = {}  # 'Borá (SP)' → BORA
    for row in csv.reader(io.StringIO(txt), delimiter=';'):
        if len(row) < 9 or _norm(row[0]) != alvo or row[1].strip() != uf or 'FUNDEB' not in row[8].upper():
            continue
        try:
            ano, mes = int(row[2]), int(row[3])
            v = sum(float(x or 0) for x in row[4:7])
        except ValueError:
            continue
        k = (ano, mes, row[7].strip(), row[8].strip())
        out[k] = round(out.get(k, 0) + v, 2)
    return out


def importar_fundeb(o, anos, maximo=None):
    """Baixa os CSVs mensais dos anos pedidos (nome Transferencia_Mensal_Municipios_AAAAMM) e grava o Fundeb do município."""
    b = o['banco']; uf = UF_IBGE.get((o.get('ibge') or '')[:2], '')
    with _cliente() as c:
        rs = c.get(TT_PACOTE).json()['result']['resources']
        alvo = [r for r in rs if re.search(r'(\d{6})', r.get('name') or '') and int(re.search(r'(\d{6})', r['name']).group(1)[:4]) in anos]
        alvo.sort(key=lambda r: r['name'], reverse=True)
        n = 0
        for r in alvo[:maximo] if maximo else alvo:
            for (ano, mes, item, transf), v in ler_tesouro(c.get(r['url']).content, o['municipio'], uf).items():
                ch = f'tesouro|{ano}|{mes:02d}|{item}|{transf}'
                x = db.exe(b, """INSERT INTO edu_repasses (chave, fonte, ano, mes, programa, detalhe, valor, origem)
                                 VALUES (%s,'tesouro',%s,%s,'Fundeb',%s,%s,'Tesouro Nacional: transferências constitucionais')
                                 ON CONFLICT (chave) DO UPDATE SET valor=EXCLUDED.valor RETURNING (xmax = 0) novo""",
                           (ch, ano, mes, ('Ajuste do Fundeb' if 'AJUSTE' in transf.upper() else 'Fundeb') + f' — parcela {item}' , v))
                n += bool(x and x['novo'])
    return n


def sincronizar(o, anos=None, fundeb_max=None):
    """Importa o FNDE e o Fundeb. Primeira vez: desde 2019; depois: o ano atual e o anterior."""
    from . import contratacoes
    b = o['banco']; hoje = config.hoje()
    st = db.cfg(b, CFG, {}) or {}
    anos = anos or (list(range(hoje.year - 1, hoje.year + 1)) if st.get('ok_em') else list(range(2019, hoje.year + 1)))
    if fundeb_max is None and st.get('ok_em'):  # depois da primeira vez, só os arquivos mais novos do Tesouro (cada mês ~7 MB)
        fundeb_max = 3
    cnpj = re.sub(r'\D', '', contratacoes.cnpj(b) or '')
    res = dict(fnde=0, fundeb=0, erros=[])
    if cnpj:
        for a in anos:
            try:
                res['fnde'] += importar_fnde(o, a, cnpj)
            except Exception as e:
                res['erros'].append(f'FNDE {a}: {type(e).__name__}')
    else:
        res['erros'].append('FNDE: CNPJ da Prefeitura não cadastrado')
    try:
        res['fundeb'] = importar_fundeb(o, set(anos) & {hoje.year - 1, hoje.year} or set(anos), fundeb_max)
    except Exception as e:
        res['erros'].append(f'Fundeb: {type(e).__name__}')
    st = dict(st, em=datetime.now().isoformat(timespec='minutes'), ultimo=res)
    if not res['erros']:
        st['ok_em'] = st['em']
    db.set_cfg(b, CFG, st)
    return res


def situacao(b):
    return db.cfg(b, CFG, {}) or {}


def tick():
    """Uma vez por dia, de madrugada, para cada Prefeitura com o cadastro de Educação em uso ou nunca sincronizada."""
    from . import orgaos
    agora = datetime.now()
    if not 3 <= agora.hour < 5:
        return
    for o in orgaos.todos():
        if o['tipo'] != 'executivo':
            continue
        try:
            st = situacao(o['banco'])
            if (st.get('em') or '')[:10] == agora.date().isoformat():
                continue
            sincronizar(o)
        except Exception:
            pass


# ---------- PNTP ----------
def pntp(b, hoje=None):
    hoje = hoje or config.hoje()
    link = '/transparencia/educacao'; out = {}
    tudo = lambda v: {i: v for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')}
    try:
        docs = documentos(b)
    except Exception:
        return out
    tipos = {d['tipo'] for d in docs}
    if 'plano' in tipos:
        it = tudo(True); it['atualidade'] = 'relatorio_plano' in tipos
        out['19.1'] = dict(itens=it, det='Plano Municipal de Educação publicado' + (' com relatório de monitoramento.' if 'relatorio_plano' in tipos else '; falta o relatório de resultados.'), link=link)
    d, cs = creche_atual(b)
    if cs:
        it = tudo(True); it['atualidade'] = (hoje - d).days <= 190; it['serie'] = 'creche_criterios' in tipos
        out['19.2'] = dict(itens=it, det=f"Lista de espera das creches de {d.strftime('%d/%m/%Y')}" + ('' if 'creche_criterios' in tipos else '; faltam os critérios de prioridade') + '.', link=link)
    mem = conselho(b)
    if mem:
        fun = tipos & {'fundeb_ata', 'fundeb_parecer', 'fundeb_regimento'}
        it = tudo(True); it['atualidade'] = bool(fun)
        out['19.3'] = dict(itens=it, det=f'{len(mem)} conselheiro(s) do Fundeb' + (' e documentos do funcionamento.' if fun else '; faltam atas ou regimento.'), link=link)
    return out
