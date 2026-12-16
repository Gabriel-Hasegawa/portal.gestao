"""Portal — padrão remuneratório e tabela de valores das diárias (09/12/2026, PNTP 6.3 e 7.2).

/transparencia/padrao-remuneratorio       cargos da folha com a referência salarial, o valor inicial, a carga horária e os
                                          ocupantes, no mês escolhido (Prefeitura; dados do sistema de folha) + CSV
/transparencia/diarias-valores            tabela de valores das diárias vigente no ano escolhido, com a norma que a fixa
(Estagiários e terceirizados são bases da Transparência: transparencia.BASES.)"""
import csv, io
from datetime import date
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from . import db, config, pessoal as PS, diarias as DI
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
MESES = ['', 'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def _escolha(request, o):
    q = request.query_params
    cob = PS.cobertura(o['banco'], 1990)
    try:
        ano, mes = int(q.get('ano') or 0), int(q.get('mes') or 0)
    except ValueError:
        ano, mes = 0, 0
    if ano not in cob:
        ano, mes = PS.ultimo_mes(o['banco'])
    elif mes not in cob[ano]:
        mes = cob[ano][-1]
    return cob, ano, mes


@r.get('/transparencia/padrao-remuneratorio')
def padrao(request: Request):
    ctx = ctx_orgao(request); o = ctx['orgao']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    cob, ano, mes = _escolha(request, o)
    _, _, linhas = PS.padrao(o['banco'], ano, mes) if ano else (None, None, [])
    at = db.um(o['banco'], 'SELECT max(coletado_em) t FROM servidores')['t']
    from . import padrao_leis as PL
    return templates.TemplateResponse(request, 'portal/padrao_remuneratorio.html', dict(ctx, cob=cob, ano=ano, mes=mes, linhas=linhas, meses=MESES, atualizado=at,
        cad=PL.cargos(o['banco']), leis_sal=PL.leis(o['banco']), vinculos=PL.VINCULOS,
        legal_txt='LAI (Lei 12.527/2011), art. 8º; Constituição, art. 39, § 6º; PNTP 2026, critério 6.3.'))


@r.get('/transparencia/padrao-remuneratorio.csv')
def padrao_csv(request: Request):
    o = ctx_orgao(request)['orgao']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    buf = io.StringIO(); w = csv.writer(buf)
    from . import padrao_leis as PL
    if request.query_params.get('fonte') == 'lei':
        w.writerow(['cargo', 'vinculo', 'referencia', 'lei', 'leis_de_alteracao_salarial'])
        ls = '; '.join(f"{l['tipo']} {l['numero']}/{l['ano']}" for l in PL.leis(o['banco']))
        for x in PL.cargos(o['banco']):
            w.writerow([x['cargo'], PL.VINCULOS.get(x['vinculo'], x['vinculo']), x['referencia'], x['ato'], ls])
        return Response('\ufeff' + buf.getvalue(), media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{o["slug"]}-cargos-referencias.csv"'})
    _, ano, mes = _escolha(request, o)
    _, _, linhas = PS.padrao(o['banco'], ano, mes) if ano else (None, None, [])
    w.writerow(['ano', 'mes', 'cargo', 'referencia', 'valor_inicial', 'carga_horaria_semanal', 'vinculos', 'ato_criacao', 'ocupantes'])
    for l in linhas:
        w.writerow([ano, mes, l['cargo'], l['referencia'], '' if l['valor_inicial'] is None else float(l['valor_inicial']), l['carga_horaria'] or '', l['vinculos'] or '', l['atos'] or '', l['ocupantes']])
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{o["slug"]}-padrao-remuneratorio.csv"'})


@r.get('/transparencia/diarias-valores')
def diarias_valores(request: Request):
    ctx = ctx_orgao(request); o = ctx['orgao']
    xs = DI.tabelas(o['banco'])
    hoje = config.hoje()
    anos = sorted({a for x in xs for a in range(x['inicio'].year, (x['fim'] or hoje).year + 1)}, reverse=True)
    try:
        ano = int(request.query_params.get('ano') or 0)
    except ValueError:
        ano = 0
    ano = ano if ano in anos else None
    if ano:
        mostrar = [x for x in xs if DI.cobre_ano([x], ano)]
    else:
        v = DI.vigente_em(xs, hoje)
        mostrar = [v] if v else xs[:1]
    outras = [x for x in xs if x not in mostrar]
    return templates.TemplateResponse(request, 'portal/diarias_valores.html', dict(ctx, mostrar=mostrar, outras=outras, anos=anos, ano=ano, hoje=hoje,
        atualizado=max((x['alterado_em'] for x in xs), default=None), base_diarias='/transparencia/' + ('diarias' if o['tipo'] == 'executivo' else 'diarias-camara'),
        legal_txt='LAI (Lei 12.527/2011), art. 8º; PNTP 2026, critério 7.2.'))
