"""Portal: métricas da Transparência com série histórica (07/12/2026).

/transparencia/metricas                 painel com os números do ano e a comparação com o anterior
/transparencia/metricas/<métrica>       série anual, mês a mês contra o ano anterior, recortes e revisões
/transparencia/metricas[.csv|.json], /transparencia/metricas/<métrica>[.csv|.json], /dados/serie-historica.json
Faz parte da transparência obrigatória: não depende do módulo opcional "Painel de indicadores"."""
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response, JSONResponse
from . import config, serie_historica as SH
from .web import templates, ctx_orgao
from .transparencia import NOMES_MES

r = APIRouter(prefix='/_p')
LEGAL = ('LAI (Lei 12.527/2011), art. 8º, § 1º, II a IV, e § 3º, II e VI; LRF (LC 101/2000), arts. 48 e 48-A; '
         'Lei 14.133/2021, art. 174; PNTP 2026.')
NOTA_SERIE = ('Cada número é apurado das bases da transparência e guardado mês a mês. Mês encerrado há mais de 60 dias e ano encerrado '
              'depois de 30 de abril do ano seguinte ficam fechados: se o sistema de origem mudar um valor depois disso, a correção só '
              'entra com decisão registrada do órgão, e aparece nesta página.')

def _ano(q, anos, hoje):
    try:
        a = int(q.get('ano') or 0)
    except ValueError:
        a = 0
    return a if a in anos else (anos[0] if anos else hoje.year)

def _limite(m, o):
    return m['limite'].get(o['tipo'])

@r.get('/transparencia/metricas.csv')
def todas_csv(request: Request):
    o = request.state.orgao
    regs = SH.registros(o, ano=_int(request.query_params.get('ano')))
    return Response(SH.csv_texto(regs), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{o["slug"]}-serie-historica.csv"', 'Cache-Control': 'public, max-age=300'})

def _json(o, regs, titulo):
    return JSONResponse({'titulo': titulo, 'orgao': o['nome'], 'base_legal': LEGAL, 'nota': NOTA_SERIE,
                         'metricas': {k: {'titulo': m['titulo'], 'descricao': m['desc'], 'unidade': {'moeda': 'R$', 'pct': '%', 'qtd': 'quantidade'}[m['fmt']],
                                          'ano_e': {'soma': 'soma dos meses', 'estoque': 'último mês', 'ano': 'apurado só no ano'}[m['anual']],
                                          'base_legal': m['legal'], 'recorte': m['recorte']} for k, m in SH.do_orgao(o).items() if any(x['metrica'] == k for x in regs)},
                         'campos': {'mes': '0 = o ano todo', 'recorte': 'vazio = total', 'parcial': 'período em andamento', 'fechado': 'período encerrado (só muda por revisão registrada)'},
                         'total_registros': len(regs), 'registros': regs},
                        headers={'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=300'})

def _int(v):
    try:
        return int(v) if v else None
    except ValueError:
        return None

@r.get('/transparencia/metricas.json')
def todas_json(request: Request):
    o = request.state.orgao
    return _json(o, SH.registros(o, ano=_int(request.query_params.get('ano'))), 'Métricas da transparência — série histórica')

@r.get('/dados/serie-historica.json')
def api(request: Request):
    return todas_json(request)

@r.get('/transparencia/metricas')
def painel(request: Request):
    ctx = ctx_orgao(request); o = ctx['orgao']; b = o['banco']
    hoje = config.hoje()
    anos = SH.anos_da_serie(b)
    ano = _ano(request.query_params, anos, hoje)
    mes = _int(request.query_params.get('mes'))
    mes = mes if mes and 1 <= mes <= 12 else None
    mets = SH.do_orgao(o)
    grupos = []
    for g, nome in SH.GRUPOS:
        itens = []
        for k, m in mets.items():
            if m['grupo'] != g:
                continue
            c = SH.comparacao_mes(b, m, ano, mes) if mes else SH.comparacao(b, m, ano, hoje)
            itens.append(dict(m=m, c=c, valor=SH.fmt(m, c['valor']) if c else None, ant=SH.fmt(m, c['ant']) if c and c['ant'] is not None else None,
                              var=SH.fmt_var(c['var']) if c else '', limite=_limite(m, o)))
        if itens:
            grupos.append((g, nome, itens))
    # visão geral: receita x despesa por ano (duas séries, mesma unidade)
    rec = {x['ano']: x for x in SH.linhas(b, 'receita_arrecadada', mes=0)}
    desp = {x['ano']: x for x in SH.linhas(b, 'despesa_empenhada', mes=0)}
    visao = [dict(ano=a, rec=rec.get(a), desp=desp.get(a)) for a in sorted(set(rec) | set(desp))]
    from .db import cfg
    st = cfg(b, 'serie_historica', {}) or {}
    return templates.TemplateResponse(request, 'portal/metricas.html', dict(ctx, anos=anos, ano=ano, mes=mes, nomes_mes=NOMES_MES, grupos=grupos, visao=visao, fmt=SH.fmt,
        grafico_visao=_grafico_visao(visao), st=st, nota_serie=NOTA_SERIE, legal_txt=LEGAL, parcial=ano == hoje.year))

def _grafico_visao(visao):
    """Receita arrecadada e despesa empenhada lado a lado, por ano (reaproveita o gráfico mensal com os anos no eixo)."""
    if not any(v['rec'] for v in visao):
        return None
    from markupsafe import Markup
    m = SH.METRICAS['receita_arrecadada']
    W, H, ml, mr, mt, mb = 640, 290, 12, 12, 40, 44
    vals = [float(x['valor']) for v in visao for x in (v['rec'], v['desp']) if x and x['valor'] is not None]
    hi = max(vals + [1]) * 1.15
    y = lambda v: mt + (hi - v) / hi * (H - mt - mb)
    passo = (W - ml - mr) / max(len(visao), 1)
    lb = min(26, (passo - 10) / 2)
    desc = '; '.join(f"{v['ano']}: receita {SH.fmt(m, v['rec']['valor']) if v['rec'] else 'sem dado'}, despesa {SH.fmt(m, v['desp']['valor']) if v['desp'] else 'sem dado'}" for v in visao)
    p = [f'<svg class="grafico" viewBox="0 0 {W} {H}" role="img" aria-labelledby="gv-t gv-d" xmlns="http://www.w3.org/2000/svg">',
         f'<title id="gv-t">Receita arrecadada e despesa empenhada por ano</title><desc id="gv-d">{SH._e(desc)}</desc>',
         f'<rect x="{ml}" y="8" width="12" height="12" rx="2" fill="{SH.COR_A}"/><text x="{ml + 18}" y="18" font-size="13" fill="{SH.COR_TXT}">Receita arrecadada</text>',
         f'<rect x="{ml + 160}" y="8" width="12" height="12" rx="2" fill="{SH.COR_B}"/><text x="{ml + 178}" y="18" font-size="13" fill="{SH.COR_TXT}">Despesa empenhada</text>']
    base = H - mb
    for i, v in enumerate(visao):
        cx = ml + passo * i + passo / 2
        for x, cor, dx, nome in ((v['rec'], SH.COR_A, -lb / 2 - 1, 'receita'), (v['desp'], SH.COR_B, lb / 2 + 1, 'despesa')):
            if not x or x['valor'] is None or float(x['valor']) <= 0:
                continue
            yy = y(float(x['valor'])); xx = cx + dx - lb / 2; rr = min(4, lb / 2, base - yy)
            d = f'M{xx:.1f},{base} V{yy + rr:.1f} Q{xx:.1f},{yy:.1f} {xx + rr:.1f},{yy:.1f} H{xx + lb - rr:.1f} Q{xx + lb:.1f},{yy:.1f} {xx + lb:.1f},{yy + rr:.1f} V{base} Z'
            p.append(f'<g class="marca"><title>{v["ano"]} — {nome}: {SH._e(SH.fmt(m, x["valor"]))}{" (parcial)" if x["parcial"] else ""}</title>'
                     f'<path d="{d}" fill="{cor}"{" fill-opacity=\".55\"" if x["parcial"] else ""}/></g>')
        p.append(f'<text x="{cx:.1f}" y="{base + 18}" text-anchor="middle" font-size="13" fill="{SH.COR_TXT}">{v["ano"]}</text>')
        if (v['rec'] or {}).get('parcial'):
            p.append(f'<text x="{cx:.1f}" y="{base + 33}" text-anchor="middle" font-size="11" fill="{SH.COR_EIXO}">parcial</text>')
    p.append(f'<line x1="{ml}" y1="{base}" x2="{W - mr}" y2="{base}" stroke="{SH.COR_EIXO}" stroke-width="1"/></svg>')
    return Markup(''.join(p))

def _metrica(request, chave):
    o = request.state.orgao
    m = SH.do_orgao(o).get(chave)
    if not m:
        raise HTTPException(404, 'Métrica não disponível neste portal.')
    return o, m

@r.get('/transparencia/metricas/{chave}.csv')
def metrica_csv(request: Request, chave: str):
    o, m = _metrica(request, chave)
    return Response(SH.csv_texto(SH.registros(o, metrica=chave)), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{o["slug"]}-{chave}.csv"', 'Cache-Control': 'public, max-age=300'})

@r.get('/transparencia/metricas/{chave}.json')
def metrica_json(request: Request, chave: str):
    o, m = _metrica(request, chave)
    return _json(o, SH.registros(o, metrica=chave), m['titulo'])

@r.get('/transparencia/metricas/{chave}')
def metrica(request: Request, chave: str):
    ctx = ctx_orgao(request); o, m = _metrica(request, chave); b = o['banco']
    hoje = config.hoje()
    anual = SH.linhas(b, chave, mes=0)
    anos = sorted({x['ano'] for x in SH.linhas(b, chave, recorte=None)}, reverse=True)
    ano = _ano(request.query_params, anos, hoje)
    mensal = SH.linhas(b, chave, ano) if m['anual'] != 'ano' else []
    mensal_ant = SH.linhas(b, chave, ano - 1) if m['anual'] != 'ano' else []
    mensal = [x for x in mensal if x['mes']]
    mensal_ant = [x for x in mensal_ant if x['mes']]
    recortes = [x for x in SH.linhas(b, chave, ano, mes=0, recorte=None) if x['recorte']] if m['recorte'] else []
    total_ano = next((x for x in anual if x['ano'] == ano), None)
    lim = _limite(m, o)
    from .transparencia import bases_do
    base_ok = m['base'] if m['base'] in bases_do(o) else ''
    return templates.TemplateResponse(request, 'portal/metrica.html', dict(ctx, met=m, chave=chave, anos=anos, ano=ano, anual=anual, mensal=mensal, mensal_ant=mensal_ant,
        recortes=recortes, total_ano=total_ano, comp=SH.comparacao(b, m, ano, hoje), fmt=SH.fmt, fmt_var=SH.fmt_var, mes_nome=SH.MES_CURTO, limite=lim,
        g_anual=SH.grafico_anual(m, anual, limite=lim), g_mensal=SH.grafico_mensal(m, ano, mensal, mensal_ant, limite=lim) if mensal else None,
        revisoes=SH.revisoes_aceitas(b, chave), base_ok=base_ok, nota_serie=NOTA_SERIE, legal_txt=m['legal'],
        por_mes={x['mes']: x for x in mensal}, por_mes_ant={x['mes']: x for x in mensal_ant}))
