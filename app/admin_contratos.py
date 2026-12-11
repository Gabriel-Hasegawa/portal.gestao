"""Painel — Contratos (04/12/2026), aba da tela de Licitações: cadastro manual de contratos com os documentos (contrato,
extrato, aditivos, apostilamentos, rescisão...) e a escolha, por modalidade, de onde a página pública busca os contratos
(cadastro no painel, PNCP ou sistema terceiro), na mesma lógica das licitações. Contratos do PNCP ou do sistema terceiro
não se editam aqui: corrigem-se na fonte."""
import re, secrets
from datetime import date
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from . import db, licitacoes as L, legis_arquivos as LA
from .admin_licitacoes import _so_executivo, _arquivo, _valor, _link, NOVOS
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
A = '/admin/licitacoes/contratos'

def _data(f, k, rotulo):
    try:
        return date.fromisoformat(f[k]) if f.get(k) else None
    except ValueError:
        raise ValueError(f'{rotulo}: data inválida')

def _tela(request, u, x):
    b = request.state.orgao['banco']
    procs = db.todos(b, "SELECT DISTINCT numero FROM licitacoes WHERE fonte='manual' AND numero<>'' ORDER BY 1 DESC LIMIT 200")
    return T('contrato', request, u, x=x, situacoes=L.SITUACOES_CONTRATO, modalidades=L.MODALIDADES, local=LA.local, aceitos=LA.ACEITOS, hoje=date.today(),
             anexos=L.anexos(b, x['id'], 'contrato') if x else [], tipos_anexo=L.TIPOS_ANEXO_CONTRATO, novos=NOVOS, tam=LA.tamanho_txt, procs=[p['numero'] for p in procs])

@r.get('/licitacoes/contratos')
def lista(request: Request, q: str = '', situacao: str = ''):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    sql, p = ("SELECT c.*, " + L.VIGENTE_SQL + " vigente, (SELECT count(*) FROM contrato_anexos a WHERE a.contrato_id=c.id) docs "
              "FROM contratos c WHERE fonte='manual'"), []
    if situacao in L.SITUACOES_CONTRATO:
        sql += ' AND situacao=%s'; p.append(situacao)
    if q.strip():
        sql += ' AND (objeto ILIKE %s OR numero ILIKE %s OR fornecedor ILIKE %s)'; p += [f'%{q.strip()[:80]}%'] * 3
    itens = db.todos(b, sql + ' ORDER BY assinatura DESC NULLS LAST, id DESC LIMIT 300', p)
    res = L.resumo(b, 'contratos')
    cel = {(x['grupo'], x['fonte']): x for x in res}
    presentes = sorted({x['fonte'] for x in res}, key=list(L.FONTES).index)
    colunas = [k for k in L.FONTES if k in ('manual', 'pncp') or k in presentes]
    pub = L.publicadas(b, L.CHAVE_CONTRATOS)
    colunas = list(L.FONTES)
    marcado = pub
    return T('contratos', request, u, itens=itens, cel=cel, fontes=L.FONTES, colunas=colunas, grupos=L.GRUPOS, pub=pub, marcado=marcado,
             situacoes=L.SITUACOES_CONTRATO, f=dict(q=q, situacao=situacao))

@r.get('/licitacoes/contratos/novo')
def novo(request: Request):
    u = exige(request, 'editar'); _so_executivo(request)
    return _tela(request, u, None)

@r.get('/licitacoes/contratos/{cid:int}')
def editar(request: Request, cid: int):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    x = db.um(b, "SELECT * FROM contratos WHERE id=%s AND fonte='manual'", (cid,))
    if not x:
        return ir(A, 'Contrato não encontrado (os do PNCP e do sistema terceiro não se editam aqui).', request)
    return _tela(request, u, x)

@r.post('/licitacoes/contratos/publicar')
async def publicar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    f = await ler_form(request)
    esc = {g: [k for k in L.FONTES if f.get(f'f_{g}_{k}') == '1'] for g in L.GRUPOS}
    if not any(esc.values()):
        return ir('/admin/licitacoes/fontes#contratos', 'Não salvo: escolha ao menos uma fonte para alguma modalidade.', request)
    db.set_cfg(b, L.CHAVE_CONTRATOS, esc)
    txt = '; '.join(f"{L.GRUPOS[g]}: {', '.join(L.FONTES[k] for k in fs) or 'nenhuma'}" for g, fs in esc.items())
    auditar(request, f'Contratos: fontes por modalidade — {txt}'[:500])
    return ir('/admin/licitacoes/fontes#contratos', 'Escolha salva: a página de contratos passa a buscar cada modalidade nas fontes marcadas.', request)

@r.post('/licitacoes/contratos/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    cid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = db.um(b, "SELECT * FROM contratos WHERE id=%s AND fonte='manual'", (cid,)) if cid else None
    if cid and not atual:
        return ir(A, 'Contrato não encontrado.', request)
    volta = f'{A}/{cid}' if cid else f'{A}/novo'
    limpa = lambda k, n: ' '.join(str(f.get(k) or '').split())[:n]
    numero, objeto, modalidade = limpa('numero', 40), limpa('objeto', 800), limpa('modalidade', 60)
    fornecedor, processo, unidade, situacao = limpa('fornecedor', 200), limpa('processo', 60), limpa('unidade', 200), f.get('situacao', '')
    novos = []
    try:
        if not numero:
            raise ValueError('informe o número do contrato (ex.: 015/2026)')
        if not str(f.get('ano') or '').isdigit() or not 2000 <= int(f['ano']) <= date.today().year + 1:
            raise ValueError('ano inválido')
        ano = int(f['ano'])
        if len(fornecedor) < 3:
            raise ValueError('informe o contratado')
        if len(objeto) < 5:
            raise ValueError('descreva o objeto')
        if situacao not in L.SITUACOES_CONTRATO:
            raise ValueError('escolha a situação')
        assinatura, inicio, fim = _data(f, 'assinatura', 'assinatura'), _data(f, 'inicio', 'início da vigência'), _data(f, 'fim', 'fim da vigência')
        if inicio and fim and fim < inicio:
            raise ValueError('o fim da vigência é anterior ao início')
        valor = _valor(f.get('valor'))
        if db.um(b, "SELECT id FROM contratos WHERE fonte='manual' AND lower(numero)=lower(%s) AND ano=%s AND id<>%s", (numero, ano, cid or 0)):
            raise ValueError(f'o contrato {numero} de {ano} já está cadastrado')
        idx = sorted({int(m.group(1)) for k in f for m in [re.fullmatch(r'novo_(?:arquivo|link|tipo)_(\d{1,3})', k)] if m})[:60]  # 11/12/2026: incluídos um a um
        for i in idx:
            arq, link = _arquivo(f, f'novo_arquivo_{i}'), _link(f.get(f'novo_link_{i}'))
            if not arq and not link:
                continue
            tipo = f.get(f'novo_tipo_{i}', '')
            if tipo not in L.TIPOS_ANEXO_CONTRATO:
                raise ValueError(f'documento {i}: escolha o tipo (contrato, extrato, aditivo…)')
            novos.append(dict(tipo=tipo, data=_data(f, f'novo_data_{i}', f'documento {i}'), titulo=limpa(f'novo_titulo_{i}', 200), arq=arq, link=link))
        for n in novos:  # só grava os arquivos depois de tudo conferido
            if n['arq']:
                n['url'], n['tamanho'] = await run_in_threadpool(LA.guardar, o, await n['arq'].read(LA.LIMITE + 1))
            else:
                n['url'], n['tamanho'] = n['link'], None
    except ValueError as e:
        for n in novos:
            if n.get('url') and n.get('tamanho') is not None:
                LA.apagar(o, n['url'])
        return ir(volta, f'Não salvo: {e}.', request)
    campos = dict(ano=ano, numero=numero, fornecedor=fornecedor, objeto=objeto, modalidade=modalidade, processo=processo, assinatura=assinatura,
                  inicio=inicio, fim=fim, unidade=unidade, valor=valor, situacao=situacao)
    if atual:
        db.exe(b, 'UPDATE contratos SET ' + ', '.join(f'{k}=%s' for k in campos) + ', atualizado_em=now() WHERE id=%s', (*campos.values(), cid))
        for a in db.todos(b, 'SELECT * FROM contrato_anexos WHERE contrato_id=%s', (cid,)):
            if f.get(f"remover_anexo_{a['id']}") == '1':
                db.exe(b, 'DELETE FROM contrato_anexos WHERE id=%s', (a['id'],))
                LA.apagar(o, a['url'])
    else:
        campos.update(chave='manual:' + secrets.token_hex(8), fonte='manual', criado_por=u['nome'])
        cid = db.exe(b, f"INSERT INTO contratos ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))['id']
    for n in novos:
        db.exe(b, 'INSERT INTO contrato_anexos (contrato_id, tipo, titulo, url, tamanho, data, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s)',
               (cid, n['tipo'], n['titulo'], n['url'], n['tamanho'], n['data'], u['nome']))
    auditar(request, f"Contratos: {numero} {'editado' if atual else 'cadastrado'}" + (f' ({len(novos)} documento(s) incluído(s))' if novos else ''))
    aviso = ''
    pub = L.publicadas(b, L.CHAVE_CONTRATOS)
    if pub and 'manual' not in pub.get(L.grupo(modalidade), []):
        aviso = f' Atenção: para {L.GRUPOS[L.grupo(modalidade)]}, a página não busca o cadastro no painel; marque “Cadastro no painel” nessa modalidade em “De onde a página busca”.'
    msg = ('Contrato salvo.' if atual else 'Contrato cadastrado.') + (f' {len(novos)} documento(s) incluído(s).' if novos else '')
    return ir(f'{A}/{cid}', msg + aviso, request)

@r.post('/licitacoes/contratos/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = db.um(b, "SELECT * FROM contratos WHERE id=%s AND fonte='manual'", (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not x:
        return ir(A, 'Contrato não encontrado.', request)
    docs = db.todos(b, 'SELECT url FROM contrato_anexos WHERE contrato_id=%s', (x['id'],))
    db.exe(b, 'DELETE FROM contratos WHERE id=%s', (x['id'],))
    for a in docs:
        LA.apagar(o, a['url'])
    auditar(request, f"Contratos: {x['numero']} apagado")
    return ir(A, f"Contrato {x['numero']} apagado.", request)
