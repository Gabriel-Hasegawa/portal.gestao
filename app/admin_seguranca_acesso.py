"""Painel — endereço de entrada do painel (17/12/2026; ver app/porta_admin.py)."""
from fastapi import APIRouter, Request
from . import porta_admin as PA
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')


@r.get('/seguranca-acesso')
def tela(request: Request):
    u = exige(request, 'config')
    o = request.state.orgao
    return T('seguranca_acesso', request, u, sit=PA.situacao(o), dominio=o.get('dominio') or '')


@r.post('/seguranca-acesso')
async def salvar(request: Request):
    u = exige(request, 'config')
    f = await ler_form(request)
    t, t2 = (f.get('token') or '').strip(), (f.get('token2') or '').strip()
    erro = PA.validar(t, request.app)
    if not erro and t != t2:
        erro = 'Os dois campos não conferem.'
    if not erro and f.get('confirmo') != '1':
        erro = 'Marque a confirmação.'
    if erro:
        return ir('/admin/seguranca-acesso', f'Não salvo: {erro}', request)
    PA.salvar(request.state.orgao, t, u['nome'])
    request.session['porta'] = request.state.orgao['slug']
    auditar(request, 'Segurança: endereço de entrada do painel trocado')
    return ir('/admin/seguranca-acesso', 'Endereço de entrada trocado. Guarde-o com a equipe: ele não aparece mais em lugar nenhum.', request)
