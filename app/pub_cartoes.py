"""Cartões do bloco "Publicações oficiais" da página inicial (09/12/2026).

O órgão escolhe em Painel → Página inicial quais cartões aparecem e em que ordem, até 4. Sem escolha gravada, vale o
padrão do tipo de órgão: na Prefeitura, Concursos e seleções no lugar de Comunicados; na Câmara, Comunicados."""
from fastapi import APIRouter, Request
from . import db
from .web import ler_form, ir, exige, auditar

CARTOES = {'comunicados': 'Comunicados', 'concursos': 'Concursos e seleções', 'contas': 'Contas públicas',
           'licitacoes': 'Licitações', 'legislacao': 'Legislação', 'proposicoes': 'Proposições'}
SO_CAMARA = {'proposicoes'}  # 11/12/2026: projetos, requerimentos, moções... (módulo legislativo)
MAXIMO = 4
PADRAO = {'executivo': ['concursos', 'contas', 'licitacoes', 'legislacao'],
          'legislativo': ['comunicados', 'contas', 'licitacoes', 'legislacao']}


def padrao(o):
    return list(PADRAO.get(o['tipo'], PADRAO['legislativo']))


def cartoes_do(o):
    """Cartões que este órgão pode escolher (Proposições só na Câmara)."""
    return {k: v for k, v in CARTOES.items() if o['tipo'] == 'legislativo' or k not in SO_CAMARA}


def escolhidos(o):
    v = db.cfg(o['banco'], 'home_publicacoes', None)
    pode = cartoes_do(o)
    ok = [k for k in (v or []) if k in pode]
    ok = list(dict.fromkeys(ok))[:MAXIMO]
    return ok or padrao(o)


r = APIRouter(prefix='/_a')


@r.post('/pagina-inicial/publicacoes')
async def salvar(request: Request):
    exige(request, 'config'); f = await ler_form(request); o = request.state.orgao
    if f.get('padrao'):
        db.set_cfg(o['banco'], 'home_publicacoes', None)
        auditar(request, 'Página inicial: cartões de Publicações oficiais voltaram ao padrão')
        return ir('/admin/pagina-inicial#publicacoes', 'Cartões de Publicações oficiais de volta ao padrão.', request)
    sel = [f.get(f'pos_{i}') for i in range(1, MAXIMO + 1)]
    pode = cartoes_do(o)
    sel = [k for k in sel if k in pode]
    if not sel:
        return ir('/admin/pagina-inicial#publicacoes', 'Escolha pelo menos um cartão.', request)
    if len(set(sel)) != len(sel):
        return ir('/admin/pagina-inicial#publicacoes', 'O mesmo cartão foi escolhido em duas posições.', request)
    db.set_cfg(o['banco'], 'home_publicacoes', sel)
    auditar(request, 'Página inicial: cartões de Publicações oficiais: ' + ', '.join(CARTOES[k] for k in sel))
    return ir('/admin/pagina-inicial#publicacoes', 'Cartões de Publicações oficiais salvos.', request)
