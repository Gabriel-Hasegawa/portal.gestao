"""Painel — Concursos e seleções (09/12/2026, PNTP 6.6 e 6.7; Prefeitura e Câmara). Cadastro dos concursos e dos atos
(documento, link ou texto) e importação do site antigo. Regras em app/concursos.py."""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from starlette.concurrency import run_in_threadpool
from . import db, concursos as CC, legis_arquivos as LA
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
L = '/admin/concursos'


def _dt(s, rotulo):
    s = str(s or '').strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f'{rotulo}: data inválida')


def _tela(request, u, **kw):
    b = request.state.orgao['banco']
    P = CC.pntp(b)
    return T('concursos', request, u, CC=CC, pntp=P, p=P['6.6'], imp=CC.importacao(b), **kw)


@r.get('/concursos')
def lista(request: Request, ano: int = 0, tipo: str = '', situacao: str = '', q: str = ''):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    return _tela(request, u, itens=CC.lista(b, ano or None, tipo or None, situacao or None, q.strip() or None), anos=CC.anos(b),
                 f=dict(ano=ano or None, tipo=tipo, situacao=situacao, q=q))


@r.get('/concursos/novo')
def novo(request: Request):
    u = exige(request, 'editar')
    return _tela(request, u, x=dict(id=None, tipo='concurso', ano=CC.hoje().year, situacao='Em andamento', publicado=True, atos=[]))


@r.get('/concursos/{cid}')
def editar(request: Request, cid: int, ato: int = 0):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    x = CC.um(b, cid)
    if not x:
        raise HTTPException(404)
    a = next((y for y in x['atos'] if y['id'] == ato), None) if ato else None
    return _tela(request, u, x=x, a=a, outros=db.todos(b, 'SELECT id, titulo FROM concursos WHERE id<>%s ORDER BY ano DESC, titulo', (cid,)) if a else [])


@r.post('/concursos/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); b = request.state.orgao['banco']
    cid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    try:
        titulo = ' '.join(str(f.get('titulo') or '').split())[:300]
        if not titulo:
            raise ValueError('dê o título (ex.: Concurso Público nº 01/2026)')
        ano = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
        if not 1990 <= ano <= CC.hoje().year + 1:
            raise ValueError('ano inválido')
        num = int(f['numero']) if str(f.get('numero') or '').isdigit() else None
        tipo = f.get('tipo') if f.get('tipo') in CC.TIPOS else 'concurso'
        sit = f.get('situacao') if f.get('situacao') in CC.SITUACOES else 'Em andamento'
        ii, fi = _dt(f.get('inscricoes_inicio'), 'Início das inscrições'), _dt(f.get('inscricoes_fim'), 'Fim das inscrições')
        if ii and fi and fi < ii:
            raise ValueError('o fim das inscrições é anterior ao início')
        pub = _dt(f.get('publicado_em'), 'Publicação')
        v = (tipo, num, ano, titulo, str(f.get('descricao') or '').strip()[:5000], str(f.get('cargos') or '').strip()[:3000],
             ' '.join(str(f.get('banca') or '').split())[:200], sit, pub.date() if pub else None, ii, fi, _dt(f.get('realizacao'), 'Realização das provas'),
             f.get('publicado') == '1')
    except ValueError as e:
        return ir(f'{L}/{cid}' if cid else f'{L}/novo', f'Não salvo: {e}.', request)
    if cid:
        db.exe(b, """UPDATE concursos SET tipo=%s, numero=%s, ano=%s, titulo=%s, descricao=%s, cargos=%s, banca=%s, situacao=%s, publicado_em=%s,
                     inscricoes_inicio=%s, inscricoes_fim=%s, realizacao=%s, publicado=%s, alterado_em=now() WHERE id=%s""", v + (cid,))
    else:
        cid = db.um(b, """INSERT INTO concursos (tipo, numero, ano, titulo, descricao, cargos, banca, situacao, publicado_em, inscricoes_inicio, inscricoes_fim, realizacao, publicado, criado_por)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""", v + (u['nome'],))['id']
    auditar(request, f"Concursos: {'alterou' if f.get('id') else 'cadastrou'} {titulo}")
    return ir(f'{L}/{cid}', 'Concurso salvo.' + ('' if f.get('id') else ' Agora inclua o edital de abertura e os demais atos.'), request)


@r.post('/concursos/apagar')
async def apagar(request: Request):
    exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    x = CC.um(b, int(f['id'])) if str(f.get('id') or '').isdigit() else None
    if not x:
        return ir(L, 'Concurso não encontrado.', request)
    for a in x['atos']:
        LA.apagar(o, a['url'])
    db.exe(b, 'DELETE FROM concursos WHERE id=%s', (x['id'],))
    auditar(request, f"Concursos: apagou {x['titulo']}")
    return ir(L, f"{x['titulo']} apagado.", request)


@r.post('/concursos/ato/salvar')
async def ato_salvar(request: Request):
    exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    cid = int(f['concurso_id']) if str(f.get('concurso_id') or '').isdigit() else 0
    x = CC.um(b, cid)
    if not x:
        return ir(L, 'Concurso não encontrado.', request)
    aid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = next((a for a in x['atos'] if a['id'] == aid), None) if aid else None
    if aid and not atual:
        return ir(f'{L}/{cid}', 'Ato não encontrado.', request)
    guardado = None
    try:
        tipo = f.get('tipo') if f.get('tipo') in CC.ATOS else 'Outro'
        titulo = ' '.join(str(f.get('titulo') or '').split())[:400] or tipo
        data = _dt(f.get('data'), 'Data') or datetime.now().replace(second=0, microsecond=0)
        texto = str(f.get('texto') or '').strip()[:20000]
        d = dict(tipo=tipo, titulo=titulo, data=data, texto=texto)
        arq = f.get('arquivo')
        arq = arq if arq is not None and not isinstance(arq, str) and getattr(arq, 'filename', '') else None
        link = str(f.get('link') or '').strip()
        if arq:
            dados = await arq.read(LA.LIMITE + 1)
            if len(dados) > LA.LIMITE:
                raise ValueError('o arquivo passa de 40 MB')
            d['url'], d['tamanho'] = guardado = await run_in_threadpool(LA.guardar, o, dados)
            d['baixar'] = False
        elif link:
            d['url'], d['tamanho'], d['baixar'], d['baixar_tentativas'], d['baixar_erro'] = LA.validar_link(link), None, True, 0, ''
        elif f.get('remover_documento') == '1':
            d['url'], d['tamanho'], d['baixar'] = '', None, False
        if not (d.get('url') or (atual and atual['url'] and 'url' not in d) or texto):
            raise ValueError('anexe o documento, informe o link ou escreva o texto do ato')
        mover = int(f['mover_para']) if str(f.get('mover_para') or '').isdigit() else None
        if mover and atual and db.um(b, 'SELECT 1 x FROM concursos WHERE id=%s', (mover,)):
            d['concurso_id'] = mover
    except ValueError as e:
        if guardado:
            LA.apagar(o, guardado[0])
        return ir(f'{L}/{cid}' + (f'?ato={aid}' if aid else '') + '#ato', f'Ato não salvo: {e}.', request)
    if atual:
        if 'url' in d and atual['url'] and d['url'] != atual['url']:
            LA.apagar(o, atual['url'])
        db.exe(b, 'UPDATE concurso_atos SET ' + ', '.join(f'{k}=%s' for k in d) + ' WHERE id=%s', (*d.values(), aid))
    else:
        d['concurso_id'] = cid
        db.exe(b, f"INSERT INTO concurso_atos ({', '.join(d)}) VALUES ({', '.join(['%s'] * len(d))})", tuple(d.values()))
    db.exe(b, 'UPDATE concursos SET alterado_em=now() WHERE id IN (%s, %s)', (cid, d.get('concurso_id', cid)))
    auditar(request, f"Concursos: ato “{titulo}” {'alterado' if atual else 'incluído'} em {x['titulo']}")
    msg = f'Ato “{titulo}” salvo.' + (' O documento é copiado para o portal em até 1 minuto.' if d.get('baixar') else '')
    if d.get('concurso_id', cid) != cid:
        msg = f'Ato “{titulo}” movido para outro concurso.'
    return ir(f'{L}/{cid}#atos', msg, request)


@r.post('/concursos/ato/apagar')
async def ato_apagar(request: Request):
    exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    a = db.um(b, 'SELECT * FROM concurso_atos WHERE id=%s', (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not a:
        return ir(L, 'Ato não encontrado.', request)
    LA.apagar(o, a['url'])
    db.exe(b, 'DELETE FROM concurso_atos WHERE id=%s', (a['id'],))
    db.exe(b, 'UPDATE concursos SET alterado_em=now() WHERE id=%s', (a['concurso_id'],))
    auditar(request, f"Concursos: ato “{a['titulo']}” apagado")
    return ir(f"{L}/{a['concurso_id']}#atos", 'Ato apagado.', request)


@r.post('/concursos/importar')
async def importar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); b = request.state.orgao['banco']
    try:
        CC.pedir_importacao(b, f.get('url'), u['nome'])
    except ValueError as e:
        return ir(L, f'Importação não iniciada: {e}.', request)
    auditar(request, 'Concursos: importação do site antigo pedida')
    return ir(L, 'Importação na fila: começa em até 1 minuto e avança aos poucos (1 página por segundo). Acompanhe nesta tela.', request)


@r.post('/concursos/conferir')
async def conferir(request: Request):
    exige(request, 'editar'); await ler_form(request); b = request.state.orgao['banco']
    CC.conferir(b)
    auditar(request, 'Concursos: lista conferida')
    return ir(L, 'Lista marcada como conferida hoje.', request)
