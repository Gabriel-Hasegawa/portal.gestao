"""Portal do processo legislativo (Fase 5): proposições, sessões, comissões, contas, transmissões e participação.
Só mostra o que foi publicado; dados pessoais de quem participa nunca aparecem."""
import csv, io, re
from pathlib import Path
from urllib.parse import urlencode
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse, Response
from . import config, db, legislativo as L
from .web import templates, ctx_orgao, ler_form, ir

r = APIRouter(prefix='/_p')
DOC_OK = re.compile(r'^[0-9a-f]{32}\.pdf$')

def leg(ctx):
    if ctx['orgao']['tipo'] != 'legislativo':
        raise HTTPException(404, 'Esta seção não está disponível neste portal.')
    return ctx['orgao']['banco']

POR_PAGINA_PROP = 50  # 21/12/2026: páginas de 50 em vez de só as 500 mais recentes

def _proposicoes(b, q, pagina=1):
    """Devolve (itens da página, total, página, páginas). A situação filtra pelo começo, sem diferença de maiúsculas
    ("Aprovad" pega Aprovada e Aprovado)."""
    w, p = [], []
    if q.get('tipo'): w.append('tipo=%s'); p.append(q['tipo'])
    if (q.get('ano') or '').isdigit(): w.append('ano=%s'); p.append(int(q['ano']))
    if q.get('situacao'): w.append('situacao ILIKE %s'); p.append(q['situacao'][:40] + '%')
    if q.get('autor'): w.append('autor ILIKE %s'); p.append('%' + q['autor'][:80] + '%')
    if q.get('q'): w.append("(tipo || ' ' || numero || '/' || ano || ' ' || ementa || ' ' || autor) ILIKE %s"); p.append('%' + q['q'][:120] + '%')
    where = ' WHERE ' + ' AND '.join(w) if w else ''
    total = db.um(b, 'SELECT count(*) n FROM proposicoes' + where, p)['n']
    paginas = max(1, -(-total // POR_PAGINA_PROP))
    pg = min(max(1, pagina), paginas)
    itens = db.todos(b, 'SELECT * FROM proposicoes' + where + ' ORDER BY ano DESC, tipo, numero DESC LIMIT %s OFFSET %s', p + [POR_PAGINA_PROP, (pg - 1) * POR_PAGINA_PROP])
    return itens, total, pg, paginas

def situacoes_prop(b):
    """Situações distintas sem repetir as que só diferem em maiúsculas ("Encaminhada ao presidente/Presidente")."""
    return [x['s'] for x in db.todos(b, "SELECT min(situacao) s FROM proposicoes WHERE situacao NOT IN ('', '-') GROUP BY lower(situacao) ORDER BY 1")]

@r.get('/proposicoes')
def proposicoes(request: Request):
    ctx = ctx_orgao(request); b = leg(ctx)
    q = {k: request.query_params.get(k, '').strip() for k in ('tipo', 'ano', 'situacao', 'autor', 'q')}
    anos = [x['ano'] for x in db.todos(b, 'SELECT DISTINCT ano FROM proposicoes ORDER BY ano DESC')]
    pag = request.query_params.get('pagina', '')
    props, total, pg, paginas = _proposicoes(b, q, int(pag) if pag.isdigit() else 1)
    return templates.TemplateResponse(request, 'portal/proposicoes.html', dict(ctx, notas=db.cfg(b, 'notas_fonte', {}) or {}, props=props, total=total, pagina=pg, paginas=paginas,
        qs=urlencode({k: v for k, v in q.items() if v}), f=q, tipos=L.TIPOS, anos=anos, situacoes=situacoes_prop(b), legal='proposicoes'))

@r.get('/proposicoes/{pid}')
def proposicao(request: Request, pid: int):
    ctx = ctx_orgao(request); b = leg(ctx)
    p = db.um(b, 'SELECT * FROM proposicoes WHERE id=%s', (pid,))
    if not p:
        raise HTTPException(404, 'Proposição não encontrada.')
    votacoes = db.todos(b, """SELECT i.*, s.nome sessao, s.data, s.id sessao_id FROM pauta_itens i JOIN sessoes s ON s.id=i.sessao_id
                              WHERE i.proposicao_id=%s AND s.votacao_publicada AND i.resultado IS NOT NULL ORDER BY s.data""", (pid,))
    for v in votacoes:
        v['votos'] = db.todos(b, 'SELECT vo.voto, ve.nome, ve.id FROM votos vo JOIN vereadores ve ON ve.id=vo.vereador_id WHERE item_id=%s ORDER BY ve.nome', (v['id'],))
        v['cont'] = L.contagem(b, v['id'])
    return templates.TemplateResponse(request, 'portal/proposicao.html', dict(ctx, p=p, rotulo=L.rotulo(p), votos_nome=L.VOTOS, doc_tipos=L.DOC_TIPOS,
        autores=db.todos(b, 'SELECT * FROM proposicao_autores WHERE proposicao_id=%s ORDER BY id', (pid,)),
        tram=db.todos(b, 'SELECT * FROM tramitacao WHERE proposicao_id=%s ORDER BY data, id', (pid,)),
        # 15/12/2026: também os PDFs anexados ao item da pauta desta proposição (pauta publicada), que saíram da lista da sessão
        docs=_sem_marca(db.todos(b, """SELECT * FROM documentos WHERE proposicao_id=%s OR pauta_item_id IN (SELECT i.id FROM pauta_itens i JOIN sessoes s ON s.id=i.sessao_id
                          WHERE i.proposicao_id=%s AND (s.pauta_publicada OR s.votacao_publicada)) ORDER BY id""", (pid, pid))),
        pareceres=db.todos(b, 'SELECT pa.*, c.nome comissao FROM pareceres pa JOIN comissoes c ON c.id=pa.comissao_id WHERE proposicao_id=%s AND publicado ORDER BY data', (pid,)),
        votacoes=votacoes, opinioes=db.todos(b, "SELECT posicao, texto, criado_em FROM opinioes WHERE proposicao_id=%s AND situacao='publicada' ORDER BY id DESC LIMIT 50", (pid,)),
        aberta=p['situacao'] in ('Em tramitação', 'Em comissão', 'Pronta para a pauta'), legal='proposicoes'))

@r.post('/proposicoes/{pid}/opiniao')
async def opiniao(request: Request, pid: int):
    ctx = ctx_orgao(request); b = leg(ctx); f = await ler_form(request)
    if f.get('site'):  # campo-armadilha para robôs
        return ir(f'/proposicoes/{pid}', 'Recebido.', request)
    if f.get('posicao') not in ('favor', 'contra', 'sugestao') or len(f.get('texto', '')) < 10:
        return ir(f'/proposicoes/{pid}#opinar', 'Escolha sua posição e escreva pelo menos 10 caracteres.', request)
    p = db.um(b, 'SELECT situacao FROM proposicoes WHERE id=%s', (pid,))
    if not p:
        raise HTTPException(404)
    if p['situacao'] not in ('Em tramitação', 'Em comissão', 'Pronta para a pauta'):
        return ir(f'/proposicoes/{pid}', 'Esta proposição já foi votada ou arquivada e não recebe mais opiniões.', request)
    db.exe(b, 'INSERT INTO opinioes (proposicao_id, posicao, texto) VALUES (%s,%s,%s)', (pid, f['posicao'], f['texto'][:1500]))
    return ir(f'/proposicoes/{pid}#opinar', 'Obrigado! Sua opinião será publicada depois da moderação, sem dados pessoais.', request)

# ---------- sessões: filtros por ano e tipo, CSV e JSON (21/12/2026, PNTP 20.4, 20.6 e 20.7) ----------
def _f_sessoes(request):
    q = {k: request.query_params.get(k, '').strip()[:40] for k in ('ano', 'tipo')}
    return {k: v for k, v in q.items() if v}

def _sessoes(b, f):
    w, p = [], []
    if (f.get('ano') or '').isdigit(): w.append('extract(year FROM data)=%s'); p.append(int(f['ano']))
    if f.get('tipo'): w.append('tipo=%s'); p.append(f['tipo'])
    return db.todos(b, 'SELECT s.*, (SELECT count(*) FROM pauta_itens i WHERE i.sessao_id=s.id) n FROM sessoes s' + (' WHERE ' + ' AND '.join(w) if w else '') + ' ORDER BY data DESC, id DESC', p)

def _sessao_aberta(b, s, completo=False):
    """Só o que a Câmara publicou: pauta (itens), presença e votos aparecem quando a etapa está publicada."""
    x = {'id': s['id'], 'nome': s['nome'], 'tipo': s['tipo'], 'data': s['data'].isoformat() if s['data'] else None, 'hora': s['hora'], 'situacao': s['situacao'],
         'pauta_publicada': s['pauta_publicada'], 'presenca_publicada': s['presenca_publicada'], 'votacao_publicada': s['votacao_publicada'],
         'ata_publicada': s['ata_publicada'], 'itens_na_pauta': s['n'], 'video': s['video_url'] or '', 'pagina': f"/sessoes/{s['id']}"}
    if not completo:
        return x
    sid = s['id']
    if s['pauta_publicada'] or s['votacao_publicada']:
        itens = db.todos(b, 'SELECT id, ordem, descricao, resultado FROM pauta_itens WHERE sessao_id=%s ORDER BY ordem, id', (sid,))
        for i in itens:
            i['votos'] = [dict(vereador=v['nome'], voto=L.VOTOS.get(v['voto'], v['voto'])) for v in db.todos(b, 'SELECT ve.nome, vo.voto FROM votos vo JOIN vereadores ve ON ve.id=vo.vereador_id WHERE vo.item_id=%s ORDER BY ve.nome', (i['id'],))] if s['votacao_publicada'] else []
            if not s['votacao_publicada']:
                i['resultado'] = None
            i.pop('id')
        x['pauta'] = itens
    if s['presenca_publicada']:
        x['presenca'] = [dict(vereador=p['nome'], situacao=p['situacao']) for p in db.todos(b, 'SELECT ve.nome, p.situacao FROM presencas p JOIN vereadores ve ON ve.id=p.vereador_id WHERE p.sessao_id=%s ORDER BY ve.nome', (sid,))]
    if s['ata_publicada']:
        x['atas'] = [f"/documento/{d['arquivo']}" for d in db.todos(b, "SELECT arquivo FROM documentos WHERE sessao_id=%s AND tipo='ata' ORDER BY id", (sid,))]
    return x

@r.get('/sessoes')
def sessoes(request: Request):
    ctx = ctx_orgao(request); b = leg(ctx)
    f = _f_sessoes(request)
    anos = [int(x['a']) for x in db.todos(b, 'SELECT DISTINCT extract(year FROM data)::int a FROM sessoes ORDER BY 1 DESC')]
    tipos = [x['tipo'] for x in db.todos(b, 'SELECT DISTINCT tipo FROM sessoes ORDER BY 1')]
    return templates.TemplateResponse(request, 'portal/sessoes.html', dict(ctx, sessoes=_sessoes(b, f), f=f, anos=anos, tipos=tipos, qs=urlencode(f), legal='sessoes'))

@r.get('/sessoes.json')
def sessoes_json(request: Request):
    ctx = ctx_orgao(request); b = leg(ctx); f = _f_sessoes(request)
    return JSONResponse({'orgao': ctx['orgao']['nome'], 'filtros': f, 'sessoes': [_sessao_aberta(b, s, True) for s in _sessoes(b, f)]},
                        headers={'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=300'})

@r.get('/sessoes.csv')
def sessoes_csv(request: Request):
    ctx = ctx_orgao(request); b = leg(ctx); f = _f_sessoes(request)
    campos = ['id', 'nome', 'tipo', 'data', 'hora', 'situacao', 'itens_na_pauta', 'pauta_publicada', 'presenca_publicada', 'votacao_publicada', 'ata_publicada', 'video', 'pagina']
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=campos, extrasaction='ignore')
    w.writeheader(); [w.writerow(_sessao_aberta(b, s)) for s in _sessoes(b, f)]
    return Response('\ufeff' + buf.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{ctx["orgao"]["slug"]}-sessoes.csv"'})

@r.get('/sessoes/{sid}')
def sessao(request: Request, sid: int):
    ctx = ctx_orgao(request); b = leg(ctx)
    s = db.um(b, 'SELECT * FROM sessoes WHERE id=%s', (sid,))
    if not s:
        raise HTTPException(404, 'Sessão não encontrada.')
    itens = db.todos(b, 'SELECT i.*, p.tipo, p.numero, p.ano, p.ementa, p.autor, p.situacao FROM pauta_itens i LEFT JOIN proposicoes p ON p.id=i.proposicao_id WHERE sessao_id=%s ORDER BY ordem, id', (sid,)) if s['pauta_publicada'] or s['votacao_publicada'] else []
    for it in itens:
        # 15/12/2026: autoria de cada item, com link para o perfil do vereador
        it['autores'] = db.todos(b, 'SELECT a.nome, a.vereador_id FROM proposicao_autores a WHERE a.proposicao_id=%s ORDER BY a.id', (it['proposicao_id'],)) if it['proposicao_id'] else []
        it['cont'] = L.contagem(b, it['id'])
        it['docs'] = L.docs_item(b, it)
        it['votos'] = db.todos(b, 'SELECT vo.voto, ve.nome, ve.id FROM votos vo JOIN vereadores ve ON ve.id=vo.vereador_id WHERE item_id=%s ORDER BY ve.nome', (it['id'],)) if s['votacao_publicada'] else []
    from . import pautas_antigas as PA
    grupos = PA.grupos_da_pauta(itens)  # 15/12/2026: pauta por grupo (Requerimentos, Indicações…), com a quantidade
    pres = db.todos(b, 'SELECT p.situacao, v.nome, v.id FROM presencas p JOIN vereadores v ON v.id=p.vereador_id WHERE sessao_id=%s ORDER BY v.nome', (sid,)) if s['presenca_publicada'] else []
    t = db.um(b, "SELECT * FROM transmissoes WHERE sessao_id=%s AND video<>'' ORDER BY id DESC LIMIT 1", (sid,))
    return templates.TemplateResponse(request, 'portal/sessao.html', dict(ctx, s=s, itens=itens, grupos=grupos, pres=pres, transm=t, votos_nome=L.VOTOS, resultados=L.RESULTADOS_ITEM,
        eventos=L.eventos(b, sid) if s['linha_publicada'] else [], videos=L.videos(b, sid), plataformas=L.PLATAFORMAS, tipos_ev=L.EVENTOS, situacoes=L.SITUACOES_SESSAO,
        docs=db.todos(b, "SELECT * FROM documentos WHERE sessao_id=%s AND pauta_item_id IS NULL AND (tipo<>'ata' OR %s)", (sid, s['ata_publicada'])),
        tribuna=s['data'] >= config.hoje() and ctx['mods'].get('sess'), legal='sessoes'))

def _sem_marca(docs):
    """Tira da descrição a marca técnica da importação do site antigo ("[site antigo pdf_autografo 84]")."""
    for d in docs:
        d['descricao'] = re.sub(r'\s*\[site antigo [^\]]*\]', '', d.get('descricao') or '')
    return docs

@r.get('/sessoes/{sid}/itens/{iid}')
def pauta_item(request: Request, sid: int, iid: int):
    """15/12/2026: página do item da pauta sem proposição (ofício, documentos diversos…), com os anexos,
    como a página de um requerimento; a lista da sessão não mostra anexos."""
    ctx = ctx_orgao(request); b = leg(ctx)
    s = db.um(b, 'SELECT * FROM sessoes WHERE id=%s', (sid,))
    it = db.um(b, 'SELECT * FROM pauta_itens WHERE id=%s AND sessao_id=%s', (iid, sid)) if s else None
    if not it or not (s['pauta_publicada'] or s['votacao_publicada']):
        raise HTTPException(404, 'Item da pauta não encontrado.')
    if it['proposicao_id']:
        return RedirectResponse(f"/proposicoes/{it['proposicao_id']}", 303)
    votos = db.todos(b, 'SELECT vo.voto, ve.nome, ve.id FROM votos vo JOIN vereadores ve ON ve.id=vo.vereador_id WHERE item_id=%s ORDER BY ve.nome', (iid,)) if s['votacao_publicada'] else []
    return templates.TemplateResponse(request, 'portal/pauta_item.html', dict(ctx, s=s, it=it, docs=_sem_marca(L.docs_item(b, it)), votos=votos,
        votos_nome=L.VOTOS, resultados=L.RESULTADOS_ITEM, legal='sessoes'))

@r.post('/sessoes/{sid}/tribuna')
async def tribuna(request: Request, sid: int):
    ctx = ctx_orgao(request); b = leg(ctx); f = await ler_form(request)
    s = db.um(b, 'SELECT * FROM sessoes WHERE id=%s', (sid,))
    if not s or s['data'] < config.hoje():
        return ir(f'/sessoes/{sid}', 'As inscrições para esta sessão estão encerradas.', request)
    if f.get('site'):
        return ir(f'/sessoes/{sid}', 'Recebido.', request)
    if not (f.get('nome') and f.get('contato') and len(f.get('tema', '')) >= 5 and f.get('aceite')):
        return ir(f'/sessoes/{sid}#tribuna', 'Preencha nome, contato e tema e aceite o uso dos dados.', request)
    db.exe(b, 'INSERT INTO tribuna_inscricoes (sessao_id, nome, contato, tema) VALUES (%s,%s,%s,%s)', (sid, f['nome'][:120], f['contato'][:120], f['tema'][:600]))
    return ir(f'/sessoes/{sid}#tribuna', 'Inscrição recebida. A Secretaria vai responder pelo contato informado.', request)

@r.get('/comissoes')
def comissoes(request: Request):
    ctx = ctx_orgao(request); b = leg(ctx)
    cs = db.todos(b, 'SELECT * FROM comissoes ORDER BY ativa DESC, nome')
    for c in cs:
        c['membros'] = db.todos(b, 'SELECT m.cargo, v.nome, v.id FROM comissao_membros m JOIN vereadores v ON v.id=m.vereador_id WHERE comissao_id=%s ORDER BY m.cargo, v.nome', (c['id'],))
        c['reunioes'] = db.todos(b, 'SELECT * FROM comissao_reunioes WHERE comissao_id=%s AND publicada ORDER BY data DESC LIMIT 10', (c['id'],))
        c['pareceres'] = db.todos(b, 'SELECT pa.*, p.id pid, p.tipo, p.numero, p.ano, d.arquivo FROM pareceres pa LEFT JOIN proposicoes p ON p.id=pa.proposicao_id LEFT JOIN documentos d ON d.id=pa.documento_id WHERE pa.comissao_id=%s AND pa.publicado ORDER BY pa.data DESC LIMIT 20', (c['id'],))
    return templates.TemplateResponse(request, 'portal/comissoes.html', dict(ctx, comissoes=cs, legal='comissoes'))

@r.get('/contas')
def contas(request: Request):
    ctx = ctx_orgao(request); b = leg(ctx)
    cs = db.todos(b, 'SELECT c.*, i.resultado item_resultado, i.id item_id, s.nome sessao, s.id sessao_id, s.votacao_publicada FROM contas_julgamento c LEFT JOIN pauta_itens i ON i.id=c.pauta_item_id LEFT JOIN sessoes s ON s.id=i.sessao_id WHERE c.publicado ORDER BY exercicio DESC')
    for c in cs:
        c['docs'] = db.todos(b, 'SELECT * FROM documentos WHERE contas_id=%s ORDER BY id', (c['id'],))
        c['cont'] = L.contagem(b, c['item_id']) if c['item_id'] and c['votacao_publicada'] else None
    return templates.TemplateResponse(request, 'portal/contas.html', dict(ctx, contas=cs, doc_tipos=L.DOC_TIPOS, legal='contas'))

@r.get('/transmissoes')
def transmissoes(request: Request):
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    if not (ctx['mods'].get('transm') or ctx['mods'].get('audiencias')):
        raise HTTPException(404, 'Esta seção não está disponível neste portal.')
    vivo = db.um(b, 'SELECT * FROM transmissoes WHERE ao_vivo ORDER BY iniciada_em DESC LIMIT 1')
    agenda = db.todos(b, 'SELECT * FROM transmissoes WHERE NOT ao_vivo AND encerrada_em IS NULL AND previsto_para >= now() ORDER BY previsto_para LIMIT 10')
    grav = db.todos(b, "SELECT t.*, s.nome sessao FROM transmissoes t LEFT JOIN sessoes s ON s.id=t.sessao_id WHERE encerrada_em IS NOT NULL AND video<>'' ORDER BY encerrada_em DESC LIMIT 30")
    sem_transm = db.todos(b, "SELECT s.* FROM sessoes s WHERE video_url<>'' AND NOT EXISTS (SELECT 1 FROM transmissoes t WHERE t.sessao_id=s.id) ORDER BY data DESC LIMIT 30") if ctx['orgao']['tipo'] == 'legislativo' else []
    v = request.query_params.get('v')
    sel = db.um(b, 'SELECT t.*, s.nome sessao FROM transmissoes t LEFT JOIN sessoes s ON s.id=t.sessao_id WHERE t.id=%s', (int(v),)) if v and v.isdigit() else None
    return templates.TemplateResponse(request, 'portal/transmissoes.html', dict(ctx, vivo=vivo, agenda=agenda, grav=grav, sel=sel or vivo or (grav[0] if grav else None),
        sessoes_video=sem_transm, conf=db.cfg(b, 'transmissao', {}) or {}, legal='transmissoes'))

@r.get('/documento/{arquivo}')
def documento(request: Request, arquivo: str):
    if not DOC_OK.match(arquivo):
        raise HTTPException(404)
    o = request.state.orgao
    d = db.um(o['banco'], 'SELECT * FROM documentos WHERE arquivo=%s', (arquivo,))
    f = Path(config.DADOS_DIR) / o['slug'] / 'docs' / arquivo
    if not d or not f.is_file():
        raise HTTPException(404)
    if d['sessao_id'] and d['tipo'] == 'ata' and not db.um(o['banco'], 'SELECT ata_publicada FROM sessoes WHERE id=%s', (d['sessao_id'],))['ata_publicada'] and not request.session.get('u'):
        raise HTTPException(404)
    if d.get('pauta_item_id') and not d['proposicao_id'] and not request.session.get('u'):  # PDF só do item: aparece com a pauta publicada
        s = db.um(o['banco'], 'SELECT s.pauta_publicada, s.votacao_publicada FROM pauta_itens i JOIN sessoes s ON s.id=i.sessao_id WHERE i.id=%s', (d['pauta_item_id'],))
        if not s or not (s['pauta_publicada'] or s['votacao_publicada']):
            raise HTTPException(404)
    nome = re.sub(r'[^\w.-]+', '-', d['titulo'])[:80] + '.pdf'
    return FileResponse(f, media_type='application/pdf', filename=nome, headers={'X-Content-Type-Options': 'nosniff'})

@r.post('/avaliar')
async def avaliar(request: Request):
    """Grava a avaliação e responde perto do formulário (JSON para o envio por JS; senão volta à página com a mensagem no formulário)."""
    from fastapi.responses import JSONResponse
    from . import avaliacao as AV
    ctx = ctx_orgao(request); f = await ler_form(request); b = ctx['orgao']['banco']
    pagina = (f.get('pagina') or '/')[:200]
    js = 'application/json' in request.headers.get('accept', '')
    def resp(msg, ok, gravar=False, cod=200):
        r = JSONResponse({'ok': ok, 'msg': msg}, status_code=cod) if js else ir(('/avaliacao' if f.get('voltar') == '/avaliacao' else pagina) + '#avaliar', '', request)
        if not js:
            request.session['msg_aval'] = msg
        if gravar:
            AV.gravar_cookie(r, request, b, pagina)
        return r
    nota = f.get('nota', '')
    nota = int(nota) if nota in ('0', '1', '2', '3', '4', '5') else None
    util = {'sim': True, 'nao': False}.get(f.get('util', ''))
    if not pagina.startswith('/') or pagina.startswith('//') or '\\' in pagina or f.get('util', '') not in ('sim', 'nao', '') or f.get('site'):
        return resp('Não foi possível registrar a avaliação.', False, cod=400)
    antes = AV.avaliada_em(request, b, pagina)
    if antes:
        return resp(f"Você já avaliou esta página em {antes.strftime('%d/%m/%Y')}. Poderá avaliar de novo a partir de {AV.proxima(b, antes).strftime('%d/%m/%Y')}.", False)
    h = AV.ip_hash(request)
    if AV.excedeu(b, h):
        return resp('Muitas avaliações a partir desta conexão na última hora. Tente de novo mais tarde.', False, cod=429)
    coment = f.get('comentario', '').strip()[:600]
    if util is None and nota is None and not coment:
        return resp('Escolha “Sim” ou “Não”, ou dê uma nota de 0 a 5.', False, cod=400)
    if L.problemas_texto(coment) and 'dado pessoal' in ' '.join(L.problemas_texto(coment)):
        coment = '[comentário removido: continha dado pessoal]'
    db.exe(b, 'INSERT INTO avaliacoes (pagina, util, nota, comentario, ip_hash) VALUES (%s,%s,%s,%s,%s)', (pagina, util, nota, coment, h))
    prox = AV.proxima(b, AV.config.hoje()).strftime('%d/%m/%Y')
    extra = ' A nota e o comentário aparecem nesta página depois de aprovados pela equipe.' if (nota is not None or coment) else ''
    oque = 'do portal' if pagina == AV.GERAL else 'desta área' if f.get('voltar') == '/avaliacao' and pagina in dict(AV.areas(ctx['orgao'], ctx['mods'])) else 'desta página'
    extra = extra.replace('aparecem nesta página', 'aparecem no portal') if f.get('voltar') == '/avaliacao' else extra
    return resp(f'Obrigado! Sua avaliação {oque} foi registrada.{extra} Você poderá avaliar {oque.replace("do ", "o ").replace("desta ", "esta ")} de novo a partir de {prox}.', True, gravar=True)

@r.get('/avaliacao')
def avaliacao_tela(request: Request, pagina: str = '', util: str = ''):
    """Avaliação do portal (10/12/2026): o cidadão escolhe o que avaliar e vê os resultados de todas as pesquisas de satisfação."""
    from . import avaliacao as AV, sistemas as SIS
    ctx = ctx_orgao(request); o = ctx['orgao']
    ars = AV.areas(o, ctx['mods'])
    pagina = pagina[:200] if pagina.startswith('/') and not pagina.startswith('//') and '\\' not in pagina and pagina != '/avaliacao' else ''
    if pagina and pagina not in dict(ars):
        ars = ars + [(pagina, f'A página de onde você veio ({pagina})')]
    escolhida = pagina or AV.GERAL
    ja = {k: AV.avaliada_em(request, o['banco'], k) for k, _ in ars}
    ext = SIS.conf(o['banco'])
    return templates.TemplateResponse(request, 'portal/avaliacao.html', dict(ctx, ars=ars, escolhida=escolhida, util=util if util in ('sim', 'nao') else '',
        ja=ja, res=AV.resultados(o, ctx['mods']), ext_aval={k: ext[k] for k in ('esic', 'ouvidoria') if k in ext}))
