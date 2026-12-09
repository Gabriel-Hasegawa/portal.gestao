"""Portal — Renúncia de receitas (09/12/2026, PNTP 16.1 a 16.4; Prefeitura).

/transparencia/renuncia-de-receitas?ano=AAAA   desonerações com a fundamentação legal, previsto e realizado por tributo e
                                               espécie, beneficiários e projetos de incentivo à cultura e ao esporte; ano
                                               sem nada: a declaração de inexistência do órgão. ?formato=csv&parte=...
"""
import csv, io
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from . import renuncias as RN
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
PARTES = ('desoneracoes', 'beneficiarios', 'incentivos')


def _csv(linhas, cab, nome):
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(cab)
    for l in linhas:
        w.writerow(['' if v is None else v for v in l])
    return Response('\ufeff' + buf.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{nome}.csv"'})


@r.get('/transparencia/renuncia-de-receitas')
def pagina(request: Request, formato: str = '', parte: str = ''):
    ctx = ctx_orgao(request); o = ctx['orgao']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    b = o['banco']
    anos = RN.anos(b)
    a = request.query_params.get('ano', '')
    ano = int(a) if a.isdigit() and int(a) in anos else anos[0]
    des, inc = RN.desoneracoes(b, ano), RN.incentivos(b, ano)
    dec = {k: RN.declaracoes(b, k).get(str(ano)) for k in RN.LISTAS}
    if formato == 'csv':
        p = parte if parte in PARTES else 'desoneracoes'
        nome = f"{o['slug']}-renuncia-{p}-{ano}"
        if p == 'desoneracoes':
            ls = [[x['ano'], x['tributo'], x['especie'], x['beneficio'], x['norma'], x['previsto'], x['realizado'], len(x['beneficiarios'])] for x in des]
            if not ls and dec['desoneracoes']:
                ls = [[ano, '', '', 'declaracao_de_inexistencia', '', 0, 0, 0]]
            return _csv(ls, ['ano', 'tributo', 'especie', 'beneficio', 'fundamentacao_legal', 'previsto', 'realizado', 'beneficiarios'], nome)
        if p == 'beneficiarios':
            return _csv([[x['ano'], x['beneficio'], y['nome'], y['doc'], y['valor']] for x in des for y in x['beneficiarios']], ['ano', 'beneficio', 'beneficiario', 'cnpj_cpf', 'valor'], nome)
        ls = [[x['ano'], x['area'], x['projeto'], x['beneficiario'], x['doc'], x['valor_aprovado'], x['aprovado_em'], x['norma']] for x in inc]
        if not ls and dec['incentivos']:
            ls = [[ano, '', 'declaracao_de_inexistencia', '', '', 0, '', '']]
        return _csv(ls, ['ano', 'area', 'projeto', 'beneficiario', 'cnpj_cpf', 'valor_aprovado', 'aprovado_em', 'norma'], nome)
    nome_o = ctx['ident'].get('nome') if ctx.get('ident') else o['nome']
    textos = {k: RN.texto_declaracao(nome_o or o['nome'], k, ano, d) for k, d in dec.items() if d}
    return templates.TemplateResponse(request, 'portal/renuncias.html', dict(ctx, anos=anos, ano=ano, des=des, inc=inc, especies=RN.por_especie(des), dec=dec, textos=textos,
        RN=RN, legal_txt='LRF (LC 101/2000), arts. 4º, § 2º, V, 5º, II, e 14; LAI (Lei 12.527/2011), art. 8º; PNTP 2026, critérios 16.1 a 16.4.'))
