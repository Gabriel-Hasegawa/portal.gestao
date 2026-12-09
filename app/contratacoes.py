"""Plano de contratações anual e sancionados (09/12/2026, PNTP 8.6 e 8.7; Prefeitura e Câmara).

- PCA (8.6): por ano. O portal consulta o PNCP pelo CNPJ do órgão (Dados do órgão) uma vez por dia e guarda o que
  achou (itens, valor, publicação); o órgão pode anexar o documento do plano (arquivo ou link) e a norma que o aprova.
  Ano sem plano: declaração de não elaboração, publicada com a justificativa.
- Sancionados (8.7): licitantes e contratados com sanção administrativa aplicada pelo órgão (Lei 14.133, art. 156),
  com o ato da decisão. Ano sem sanção: declaração de inexistência, publicada no portal.
Tudo aparece no portal em /transparencia/plano-de-contratacoes e /transparencia/sancoes; nada fica só no painel."""
import re
from datetime import date, datetime, timedelta
import httpx
from . import db, config

PNCP = 'https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/pca/{ano}/consolidado'
PNCP_APP = 'https://pncp.gov.br/app/pca/{cnpj}/{ano}'
PNCP_CSV = 'https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/pca/{ano}/csv'
TRANSPORTE = None  # nos testes: httpx.MockTransport
SANCOES = ['Advertência', 'Multa', 'Impedimento de licitar e contratar', 'Declaração de inidoneidade para licitar ou contratar',
           'Suspensão temporária (Lei 8.666/1993)', 'Outra']
FUNDAMENTO = {'Advertência': 'Lei 14.133/2021, art. 156, I', 'Multa': 'Lei 14.133/2021, art. 156, II',
              'Impedimento de licitar e contratar': 'Lei 14.133/2021, art. 156, III', 'Declaração de inidoneidade para licitar ou contratar': 'Lei 14.133/2021, art. 156, IV',
              'Suspensão temporária (Lei 8.666/1993)': 'Lei 8.666/1993, art. 87, III'}
PAPEIS = ['Contratado', 'Licitante']
DECL = {'pca': 'não elaborou o plano de contratações anual',
        'sancoes': 'não aplicou sanção administrativa a licitantes ou contratados'}
JANELA = 30


def hoje():
    return config.hoje()


def data_br(iso):
    s = str(iso or '')[:10]
    return f'{s[8:10]}/{s[5:7]}/{s[:4]}' if len(s) == 10 else ''


def documento(d):
    """CNPJ inteiro; CPF mascarado (LGPD)."""
    n = re.sub(r'\D', '', d or '')
    if len(n) == 14:
        return f'{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}'
    if len(n) == 11:
        return f'***.{n[3:6]}.{n[6:9]}-**'
    return ''


# ---------------- declarações e conferência (config 'contratacoes') ----------------
def _cfg(b):
    return db.cfg(b, 'contratacoes', {}) or {}


def _parte(b, lista):
    return _cfg(b).get(lista) or {}


def _gravar(b, lista, p):
    c = _cfg(b); c[lista] = p
    db.set_cfg(b, 'contratacoes', c)


def declaracoes(b, lista):
    return {str(k): v for k, v in (_parte(b, lista).get('decl') or {}).items()}


def declarar(b, lista, ano, texto, quem):
    p = _parte(b, lista); d = p.get('decl') or {}
    d[str(ano)] = {'texto': (texto or '').strip()[:600], 'em': hoje().isoformat(), 'por': (quem or '')[:120]}
    p['decl'] = d; p['conferido'] = hoje().isoformat()
    _gravar(b, lista, p)


def retirar(b, lista, ano):
    p = _parte(b, lista)
    (p.get('decl') or {}).pop(str(ano), None)
    _gravar(b, lista, p)


def conferir(b, lista):
    p = _parte(b, lista); p['conferido'] = hoje().isoformat()
    _gravar(b, lista, p)


def conferido(b, lista):
    p = _parte(b, lista); datas = []
    for v in [p.get('conferido')] + [x.get('em') for x in (p.get('decl') or {}).values()]:
        try:
            datas.append(date.fromisoformat(str(v)[:10]))
        except (TypeError, ValueError):
            pass
    t = db.um(b, f"SELECT max(alterado_em) t FROM {'pca' if lista == 'pca' else 'sancoes'}")['t']
    if t:
        datas.append(t.date())
    return max(datas) if datas else None


def texto_declaracao(nome_orgao, lista, ano, dec):
    extra = (dec.get('texto') or '').strip()
    return f'Em {ano}, {nome_orgao} {DECL[lista]}.' + (f' {extra}' if extra else '')


# ---------------- PCA ----------------
def cnpj(b):
    return re.sub(r'\D', '', (db.cfg(b, 'identidade', {}) or {}).get('cnpj') or '')


def links_pncp(c, ano):
    return dict(app=PNCP_APP.format(cnpj=c, ano=ano), csv=PNCP_CSV.format(cnpj=c, ano=ano)) if c else {}


def consultar_pncp(b, anos=None, cliente=None):
    """Consulta o PNCP pelos PCA dos anos (padrão: ano anterior, atual e seguinte) e grava o resultado. {ano: True/False/None(erro)}."""
    c = cnpj(b)
    if len(c) != 14:
        return {}
    h = hoje().year
    anos = anos or [h - 1, h, h + 1]
    out = {}
    with (cliente or httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), transport=TRANSPORTE,
                                  headers={'User-Agent': config.USER_AGENT + ' (plano de contratacoes do proprio orgao)'})) as cli:
        for a in anos:
            try:
                r = cli.get(PNCP.format(cnpj=c, ano=a))
            except httpx.HTTPError:
                out[a] = None; continue
            if r.status_code == 404:
                db.exe(b, """INSERT INTO pca (ano, pncp_consultado) VALUES (%s, now())
                             ON CONFLICT (ano) DO UPDATE SET pncp_itens=NULL, pncp_valor=NULL, pncp_publicado=NULL, pncp_atualizado=NULL, pncp_consultado=now()""", (a,))
                out[a] = False; continue
            if r.status_code != 200:
                out[a] = None; continue
            d = r.json()
            pub = lambda k: datetime.fromisoformat(d[k][:19]) if d.get(k) else None
            db.exe(b, """INSERT INTO pca (ano, pncp_itens, pncp_valor, pncp_publicado, pncp_atualizado, pncp_consultado) VALUES (%s,%s,%s,%s,%s,now())
                         ON CONFLICT (ano) DO UPDATE SET pncp_itens=EXCLUDED.pncp_itens, pncp_valor=EXCLUDED.pncp_valor, pncp_publicado=EXCLUDED.pncp_publicado,
                         pncp_atualizado=EXCLUDED.pncp_atualizado, pncp_consultado=now()""",
                   (a, d.get('quantidade'), d.get('valorTotal'), pub('dataPublicacaoPncp'), pub('dataAtualizacao')))
            out[a] = True
    db.exe(b, "DELETE FROM pca WHERE pncp_publicado IS NULL AND documento='' AND obs='' AND legislacao_id IS NULL AND ano NOT IN (SELECT unnest(%s::int[]))", (list(out),))
    return out


def planos(b):
    """Anos com PCA (PNCP ou documento do órgão), do mais recente."""
    c = cnpj(b)
    xs = [dict(x) for x in db.todos(b, "SELECT * FROM pca WHERE pncp_publicado IS NOT NULL OR documento<>'' ORDER BY ano DESC")]
    atos = {}
    ids = [x['legislacao_id'] for x in xs if x['legislacao_id']]
    if ids:
        try:
            atos = {a['id']: a for a in db.todos(b, 'SELECT id, tipo, numero, ano FROM legislacao WHERE id = ANY(%s)', (ids,))}
        except Exception:
            atos = {}
    for x in xs:
        x['pncp'] = links_pncp(c, x['ano']) if x['pncp_publicado'] else {}
        a = atos.get(x['legislacao_id'])
        x['ato'] = dict(a, rotulo=f"{a['tipo']}" + (f" nº {a['numero']}" if a.get('numero') else '') + (f"/{a['ano']}" if a.get('ano') else '')) if a else None
    return xs


def pca_do_ano(b, ano):
    return db.um(b, 'SELECT * FROM pca WHERE ano=%s', (ano,))


def tick_pncp():
    """Worker: consulta o PNCP uma vez por dia em cada órgão com CNPJ."""
    from . import orgaos
    d = hoje().isoformat()
    for o in orgaos.todos():
        b = o['banco']
        try:
            p = _parte(b, 'pca')
            if p.get('pncp_dia') == d or len(cnpj(b)) != 14:
                continue
            consultar_pncp(b)
            p = _parte(b, 'pca'); p['pncp_dia'] = d
            _gravar(b, 'pca', p)
        except Exception:
            pass


# ---------------- sancionados ----------------
def sancoes(b, ano=None, sid=None):
    w, p = [], []
    if ano:
        w.append('extract(year from aplicada_em)=%s'); p.append(ano)
    if sid:
        w.append('id=%s'); p.append(sid)
    xs = [dict(x) for x in db.todos(b, 'SELECT * FROM sancoes' + (' WHERE ' + ' AND '.join(w) if w else '') + ' ORDER BY aplicada_em DESC, id DESC', p)]
    h = hoje()
    for x in xs:
        x['doc'] = documento(x['documento'])
        x['ano'] = x['aplicada_em'].year
        x['vigente'] = (x['fim'] is None or x['fim'] >= h) if x['sancao'] not in ('Advertência', 'Multa') else None
    return xs


def anos(b, lista):
    h = hoje().year
    xs = set(range(h, h - 5, -1))
    if lista == 'sancoes':
        xs |= {int(x['a']) for x in db.todos(b, 'SELECT DISTINCT extract(year from aplicada_em)::int a FROM sancoes')}
    else:
        xs |= {x['ano'] for x in db.todos(b, 'SELECT ano FROM pca')} | {h + 1}
    xs |= {int(a) for a in declaracoes(b, lista) if a.isdigit()}
    return sorted((a for a in xs if 2000 <= a <= h + 1), reverse=True)


def tem_no_ano(b, lista, ano):
    if lista == 'sancoes':
        return bool(db.um(b, 'SELECT 1 x FROM sancoes WHERE extract(year from aplicada_em)=%s LIMIT 1', (ano,)))
    return bool(db.um(b, "SELECT 1 x FROM pca WHERE ano=%s AND (pncp_publicado IS NOT NULL OR documento<>'')", (ano,)))


# ---------------- PNTP ----------------
def pntp(b, h=None):
    h = h or hoje()
    R = {}
    # 8.6: plano de contratações anual
    ps = planos(b); dec = declaracoes(b, 'pca')
    atual = next((x for x in ps if x['ano'] == h.year), None)
    if atual:
        t = f"PCA de {h.year} " + ('publicado no PNCP' + (f" em {atual['pncp_publicado']:%d/%m/%Y}" if atual['pncp_publicado'] else '') if atual['pncp_publicado'] else 'publicado no portal')
    elif ps:
        t = f"sem o PCA de {h.year}; o último é o de {ps[0]['ano']}" + (' (PNCP)' if ps[0]['pncp_publicado'] else '')
    else:
        t = 'nenhum PCA no PNCP nem anexado no painel'
    if not atual and str(h.year) in dec:
        t += f'; declaração de não elaboração de {h.year} publicada'
    R['8.6'] = dict(itens=dict(disponibilidade=bool(ps), atualidade=bool(atual), serie=True, gravacao=True, filtro=True),
                    det=f'Plano de contratações anual: {t}.', link='/transparencia/plano-de-contratacoes', em_dia=bool(atual),
                    motivos={'disponibilidade': t, 'atualidade': f'PCA de {h.year}' + (' publicado' if atual else ' não encontrado'),
                             'serie': '', 'gravacao': '', 'filtro': ''})
    # 8.7: sancionados
    dec = declaracoes(b, 'sancoes')
    xs = sancoes(b, h.year)
    rec = conferido(b, 'sancoes')
    em_dia = bool(rec) and rec >= h - timedelta(days=JANELA)
    falta = [a for a in range(h.year - 3, h.year) if str(a) not in dec and not tem_no_ano(b, 'sancoes', a)]
    if xs:
        disp, t = True, f'{len(xs)} sanção(ões) aplicada(s) em {h.year}'
    elif str(h.year) in dec:
        disp, t = True, f'declaração de inexistência de sanções em {h.year}'
    else:
        disp, t = False, f'nenhuma sanção cadastrada em {h.year} e sem declaração de inexistência (Painel → Plano de contratações e sanções)'
    R['8.7'] = dict(itens=dict(disponibilidade=disp, atualidade=disp and em_dia, serie=not falta, gravacao=True, filtro=True),
                    det=f'Licitantes e contratados sancionados: {t}.', link='/transparencia/sancoes', em_dia=em_dia,
                    motivos={'disponibilidade': t,
                             'atualidade': (f'lista conferida ou alterada em {rec:%d/%m/%Y} (até {JANELA} dias)' if em_dia else
                                            f'última conferência em {rec:%d/%m/%Y}: confira a lista a cada mês (botão “A lista está em dia”)' if rec else
                                            'a lista nunca foi conferida: use o botão “A lista está em dia” no painel'),
                             'serie': 'anos anteriores com cadastro ou declaração' if not falta else f"faltam {', '.join(map(str, falta))} (cadastro ou declaração de inexistência)",
                             'gravacao': 'CSV na página', 'filtro': 'filtro de ano'})
    return R
