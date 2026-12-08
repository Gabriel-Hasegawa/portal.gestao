"""Portal — Planejamento e LRF (08/12/2026, PNTP 11.5, 11.6, 11.8 a 11.10).

/transparencia/planejamento                 PPA, LDO e LOA com o período, o ato legal, as alterações e os anexos
/transparencia/relatorios-fiscais           RREO e RGF lidos do Siconfi: escolha de relatório, ano, período e anexo; o anexo
                                            em tabela, em CSV, e o relatório completo (PDF) quando o órgão juntou
(O CSV e o JSON da base inteira continuam em /transparencia/relatorios-fiscais.csv|.json.)"""
import csv, io
from datetime import date
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from . import db, planejamento as PL
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')

def num_br(v):
    if v is None:
        return '—'
    s = f'{float(v):,.2f}'
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')

@r.get('/transparencia/planejamento')
def planejamento(request: Request):
    ctx = ctx_orgao(request); o = ctx['orgao']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    b, ano = o['banco'], date.today().year
    grupos = {t: PL.listar(b, t) for t in PL.TIPOS}
    vig = {t: (PL.vigente(b, t, ano) or {}).get('id') for t in PL.TIPOS}
    return templates.TemplateResponse(request, 'portal/planejamento.html', dict(ctx, P=PL, grupos=grupos, vig=vig, ano=ano,
        legal_txt='Constituição, art. 165; LRF (LC 101/2000), art. 48; LAI (Lei 12.527/2011), art. 8º.'))

def _escolha(request, o):
    b = o['banco']
    q = request.query_params
    dems = ['RREO', 'RGF'] if o['tipo'] == 'executivo' else ['RGF']
    dem = q.get('relatorio', '').upper()
    dem = dem if dem in dems else dems[0]
    pers = PL.periodos(b, dem)
    com = [p for p in pers if p['anexos']]
    anos = sorted({p['ano'] for p in com}, reverse=True)
    try:
        ano = int(q.get('ano') or 0)
    except ValueError:
        ano = 0
    ano = ano if ano in anos else (anos[0] if anos else None)
    pers_ano = [p for p in com if p['ano'] == ano]
    try:
        per = int(q.get('periodo') or 0)
    except ValueError:
        per = 0
    per = per if any(p['periodo'] == per for p in pers_ano) else (pers_ano[0]['periodo'] if pers_ano else None)
    anexos = PL.anexos_do(b, dem, ano, per) if per else []
    anexo = q.get('anexo', '')
    anexo = anexo if anexo in anexos else (anexos[0] if anexos else '')
    return dict(dems=dems, dem=dem, pers=pers, anos=anos, ano=ano, pers_ano=pers_ano, per=per, anexos=anexos, anexo=anexo)

@r.get('/transparencia/relatorios-fiscais')
def relatorios(request: Request):
    ctx = ctx_orgao(request); o = ctx['orgao']
    e = _escolha(request, o)
    cols, linhas = PL.demonstrativo(o['banco'], e['dem'], e['ano'], e['per'], e['anexo']) if e['anexo'] else ([], [])
    pdc = next((p['periodicidade'] for p in e['pers_ano'] if p['periodo'] == e['per']), '')
    pdfs = next((p['pdfs'] for p in e['pers'] if p['ano'] == e['ano'] and p['periodo'] == e['per']), [])
    lido_em = db.um(o['banco'], 'SELECT max(coletado_em) t FROM relatorios_fiscais')['t']
    return templates.TemplateResponse(request, 'portal/relatorios_fiscais.html', dict(ctx, P=PL, cols=cols, linhas=linhas, pdc=pdc, pdfs=pdfs, num=num_br, lido_em=lido_em,
        legal_txt='LRF (LC 101/2000), arts. 48, 52 a 55 e 63; Constituição, art. 165, § 3º.', **e))

@r.get('/transparencia/relatorios-fiscais/anexo.csv')
def anexo_csv(request: Request):
    o = request.state.orgao
    e = _escolha(request, o)
    if not e['anexo']:
        raise HTTPException(404)
    cols, linhas = PL.demonstrativo(o['banco'], e['dem'], e['ano'], e['per'], e['anexo'])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['conta'] + cols)
    for conta, v in linhas:
        w.writerow([conta] + ['' if v.get(c) is None else float(v[c]) for c in cols])
    nome = f"{o['slug']}-{e['dem'].lower()}-{e['ano']}-{e['per']}-{e['anexo'].lower().replace(' ', '')}.csv"
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{nome}"', 'Cache-Control': 'public, max-age=300'})
