"""Portal — página de um convênio (08/12/2026, PNTP 5.1 a 5.3): dados, inteiro teor, aditivos e o ato que autoriza. A lista,
os filtros, o CSV e o JSON são a base 'convenios' da Transparência (transparencia.BASES)."""
from fastapi import APIRouter, Request, HTTPException
from . import convenios as CV
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')

@r.get('/convenio/{cid}')
def convenio(request: Request, cid: int):
    ctx = ctx_orgao(request); o = ctx['orgao']
    x = CV.um(o['banco'], cid)
    if not x or not x['publicado']:
        raise HTTPException(404)
    return templates.TemplateResponse(request, 'portal/convenio.html', dict(ctx, x=x, CV=CV,
        legal_txt='LAI (Lei 12.527/2011), art. 8º, § 1º, II; Lei 13.019/2014, arts. 10 e 11; Decreto 11.531/2023.'))
