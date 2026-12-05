"""Painel — Métricas de acesso do portal (05/12/2026): visualizações, visitantes, seções e páginas mais vistas (app/metricas.py)."""
import csv, io
from fastapi import APIRouter, Request
from fastapi.responses import Response
from . import metricas as M
from .web import exige
from .admin import T

r = APIRouter(prefix='/_a')


@r.get('/metricas')
def metricas(request: Request, periodo: str = '30', secao: str = '', formato: str = ''):
    u = exige(request, 'config'); b = request.state.orgao['banco']
    periodo = periodo if periodo in M.PERIODOS else '30'
    rel = M.relatorio(b, M.PERIODOS[periodo][1], secao[:60])
    if formato == 'csv':
        s = io.StringIO(); w = csv.writer(s, delimiter=';')
        w.writerow(['Período', f"{rel['ini'].strftime('%d/%m/%Y')} a {rel['fim'].strftime('%d/%m/%Y')}"])
        w.writerow(['Visualizações', rel['total']]); w.writerow(['Visitantes (estimado)', rel['visitantes']]); w.writerow([])
        w.writerow(['Mês' if rel['mensal'] else 'Dia', 'Visualizações', 'Visitantes'])
        for x in rel['serie']:
            w.writerow([x['rotulo'], x['n'], x['v']])
        w.writerow([]); w.writerow(['Seção', 'Visualizações', 'Páginas'])
        for x in rel['secoes']:
            w.writerow([x['secao'], x['n'], x['paginas']])
        w.writerow([]); w.writerow(['Página', 'Título', 'Seção', 'Visualizações'])
        for x in rel['paginas']:
            w.writerow([x['caminho'], x['titulo'], x['secao'], x['n']])
        return Response('\ufeff' + s.getvalue(), media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="metricas-{periodo}-dias.csv"'})
    return T('metricas', request, u, rel=rel, periodo=periodo, periodos=M.PERIODOS, secao=secao[:60])
