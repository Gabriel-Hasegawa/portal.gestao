"""Portal — página de cada licitação (04/12/2026): dados do processo e os documentos de cada fase (cadastro no painel),
ou o link para o PNCP / sistema de compras. Só mostra processos das fontes que o órgão publica."""
from fastapi import APIRouter, Request, HTTPException
from . import db, licitacoes as L, legis_arquivos as LA
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
# 07/12/2026: origem da informação em termos claros (portal próprio, PNCP ou empresa terceirizada)
FONTES_CONTRATO = {'manual': 'Prefeitura (cadastro no portal)', 'pncp': 'PNCP (Portal Nacional de Contratações Públicas)',
                   'fiorilli': 'Fiorilli (empresa terceirizada)', 'govbr': 'GOVBR (empresa terceirizada)'}

def _link_doc(ctx, x):
    """Link dos documentos: o da fonte; sem ele, o portal de transparência da contratada (Sistemas de terceiros)."""
    ext_t = (ctx.get('externos') or {}).get('transparencia') or {}
    return x.get('link') or (ext_t.get('url') if x['fonte'] != 'manual' else '')


def _pncp_docs(b, lid, d):
    """11/12/2026: documentos do PNCP da contratação, das atas e dos contratos/empenhos (para o painel)."""
    if not d:
        return []
    out = [dict(grupo=a['tipo'], titulo=a['titulo'] or a['tipo'], url=a['url'], data=a['data'].strftime('%d/%m/%Y') if a['data'] else '')
           for a in L.anexos(b, lid) if a.get('origem') == 'pncp']
    for a in d.get('atas', []):
        out += [dict(grupo=f"Ata nº {a['numero']}", titulo=x['titulo'], url=x['url'], data=x['data']) for x in a.get('docs') or []]
    for c in d.get('contratos', []):
        out += [dict(grupo=f"{c['tipo']} nº {c['numero']}", titulo=x['titulo'], url=x['url'], data=x['data']) for x in c.get('docs') or []]
    return out

@r.get('/licitacao/{lid}')
def licitacao(request: Request, lid: int):
    ctx = ctx_orgao(request); o = ctx['orgao']
    b = o['banco']
    w, p = L.onde(b)
    x = db.um(b, f"SELECT *, {L.ABERTA_SQL} aberta, {L.ANO_SQL} ano_proc FROM licitacoes WHERE id=%s" + (f' AND {w}' if w else ''), [lid] + p)
    if not x:
        raise HTTPException(404, 'Licitação não encontrada.')
    # 07/12/2026: edital/documentos — o link da fonte; sem ele, o portal de transparência da contratada (Sistemas externos)
    link_doc = _link_doc(ctx, x)
    # 11/12/2026: linha do tempo das movimentações (portal e PNCP) e o vínculo com a contratação no PNCP
    return templates.TemplateResponse(request, 'portal/licitacao.html', dict(ctx, x=x, link_doc=link_doc, link_externo=not x.get('link'), anexos=L.anexos(b, lid), local=LA.local, ext=LA.ext_de, tam=LA.tamanho_txt,
        eventos=L.eventos(b, lid), pncp=L.pncp_dados(x), pncp_docs=_pncp_docs(b, lid, L.pncp_dados(x)), pncp_link=L.pncp_link(x.get('pncp_id')) or (x['link'] if x['fonte'] == 'pncp' else ''),
        fonte_nome=FONTES_CONTRATO.get(x['fonte'], 'Empresa terceirizada (sistema da Prefeitura)'),
        legal_txt='Lei 14.133/2021, arts. 54, 94 e 174; LAI (Lei 12.527/2011), art. 8º, § 1º, IV.'))



@r.get('/contrato/{cid}')
def contrato(request: Request, cid: int):
    """Página de cada contrato (04/12/2026): dados, vigência e documentos (cadastro no painel) ou o link da fonte."""
    ctx = ctx_orgao(request); o = ctx['orgao']
    b = o['banco']
    w, p = L.onde(b, chave=L.CHAVE_CONTRATOS)
    x = db.um(b, f"SELECT *, {L.VIGENTE_SQL} vigente FROM contratos WHERE id=%s" + (f' AND {w}' if w else ''), [cid] + p)
    if not x:
        raise HTTPException(404, 'Contrato não encontrado.')
    return templates.TemplateResponse(request, 'portal/contrato.html', dict(ctx, x=x, link_doc=_link_doc(ctx, x), link_externo=not x.get('link'), anexos=L.anexos(b, cid, 'contrato'), local=LA.local, ext=LA.ext_de, tam=LA.tamanho_txt,
        fonte_nome=FONTES_CONTRATO.get(x['fonte'], 'Sistema da Prefeitura'), legal_txt='Lei 14.133/2021, arts. 94 e 174; LAI (Lei 12.527/2011), art. 8º, § 1º, IV.'))
