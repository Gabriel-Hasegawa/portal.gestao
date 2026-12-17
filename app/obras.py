"""Obras (16/12/2026; PNTP 10.1 a 10.4; Prefeitura e Câmara).

Cadastro no painel (Transparência › Obras): dados da obra com localização (latitude e longitude, link do Google Maps ou
clique no mapa), planilha contratada (10.2), medições com quantidades executadas e valores pagos (10.3), fotos e
documentos, paralisação com motivo, responsável e data de reinício (10.4) e a declaração de que não há obras
paralisadas, gerada em PDF. O portal mostra mapa, lista com filtros e a ficha de cada obra.
Sugestões de cadastro: contratos (PNCP/sistema) com objeto de obra que ainda não viraram obra."""
import csv, io, re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from . import db, config

SITUACOES = {'nao_iniciada': 'Não iniciada', 'andamento': 'Em andamento', 'atraso': 'Em atraso', 'paralisada': 'Paralisada', 'concluida': 'Concluída'}
CORES = {'nao_iniciada': '#6b7280', 'andamento': '#1d4ed8', 'atraso': '#b45309', 'paralisada': '#b91c1c', 'concluida': '#15803d'}
TIPOS = ['Construção', 'Reforma', 'Ampliação', 'Pavimentação', 'Recapeamento', 'Infraestrutura', 'Saneamento', 'Iluminação', 'Outro']
ARQUIVOS = {'foto': 'Foto', 'contrato': 'Contrato', 'planilha': 'Planilha orçamentária', 'cronograma': 'Cronograma físico-financeiro',
            'medicao': 'Boletim de medição', 'aditivo': 'Aditivo', 'projeto': 'Projeto', 'art': 'ART/RRT', 'paralisacao': 'Ordem de paralisação', 'outro': 'Outro'}
OBRA_RX = r'(obra|constru|reforma|amplia|paviment|recape|drenag|infraestrut|ponte|cal[cç]ad|galeria|quadra|pra[cç]a|saneament|rede de [aá]gua|esgoto|ilumina[cç][aã]o p[uú]blica)'
VALIDADE_DECLARACAO = 183  # dias


# ---------- coordenadas ----------
def coordenadas(s):
    """'lat, lon', link do Google Maps (@lat,lon / q=lat,lon / !3dlat!4dlon) ou do OpenStreetMap → (lat, lon) | None."""
    s = (s or '').strip()
    if not s:
        return None
    for rx in (r'!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)', r'@(-?\d+\.\d+),\s*(-?\d+\.\d+)', r'[?&](?:q|query|ll|center)=(-?\d+\.\d+)(?:,|%2C)\s*(-?\d+\.\d+)',
               r'#map=\d+/(-?\d+\.\d+)/(-?\d+\.\d+)', r'^\s*(-?\d{1,2}(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:[.,]\d+)?)\s*$'):
        m = re.search(rx, s)
        if m:
            try:
                la, lo = float(m.group(1).replace(',', '.')), float(m.group(2).replace(',', '.'))
            except ValueError:
                continue
            if -90 <= la <= 90 and -180 <= lo <= 180:
                return round(la, 6), round(lo, 6)
    return None


# ---------- leitura ----------
def _enriquecer(b, x, hoje=None):
    hoje = hoje or config.hoje()
    x['situacao_txt'] = SITUACOES.get(x['situacao'], x['situacao'])
    x['cor'] = CORES.get(x['situacao'], '#1d4ed8')
    x['dias_restantes'] = (x['previsao'] - hoje).days if x['previsao'] and x['situacao'] not in ('concluida',) else None
    return x


def listar(b, so_publicadas=False, situacao='', ano=0, q=''):
    w, p = ['TRUE'], []
    if so_publicadas:
        w.append('publicado')
    if situacao in SITUACOES:
        w.append('situacao=%s'); p.append(situacao)
    if ano:
        w.append('(extract(year from coalesce(inicio, criado_em::date))=%s OR (inicio <= make_date(%s,12,31) AND coalesce(conclusao, previsao, make_date(%s,12,31)) >= make_date(%s,1,1)))')
        p += [ano, ano, ano, ano]
    if q:
        w.append("(titulo || ' ' || objeto || ' ' || empresa || ' ' || bairro || ' ' || endereco) ILIKE %s"); p.append(f'%{q}%')
    xs = db.todos(b, f"""SELECT o.*, (SELECT coalesce(sum(valor_pago),0) FROM obra_medicoes m WHERE m.obra_id=o.id) pago,
                         (SELECT count(*) FROM obra_medicoes m WHERE m.obra_id=o.id) n_medicoes,
                         (SELECT count(*) FROM obra_itens i WHERE i.obra_id=o.id) n_itens
                         FROM obras o WHERE {' AND '.join(w)}
                         ORDER BY CASE situacao WHEN 'paralisada' THEN 0 WHEN 'atraso' THEN 1 WHEN 'andamento' THEN 2 WHEN 'nao_iniciada' THEN 3 ELSE 4 END, inicio DESC NULLS LAST, id DESC""", p)
    return [_enriquecer(b, x) for x in xs]


def anos(b):
    return [r['a'] for r in db.todos(b, "SELECT DISTINCT extract(year from coalesce(inicio, criado_em::date))::int a FROM obras WHERE publicado ORDER BY 1 DESC")]


def uma(b, oid):
    x = db.um(b, 'SELECT * FROM obras WHERE id=%s', (oid,))
    return _enriquecer(b, x) if x else None


def itens(b, oid):
    return db.todos(b, '''SELECT i.*, coalesce((SELECT sum(mi.quantidade) FROM obra_medicao_itens mi WHERE mi.item_id=i.id),0) executado
                          FROM obra_itens i WHERE obra_id=%s ORDER BY ordem, id''', (oid,))


def medicoes(b, oid):
    xs = db.todos(b, 'SELECT * FROM obra_medicoes WHERE obra_id=%s ORDER BY numero, data', (oid,))
    for m in xs:
        m['itens'] = db.todos(b, '''SELECT i.item, i.descricao, i.unidade, i.preco_unit, mi.quantidade, round(mi.quantidade*i.preco_unit, 2) valor
                                    FROM obra_medicao_itens mi JOIN obra_itens i ON i.id=mi.item_id WHERE mi.medicao_id=%s ORDER BY i.ordem, i.id''', (m['id'],))
    return xs


def arquivos(b, oid):
    xs = db.todos(b, 'SELECT * FROM obra_arquivos WHERE obra_id=%s ORDER BY tipo, criado_em', (oid,))
    for a in xs:
        a['tipo_txt'] = ARQUIVOS.get(a['tipo'], a['tipo'])
    return xs


def pagamentos(b, x):
    """Empenhos do sistema de contabilidade para a empresa da obra (pelo CNPJ), com natureza de obras e instalações quando houver."""
    cnpj = re.sub(r'\D', '', x.get('empresa_cnpj') or '')
    if not cnpj:
        return []
    try:
        ini = (x['inicio'] or date(2000, 1, 1)).year - 1
        return db.todos(b, """SELECT ano, numero, data, natureza, coalesce(empenhado,0) empenhado, coalesce(liquidado,0) liquidado, coalesce(pago,0) pago
                              FROM empenhos WHERE regexp_replace(credor_cnpj, '\\D', '', 'g')=%s AND ano >= %s
                              AND (natureza ~* '4\\.?4\\.?90\\.?51|obras' OR %s = '' OR processo = %s) ORDER BY data DESC NULLS LAST LIMIT 300""",
                        (cnpj, ini, x.get('processo') or '', x.get('processo') or ''))
    except Exception:
        return []


def paralisadas(b):
    return [x for x in listar(b, so_publicadas=True) if x['situacao'] == 'paralisada']


def declaracoes(b):
    return db.todos(b, 'SELECT * FROM obra_declaracoes ORDER BY data_ref DESC, id DESC')


def declaracao_vigente(b, hoje=None):
    hoje = hoje or config.hoje()
    if paralisadas(b):
        return None
    d = db.um(b, 'SELECT * FROM obra_declaracoes ORDER BY data_ref DESC, id DESC LIMIT 1')
    return d if d and (hoje - d['data_ref']).days <= VALIDADE_DECLARACAO else None


def tem_dados(b):
    try:
        return bool(db.um(b, 'SELECT 1 x FROM obras WHERE publicado UNION ALL SELECT 1 FROM obra_declaracoes LIMIT 1'))
    except Exception:
        return False


# ---------- gravação ----------
CAMPOS = ('titulo', 'objeto', 'tipo', 'categoria', 'endereco', 'bairro', 'lat', 'lon', 'empresa', 'empresa_cnpj', 'contrato_id', 'contrato_numero',
          'processo', 'valor', 'fonte_recurso', 'inicio', 'previsao', 'conclusao', 'situacao', 'percentual', 'par_motivo', 'par_responsavel',
          'par_desde', 'par_reinicio', 'responsavel_tecnico', 'fiscal', 'publicado')


def salvar(b, d, oid=None, quem='', origem=''):
    vals = [d.get(k) for k in CAMPOS]
    if oid:
        db.exe(b, f"UPDATE obras SET {', '.join(f'{k}=%s' for k in CAMPOS)}, atualizado_em=now() WHERE id=%s", (*vals, oid))
        return oid
    return db.exe(b, f"INSERT INTO obras ({', '.join(CAMPOS)}, criado_por, origem) VALUES ({', '.join(['%s'] * len(CAMPOS))}, %s, %s) RETURNING id",
                  (*vals, quem, origem))['id']


def remover(b, oid):
    db.exe(b, 'DELETE FROM obras WHERE id=%s', (oid,))


def num(v):
    s = str(v or '').strip().replace('R$', '').replace(' ', '')
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError(f'número inválido: {v}')


def ler_planilha(conteudo: bytes):
    """CSV/TXT (; ou ,) com colunas item, descrição, unidade, quantidade, preço unitário [, total]. Cabeçalho opcional."""
    try:
        txt = conteudo.decode('utf-8-sig')
    except UnicodeDecodeError:
        txt = conteudo.decode('latin-1')
    sep = ';' if txt.count(';') >= txt.count(',') else ','
    out = []
    for n, row in enumerate(csv.reader(io.StringIO(txt), delimiter=sep), 1):
        row = [c.strip() for c in row]
        if not any(row):
            continue
        if len(row) < 5:
            raise ValueError(f'linha {n}: precisa de item, descrição, unidade, quantidade e preço unitário')
        try:
            q, pu = num(row[3]), num(row[4])
        except ValueError:
            if n == 1:
                continue  # cabeçalho
            raise ValueError(f'linha {n}: quantidade ou preço inválido')
        if q is None or pu is None:
            raise ValueError(f'linha {n}: quantidade ou preço vazio')
        tot = num(row[5]) if len(row) > 5 and row[5] else (q * pu).quantize(Decimal('0.01'))
        out.append(dict(item=row[0][:30], descricao=row[1][:500], unidade=row[2][:20], quantidade=q, preco_unit=pu, total=tot))
    if not out:
        raise ValueError('nenhuma linha de item encontrada')
    return out


def gravar_planilha(b, oid, linhas):
    db.exe(b, 'DELETE FROM obra_itens WHERE obra_id=%s', (oid,))
    for i, l in enumerate(linhas):
        db.exe(b, 'INSERT INTO obra_itens (obra_id, ordem, item, descricao, unidade, quantidade, preco_unit, total) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
               (oid, i, l['item'], l['descricao'], l['unidade'], l['quantidade'], l['preco_unit'], l['total']))


def ler_execucao(b, oid, conteudo: bytes):
    """CSV com item (código da planilha) e quantidade executada nesta medição → {item_id: quantidade}."""
    try:
        txt = conteudo.decode('utf-8-sig')
    except UnicodeDecodeError:
        txt = conteudo.decode('latin-1')
    sep = ';' if txt.count(';') >= txt.count(',') else ','
    por_item = {r['item']: r['id'] for r in db.todos(b, 'SELECT id, item FROM obra_itens WHERE obra_id=%s', (oid,)) if r['item']}
    out = {}
    for n, row in enumerate(csv.reader(io.StringIO(txt), delimiter=sep), 1):
        row = [c.strip() for c in row]
        if len(row) < 2 or not row[0]:
            continue
        try:
            q = num(row[-1])
        except ValueError:
            if n == 1:
                continue
            raise
        if row[0] not in por_item:
            raise ValueError(f'linha {n}: item {row[0]} não está na planilha contratada')
        out[por_item[row[0]]] = q or 0
    return out


def salvar_medicao(b, oid, d, execucao=None, mid=None, quem=''):
    campos = ('numero', 'data', 'periodo_ini', 'periodo_fim', 'valor_medido', 'valor_pago', 'data_pagamento', 'percentual', 'obs', 'url')
    calc = not d.get("valor_medido")
    vals = [(d.get(k) or 0) if k in ("valor_medido", "valor_pago") else d.get(k) for k in campos]
    if mid:
        db.exe(b, f"UPDATE obra_medicoes SET {', '.join(f'{k}=%s' for k in campos)} WHERE id=%s AND obra_id=%s", (*vals, mid, oid))
    else:
        mid = db.exe(b, f"INSERT INTO obra_medicoes (obra_id, {', '.join(campos)}, criado_por) VALUES (%s, {', '.join(['%s'] * len(campos))}, %s) RETURNING id",
                     (oid, *vals, quem))['id']
    if execucao is not None:
        db.exe(b, 'DELETE FROM obra_medicao_itens WHERE medicao_id=%s', (mid,))
        for iid, q in execucao.items():
            db.exe(b, 'INSERT INTO obra_medicao_itens (medicao_id, item_id, quantidade) VALUES (%s,%s,%s)', (mid, iid, q))
        if calc:
            v = db.um(b, 'SELECT coalesce(sum(mi.quantidade*i.preco_unit),0) v FROM obra_medicao_itens mi JOIN obra_itens i ON i.id=mi.item_id WHERE mi.medicao_id=%s', (mid,))['v']
            db.exe(b, 'UPDATE obra_medicoes SET valor_medido=%s WHERE id=%s', (round(v, 2), mid))
    if d.get('percentual') is not None:  # a última medição atualiza o percentual da obra
        ult = db.um(b, 'SELECT percentual FROM obra_medicoes WHERE obra_id=%s AND percentual IS NOT NULL ORDER BY numero DESC, data DESC LIMIT 1', (oid,))
        if ult:
            db.exe(b, 'UPDATE obras SET percentual=%s, atualizado_em=now() WHERE id=%s', (ult['percentual'], oid))
    return mid


# ---------- sugestões a partir dos contratos ----------
def sugestoes(b, limite=60):
    try:
        return db.todos(b, f"""SELECT c.id, c.ano, c.numero, c.fornecedor, c.objeto, c.valor, c.inicio, c.fim, c.fonte, c.processo FROM contratos c
                               WHERE c.objeto ~* %s AND NOT EXISTS (SELECT 1 FROM obras o WHERE o.contrato_id=c.id)
                               AND coalesce(c.fim, CURRENT_DATE) >= CURRENT_DATE - interval '2 years'
                               ORDER BY c.inicio DESC NULLS LAST LIMIT %s""", (OBRA_RX, limite))
    except Exception:
        return []


def de_contrato(b, cid, quem=''):
    c = db.um(b, 'SELECT * FROM contratos WHERE id=%s', (cid,))
    if not c:
        raise ValueError('contrato não encontrado')
    hoje = config.hoje()
    obj = (c['objeto'] or '').strip()
    tipo = next((t for t in TIPOS if t.lower()[:6] in obj.lower()), 'Outro')
    sit = 'concluida' if c['fim'] and c['fim'] < hoje else ('nao_iniciada' if c['inicio'] and c['inicio'] > hoje else 'andamento')
    d = dict(titulo=obj[:120] or f"Contrato {c['numero']}", objeto=obj, tipo=tipo, categoria='', endereco='', bairro='', lat=None, lon=None,
             empresa=c['fornecedor'] or '', empresa_cnpj='', contrato_id=c['id'], contrato_numero=c['numero'] or '', processo=c.get('processo') or '',
             valor=c['valor'], fonte_recurso='', inicio=c['inicio'], previsao=c['fim'], conclusao=c['fim'] if sit == 'concluida' else None,
             situacao=sit, percentual=100 if sit == 'concluida' else 0, par_motivo='', par_responsavel='', par_desde=None, par_reinicio=None,
             responsavel_tecnico='', fiscal='', publicado=False)
    return salvar(b, d, None, quem, origem=f"contrato:{c.get('fonte', '')}:{c['id']}")


# ---------- declaração (PDF) ----------
TEXTO_DECLARACAO = ('Declaro, para fins de transparência pública e atendimento ao art. 8º da Lei nº 12.527/2011 e ao art. 94 da Lei nº 14.133/2021, '
                    'que, na data de {data}, o(a) {orgao} não possui obras paralisadas, isto é, nenhuma obra com execução interrompida '
                    'em contratos sob sua responsabilidade.')


def texto_declaracao(orgao_nome, data_ref):
    return TEXTO_DECLARACAO.format(data=data_ref.strftime('%d/%m/%Y'), orgao=orgao_nome)


def salvar_declaracao(b, data_ref, declarante, cargo, texto, quem=''):
    if paralisadas(b):
        raise ValueError('há obra marcada como paralisada: a declaração não pode ser emitida')
    return db.exe(b, 'INSERT INTO obra_declaracoes (data_ref, declarante, cargo, texto, criado_por) VALUES (%s,%s,%s,%s,%s) RETURNING id',
                  (data_ref, declarante, cargo, texto, quem))['id']


def pdf_declaracao(d, orgao_nome, municipio=''):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from xml.sax.saxutils import escape
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=3 * cm, rightMargin=2.5 * cm, topMargin=3 * cm, bottomMargin=2.5 * cm,
                            title='Declaração de inexistência de obras paralisadas', author=orgao_nome)
    ss = getSampleStyleSheet()
    cab = ParagraphStyle('cab', parent=ss['Title'], fontSize=13, leading=17)
    tit = ParagraphStyle('tit', parent=ss['Title'], fontSize=15, leading=20, spaceBefore=24, spaceAfter=24)
    cor = ParagraphStyle('cor', parent=ss['BodyText'], fontSize=12, leading=19, alignment=4, firstLineIndent=1.5 * cm)
    ctr = ParagraphStyle('ctr', parent=ss['BodyText'], fontSize=12, leading=17, alignment=1)
    meses = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
    dr = d['data_ref']
    corpo = [Paragraph(escape(orgao_nome), cab), Paragraph('DECLARAÇÃO DE INEXISTÊNCIA DE OBRAS PARALISADAS', tit),
             Paragraph(escape(d['texto']), cor), Spacer(1, 1.2 * cm),
             Paragraph(escape(f"{municipio + ', ' if municipio else ''}{dr.day} de {meses[dr.month - 1]} de {dr.year}."), ctr)]
    if d.get('declarante'):  # declarações antigas com declarante; as novas não têm assinatura (17/12/2026)
        corpo += [Spacer(1, 1.2 * cm), Paragraph(f"<b>{escape(d['declarante'])}</b>", ctr), Paragraph(escape(d['cargo'] or ''), ctr)]
    doc.build(corpo)
    return buf.getvalue()


# ---------- PNTP ----------
def pntp(b, hoje=None):
    hoje = hoje or config.hoje()
    link = '/transparencia/obras'
    out = {}
    try:
        xs = listar(b, so_publicadas=True)
    except Exception:
        return out
    tudo = lambda v: {i: v for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')}
    if xs:
        completas = [x for x in xs if x['objeto'] and x['empresa'] and x['inicio'] and (x['previsao'] or x['conclusao'])]
        recentes = [x for x in xs if x['situacao'] != 'concluida' or (x['conclusao'] and (hoje - x['conclusao']).days <= 365)]
        it = tudo(True); it['disponibilidade'] = bool(completas); it['atualidade'] = bool(recentes)
        out['10.1'] = dict(itens=it, det=f'{len(xs)} obra(s) publicada(s), {len(completas)} com objeto, empresa, datas, situação e percentual.', link=link)
        com_itens = [x for x in xs if x['n_itens']]
        if com_itens:
            it = tudo(True); it['atualidade'] = any(x in recentes for x in com_itens)
            out['10.2'] = dict(itens=it, det=f'{len(com_itens)} obra(s) com a planilha de quantitativos e preços contratados.', link=link)
        com_med = [x for x in xs if x['n_medicoes']]
        if com_med:
            it = tudo(True); it['atualidade'] = any(x in recentes for x in com_med)
            out['10.3'] = dict(itens=it, det=f'{len(com_med)} obra(s) com medições (quantitativos executados e valores pagos).', link=link)
    par = [x for x in xs if x['situacao'] == 'paralisada']
    if par:
        ok = [x for x in par if x['par_motivo'] and x['par_responsavel'] and x['par_reinicio']]
        it = tudo(True); it['disponibilidade'] = len(ok) == len(par)
        out['10.4'] = dict(itens=it, det=f'{len(par)} obra(s) paralisada(s), {len(ok)} com motivo, responsável e data de reinício.', link=link + '#paralisadas')
    else:
        d = declaracao_vigente(b, hoje)
        if d:
            out['10.4'] = dict(itens=tudo(True), det=f"Declaração de inexistência de obras paralisadas de {d['data_ref'].strftime('%d/%m/%Y')}.", link=link + '#paralisadas')
    return out
