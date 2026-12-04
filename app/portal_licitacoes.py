"""Portal — página de cada licitação (04/12/2026): dados do processo e os documentos de cada fase (cadastro no painel),
ou o link para o PNCP / sistema de compras. Só mostra processos das fontes que o órgão publica."""
from fastapi import APIRouter, Request, HTTPException
from . import db, licitacoes as L, legis_arquivos as LA
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')

@r.get('/licitacao/{lid}')
def licitacao(request: Request, lid: int):
    ctx = ctx_orgao(request); o = ctx['orgao']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    b = o['banco']
    w, p = L.onde(b)
    x = db.um(b, f"SELECT *, {L.ABERTA_SQL} aberta, {L.ANO_SQL} ano_proc FROM licitacoes WHERE id=%s" + (f' AND {w}' if w else ''), [lid] + p)
    if not x:
        raise HTTPException(404, 'Licitação não encontrada.')
    return templates.TemplateResponse(request, 'portal/licitacao.html', dict(ctx, x=x, anexos=L.anexos(b, lid), local=LA.local, ext=LA.ext_de, tam=LA.tamanho_txt,
        fonte_nome={'manual': 'Cadastro da Prefeitura', 'pncp': 'Portal Nacional de Contratações Públicas (PNCP)'}.get(x['fonte'], 'Sistema de compras da Prefeitura'),
        legal_txt='Lei 14.133/2021, arts. 54, 94 e 174; LAI (Lei 12.527/2011), art. 8º, § 1º, IV.'))
