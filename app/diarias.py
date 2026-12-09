"""Diárias (09/12/2026, PNTP 7.1 e 7.2).

7.1 — pagamentos de diárias. Vêm do sistema contábil (Fiorilli, Despesas → Diarias). A fonte traz favorecido, cargo (nem
sempre), unidade, valor e o HISTÓRICO do empenho; quantidade de diárias, período, destino e motivo só existem se o setor os
escrever no histórico. `analisar` lê o histórico (formato livre ou o modelo com rótulos: "Destino: … Período: … Motivo: …"),
`completar` preenche o cargo pela folha de pagamento (mesmo nome) e aplica o que o órgão completou à mão no painel
(tabela diarias_complemento, que a coleta não sobrescreve).

7.2 — tabela de valores das diárias (dentro do Estado, fora do Estado e fora do país), com a vigência e a norma que a
fixa (ato da Legislação do portal, documento ou link). Tabelas diarias_tabelas e diarias_valores."""
import re, unicodedata
from datetime import date, timedelta
from . import db

MESES = {'janeiro': 1, 'fevereiro': 2, 'marco': 3, 'abril': 4, 'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8, 'setembro': 9,
         'outubro': 10, 'novembro': 11, 'dezembro': 12}
MODELO = 'Diárias de 03/12/2026 a 05/12/2026 (3 diárias). Destino: Bauru/SP. Motivo: acompanhar paciente em consulta no Hospital Estadual.'
CAMPOS = (('cargo', 'cargo'), ('quantidade', 'quantidade de diárias'), ('saida', 'período'), ('destino', 'destino'), ('finalidade', 'motivo'))
JANELA = 60       # dias: a autoavaliação olha os pagamentos dos últimos 60 dias
MINIMO = 0.9      # e exige 90% deles completos


def _sem_acento(s):
    return unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode()


def _mes(tok):
    t = re.sub(r'(.)\1+', r'\1', _sem_acento(tok).lower())  # "nnovembro" → "novembro"
    for nome, n in MESES.items():
        if re.sub(r'(.)\1+', r'\1', nome) == t or (len(t) >= 3 and nome.startswith(t)):
            return n
    return None


def _data(d, m, a, ref):
    """Data de um dia/mês sem ano (ou com ano de 2 dígitos), perto da data do pagamento."""
    try:
        if a:
            a = int(a)
            a = a + 2000 if a < 100 else a
            return date(a, int(m), int(d))
        x = date(ref.year, int(m), int(d))
        return date(ref.year - 1, int(m), int(d)) if x > ref + timedelta(days=31) else x
    except ValueError:
        return None


def _datas(texto, ref):
    """Todas as datas citadas no histórico: '27 e 30 de novembro e 01, 02 de dezembro', '05/03', '03/12/2026 a 05/12/2026'."""
    s = _sem_acento(texto).lower()
    ds = set()
    # intervalo explícito: 03/12/2026 a 05/12/2026 (ou "de 03/12 até 05/12")
    for a, b in re.findall(r'(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s*(?:a|ate|-|–)\s*(\d{1,2}/\d{1,2}(?:/\d{2,4})?)', s):
        da, db_ = [_data(*(x.split('/') + [None])[:3], ref) for x in (a, b)]
        if da and db_ and da <= db_ <= da + timedelta(days=60):
            ds |= {da + timedelta(days=i) for i in range((db_ - da).days + 1)}
            s = s.replace(a, ' ', 1).replace(b, ' ', 1)
    for d, m, a in re.findall(r'(?<!\d)(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?!\d)', s):
        x = _data(d, m, a, ref)
        if x:
            ds.add(x)
    # "27 e 30 de novembro", "dia15 de maio", "30 e 31 de agosto e 1 de setembro"
    for dias, mes in re.findall(r'((?:\d{1,2}\s*(?:,|e|a)?\s*)+)de\s+([a-z]{3,12})', s):
        m = _mes(mes)
        if not m:
            continue
        nums = [int(x) for x in re.findall(r'\d{1,2}', dias)]
        if re.search(r'\d\s*a\s*\d', dias) and len(nums) == 2 and nums[0] < nums[1]:  # "03 a 05 de dezembro"
            nums = list(range(nums[0], nums[1] + 1))
        for d in nums:
            x = _data(d, m, None, ref)
            if x:
                ds.add(x)
    if not ds:  # "dos dias 16, 19, 20 e 23" sem o mês: o mês do pagamento (ou o anterior, se o dia ainda não chegou)
        m = re.search(r'\bdias?\s*((?:\d{1,2}\s*(?:,|e)?\s*)+)(?!\s*(?:de\s+[a-z]|/|\d))', s)
        nums = sorted({int(x) for x in re.findall(r'\d{1,2}', m.group(1))}) if m else []
        if nums and all(1 <= n <= 31 for n in nums):
            mes = ref.replace(day=1) if nums[-1] <= ref.day else (ref.replace(day=1) - timedelta(days=1)).replace(day=1)
            for n in nums:
                x = _data(n, mes.month, mes.year, ref)
                if x:
                    ds.add(x)
    return sorted(ds)


def _rotulo(texto, *nomes):
    """Valor depois de 'Destino:', 'Motivo:' etc. até o próximo rótulo ou o fim da frase."""
    rot = '|'.join(nomes)
    outros = r'destino|motivo|finalidade|objetivo|periodo|per[ií]odo|quantidade|qtd|cargo|valor'
    m = re.search(rf'(?:{rot})\s*[:\-–]\s*(.+?)(?=\s*(?:{outros})\s*[:\-–]|\s*\.\s|\s*;|$)', texto, re.I)
    return m.group(1).strip(' .,;-–') if m else ''


def analisar(texto, data_pag, quant=None):
    """Quantidade, saída, retorno, destino e motivo lidos do histórico da diária."""
    texto = ' '.join(str(texto or '').split())
    ref = data_pag or date.today()
    ds = _datas(texto, ref)
    q = None
    m = re.search(r'\((\d+(?:[.,]5)?)\s*di[áa]rias?\)|(?:qtd|quantidade)\s*(?:de\s+di[áa]rias)?\s*[:\-–]?\s*(\d+(?:[.,]5)?)', texto, re.I)
    if m:
        q = float((m.group(1) or m.group(2)).replace(',', '.'))
    try:
        q = q or (float(str(quant).replace(',', '.')) if str(quant or '').strip() else None)
    except ValueError:
        pass
    q = q or (len(ds) or None)
    destino = _rotulo(texto, 'destino', 'local')
    if not destino:  # "… em Bauru/SP", "… para São Paulo - SP"
        m = re.search(r"\b(?:em|para|a|ao|à)\s+([A-ZÀ-Ú][\wÀ-ú'.]*(?:\s+(?:de|do|da|dos|das|d')?\s*[A-ZÀ-Ú][\wÀ-ú'.]*)*)\s*[/\-–]\s*([A-Z]{2})\b", texto)
        destino = f'{m.group(1)}/{m.group(2)}' if m else ''
    return dict(quantidade=q, saida=ds[0] if ds else None, retorno=ds[-1] if ds else None, destino=destino[:200],
                finalidade=_rotulo(texto, 'motivo', 'finalidade', 'objetivo')[:600])


def _nome(s):
    s = re.split(r'\s+[-–]\s+', str(s or ''))[0]
    return ' '.join(_sem_acento(s).upper().split())


def completar(b, ano):
    """Depois de cada coleta: cargo pela folha (mesmo nome, quando só há um cargo) e os complementos feitos no painel."""
    if db.ENSAIO.get() is not None:
        return
    cargos = {}
    for r in db.todos(b, 'SELECT DISTINCT ON (registro) nome, cargo FROM servidores WHERE ano BETWEEN %s AND %s AND cargo<>%s ORDER BY registro, ano DESC, mes DESC',
                      (ano - 1, ano, '')):
        cargos.setdefault(_nome(r['nome']), set()).add(r['cargo'])
    for d in db.todos(b, "SELECT id, favorecido FROM diarias WHERE ano=%s AND coalesce(cargo,'')=''", (ano,)):
        c = cargos.get(_nome(d['favorecido']))
        if c and len(c) == 1:
            db.exe(b, "UPDATE diarias SET cargo=%s, cargo_origem='folha' WHERE id=%s", (next(iter(c)), d['id']))
    db.exe(b, """UPDATE diarias d SET cargo=CASE WHEN coalesce(c.cargo,'')<>'' THEN c.cargo ELSE d.cargo END,
                 cargo_origem=CASE WHEN coalesce(c.cargo,'')<>'' THEN 'painel' ELSE d.cargo_origem END,
                 quantidade=coalesce(c.quantidade, d.quantidade), saida=coalesce(c.saida, d.saida), retorno=coalesce(c.retorno, d.retorno),
                 destino=CASE WHEN coalesce(c.destino,'')<>'' THEN c.destino ELSE d.destino END,
                 finalidade=CASE WHEN coalesce(c.finalidade,'')<>'' THEN c.finalidade ELSE d.finalidade END
                 FROM diarias_complemento c WHERE c.chave=d.chave AND d.ano=%s""", (ano,))


def falta(d):
    return [rot for k, rot in CAMPOS if d.get(k) in (None, '')]


def resumo(b, hoje):
    """Pagamentos dos últimos JANELA dias (ou, sem eles, do ano): quantos têm cada campo exigido."""
    rs = db.todos(b, 'SELECT cargo, quantidade, saida, destino, finalidade FROM diarias WHERE data >= %s', (hoje - timedelta(days=JANELA),))
    janela = f'dos últimos {JANELA} dias'
    if not rs:
        rs = db.todos(b, 'SELECT cargo, quantidade, saida, destino, finalidade FROM diarias WHERE ano=%s', (hoje.year,))
        janela = f'de {hoje.year}'
    n = len(rs)
    por = {rot: sum(1 for r in rs if r.get(k) not in (None, '')) for k, rot in CAMPOS}
    completos = sum(1 for r in rs if not falta(r))
    return dict(n=n, janela=janela, por=por, completos=completos, ok=bool(n) and completos >= MINIMO * n)


def pntp_71(b, hoje, base):
    """7.1 (Prefeitura): a disponibilidade passa a ser medida pelos dados (era sempre 'falta'): 90% dos pagamentos recentes
    com nome, cargo, valor, quantidade, período, destino e motivo."""
    rs = resumo(b, hoje)
    if rs['n']:
        faltas = ', '.join(f"{rot} em {rs['n'] - v} de {rs['n']}" for rot, v in rs['por'].items() if v < rs['n'])
        txt = (f"{rs['completos']} de {rs['n']} pagamentos {rs['janela']} completos" +
               (f"; faltam {faltas}" if faltas else '') + f" (o PNTP pede todos; o portal aceita a partir de {int(MINIMO * 100)}%)")
    else:
        txt = f'nenhum pagamento de diária {rs["janela"]}'
    base = dict(base, itens=dict(base['itens'], disponibilidade=rs['ok']))
    base['motivos'] = dict(base['motivos'], disponibilidade=txt)
    base['det'] = re.sub(r'; falta: [^;]*', '', base['det'])
    if not rs['ok']:
        base['det'] = base['det'].rstrip('.') + f'; {txt}.'
    return base


# ---------------- 7.2: tabela de valores ----------------
def tabelas(b):
    xs = db.todos(b, 'SELECT * FROM diarias_tabelas ORDER BY inicio DESC, id DESC')
    for x in xs:
        x['valores'] = db.todos(b, 'SELECT * FROM diarias_valores WHERE tabela_id=%s ORDER BY ordem, id', (x['id'],))
        x['simples'] = db.todos(b, 'SELECT * FROM diarias_simples WHERE tabela_id=%s ORDER BY ordem, id', (x['id'],))  # formato da norma (09/12/2026)
        x['ato'] = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (x['legislacao_id'],)) if x['legislacao_id'] else None
        x['norma_txt'] = (f"{x['ato']['tipo']}{' nº ' + x['ato']['numero'] if x['ato']['numero'] else ''}{'/' + str(x['ato']['ano']) if x['ato']['ano'] else ''}"
                          if x['ato'] else x['norma'])
    return xs


def tabela(b, tid):
    return next((x for x in tabelas(b) if x['id'] == tid), None)


def vigente_em(xs, dia):
    return next((x for x in xs if x['inicio'] <= dia and (not x['fim'] or x['fim'] >= dia)), None)


def cobre_ano(xs, ano):
    return any(x['inicio'] <= date(ano, 12, 31) and (not x['fim'] or x['fim'] >= date(ano, 1, 1)) for x in xs)


def falta_tabela(x):
    f = []
    if not x['valores'] and not x.get('simples'):
        f.append('valores')
    elif x['valores'] and not any(v['dentro_estado'] is not None for v in x['valores']):
        f.append('valor dentro do Estado')
    if not (x['ato'] or x['norma'] or x['documento']):
        f.append('norma que fixa os valores')
    return f


def pntp_72(b, hoje):
    xs = tabelas(b)
    v = vigente_em(xs, hoje)
    falta_ano = [a for a in range(hoje.year - 3, hoje.year) if not cobre_ano(xs, a)]
    if v:
        fv = falta_tabela(v)
        disp = not fv
        txt = (f"tabela vigente desde {v['inicio']:%d/%m/%Y} ({v['norma_txt'] or 'sem norma'}), {len(v['valores']) or len(v.get('simples') or [])} linha(s) de valores" if disp else
               f"tabela vigente desde {v['inicio']:%d/%m/%Y} incompleta: falta {', '.join(fv)}")
    else:
        disp, txt = False, 'nenhuma tabela de valores vigente hoje cadastrada'
    mot = {'disponibilidade': txt, 'atualidade': 'a tabela publicada é a vigente' if v else 'cadastre a tabela vigente',
           'serie': ('tabelas que valeram nos 3 anos anteriores publicadas' if not falta_ano else
                     f"falta a tabela que valeu em {', '.join(map(str, falta_ano))} (cadastre com a vigência)"),
           'gravacao': 'não exigido', 'filtro': 'escolha do ano na página'}
    return dict(itens=dict(disponibilidade=disp, atualidade=bool(v), serie=not falta_ano, gravacao=True, filtro=bool(xs)),
                det=f"Tabela de valores das diárias: {txt}.", link='/transparencia/diarias-valores', motivos=mot)
