"""Portal — página de cada licitação (04/12/2026): dados do processo e os documentos de cada fase (cadastro no painel),
ou o link para o PNCP / sistema de compras. Só mostra processos das fontes que o órgão publica."""
from fastapi import APIRouter, Request, HTTPException
from . import db, licitacoes as L, legis_arquivos as LA
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
# 07/12/2026: origem da informação em termos claros (portal próprio, PNCP ou empresa terceirizada)
FONTES_CONTRATO = {'manual': 'Portal próprio (cadastro da Prefeitura)', 'pncp': 'PNCP (Portal Nacional de Contratações Públicas)',
                   'fiorilli': 'Empresa terceirizada (sistema Fiorilli)', 'govbr': 'Empresa terceirizada (GOVBR)'}

def _link_doc(ctx, x):
    """Link dos documentos: o da fonte; sem ele, o portal de transparência da contratada (Sistemas de terceiros)."""
    ext_t = (ctx.get('externos') or {}).get('transparencia') or {}
    return x.get('link') or (ext_t.get('url') if x['fonte'] != 'manual' else '')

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
    # 07/12/2026: edital/documentos — o link da fonte; sem ele, o portal de transparência da contratada (Sistemas externos)
    link_doc = _link_doc(ctx, x)
    return templates.TemplateResponse(request, 'portal/licitacao.html', dict(ctx, x=x, link_doc=link_doc, link_externo=not x.get('link'), anexos=L.anexos(b, lid), local=LA.local, ext=LA.ext_de, tam=LA.tamanho_txt,
        fonte_nome=FONTES_CONTRATO.get(x['fonte'], 'Empresa terceirizada (sistema da Prefeitura)'),
        legal_txt='Lei 14.133/2021, arts. 54, 94 e 174; LAI (Lei 12.527/2011), art. 8º, § 1º, IV.'))



@r.get('/contrato/{cid}')
def contrato(request: Request, cid: int):
    """Página de cada contrato (04/12/2026): dados, vigência e documentos (cadastro no painel) ou o link da fonte."""
    ctx = ctx_orgao(request); o = ctx['orgao']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    b = o['banco']
    w, p = L.onde(b, chave=L.CHAVE_CONTRATOS)
    x = db.um(b, f"SELECT *, {L.VIGENTE_SQL} vigente FROM contratos WHERE id=%s" + (f' AND {w}' if w else ''), [cid] + p)
    if not x:
        raise HTTPException(404, 'Contrato não encontrado.')
    return templates.TemplateResponse(request, 'portal/contrato.html', dict(ctx, x=x, link_doc=_link_doc(ctx, x), link_externo=not x.get('link'), anexos=L.anexos(b, cid, 'contrato'), local=LA.local, ext=LA.ext_de, tam=LA.tamanho_txt,
        fonte_nome=FONTES_CONTRATO.get(x['fonte'], 'Sistema da Prefeitura'), legal_txt='Lei 14.133/2021, arts. 94 e 174; LAI (Lei 12.527/2011), art. 8º, § 1º, IV.'))
