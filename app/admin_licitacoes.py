"""Painel — Licitações (04/12/2026): cadastro manual de processos licitatórios com os documentos de cada fase (edital,
retificação, homologação, ratificação, extrato do contrato...) e a escolha, por modalidade, de onde a página pública
busca os registros (cadastro no painel, PNCP ou sistema terceiro de compras). Processos do PNCP ou do sistema terceiro
não se editam aqui: corrigem-se na fonte."""
import re, secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, licitacoes as L, legis_arquivos as LA
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
NOVOS = 4  # linhas para incluir documentos de uma vez

def _so_executivo(request):
    """09/12/2026: licitações e contratos valem para a Prefeitura e para a Câmara (nome mantido por compatibilidade)."""
    return None

def _arquivo(f, k):
    a = f.get(k)
    return a if a is not None and not isinstance(a, str) and getattr(a, 'filename', '') else None

def _valor(s):
    s = re.sub(r'[R$\s]', '', str(s or ''))
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        v = Decimal(s)
    except InvalidOperation:
        raise ValueError('valor estimado inválido (ex.: 125.000,00)')
    if v < 0 or v >= Decimal('1e13'):
        raise ValueError('valor estimado fora do limite')
    return v.quantize(Decimal('0.01'))

def _quando(s, rotulo):
    s = str(s or '').strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s[:16])
    except ValueError:
        raise ValueError(f'{rotulo}: data e hora inválidas')

def _link(s):
    s = str(s or '').strip()
    if s and not re.fullmatch(r'https?://[^\s<>"]{4,490}', s):
        raise ValueError('o link do documento deve começar com https:// ou http://')
    return s

def _tela(request, u, x):
    b = request.state.orgao['banco']
    return T('licitacao', request, u, x=x, situacoes=L.SITUACOES, modalidades=L.MODALIDADES, local=LA.local, aceitos=LA.ACEITOS, hoje=date.today(),
             anexos=L.anexos(b, x['id']) if x else [], tipos_anexo=L.TIPOS_ANEXO, novos=NOVOS, tam=LA.tamanho_txt)

@r.get('/licitacoes')
def lista(request: Request, q: str = '', situacao: str = ''):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    sql, p = ("SELECT l.*, " + L.ABERTA_SQL + " aberta, (SELECT count(*) FROM licitacao_anexos a WHERE a.licitacao_id=l.id) docs "
              "FROM licitacoes l WHERE fonte='manual'"), []
    if situacao in L.SITUACOES:
        sql += ' AND situacao=%s'; p.append(situacao)
    if q.strip():
        sql += ' AND (objeto ILIKE %s OR numero ILIKE %s)'; p += [f'%{q.strip()[:80]}%'] * 2
    itens = db.todos(b, sql + ' ORDER BY coalesce(abertura, data::timestamp) DESC NULLS LAST, id DESC LIMIT 300', p)
    res = L.resumo(b)
    cel = {(x['grupo'], x['fonte']): x for x in res}
    presentes = sorted({x['fonte'] for x in res}, key=list(L.FONTES).index)
    colunas = [k for k in L.FONTES if k in ('manual', 'pncp') or k in presentes]
    pub = L.publicadas(b)
    colunas = list(L.FONTES)  # 10/12/2026: todas as fontes de coleta sempre disponíveis
    marcado = pub
    return T('licitacoes', request, u, itens=itens, cel=cel, fontes=L.FONTES, colunas=colunas, grupos=L.GRUPOS, pub=pub, marcado=marcado, escolhida=L.escolhida(b),
             situacoes=L.SITUACOES, f=dict(q=q, situacao=situacao), local=LA.local)

@r.get('/licitacoes/nova')
def nova(request: Request):
    u = exige(request, 'editar'); _so_executivo(request)
    return _tela(request, u, None)

@r.get('/licitacoes/{lid:int}')
def editar(request: Request, lid: int):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    x = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (lid,))
    if not x:
        return ir('/admin/licitacoes', 'Licitação não encontrada (as do PNCP e do sistema de compras não se editam aqui).', request)
    return _tela(request, u, x)

@r.post('/licitacoes/publicar')
async def publicar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    f = await ler_form(request)
    esc = {g: [k for k in L.FONTES if f.get(f'f_{g}_{k}') == '1'] for g in L.GRUPOS}
    if not any(esc.values()):
        return ir('/admin/licitacoes', 'Não salvo: escolha ao menos uma fonte para alguma modalidade.', request)
    db.set_cfg(b, L.CHAVE, esc)
    txt = '; '.join(f"{L.GRUPOS[g]}: {', '.join(L.FONTES[k] for k in fs) or 'nenhuma'}" for g, fs in esc.items())
    auditar(request, f'Licitações: fontes por modalidade — {txt}'[:500])
    return ir('/admin/licitacoes', 'Escolha salva: a página de licitações passa a buscar cada modalidade nas fontes marcadas.', request)

@r.post('/licitacoes/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    lid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (lid,)) if lid else None
    if lid and not atual:
        return ir('/admin/licitacoes', 'Licitação não encontrada.', request)
    volta = f'/admin/licitacoes/{lid}' if lid else '/admin/licitacoes/nova'
    numero = ' '.join(str(f.get('numero') or '').split())[:40]
    objeto = ' '.join(str(f.get('objeto') or '').split())[:800]
    modalidade = ' '.join(str(f.get('modalidade') or '').split())[:60]
    situacao = f.get('situacao', '')
    unidade = ' '.join(str(f.get('unidade') or '').split())[:200]
    novos = []
    try:
        if not numero:
            raise ValueError('informe o número do processo ou do edital (ex.: 012/2026)')
        if not str(f.get('ano') or '').isdigit() or not 2000 <= int(f['ano']) <= date.today().year + 1:
            raise ValueError('ano inválido')
        ano = int(f['ano'])
        if not modalidade:
            raise ValueError('escolha a modalidade')
        if len(objeto) < 5:
            raise ValueError('descreva o objeto')
        if situacao not in L.SITUACOES:
            raise ValueError('escolha a situação')
        data = date.fromisoformat(f['data']) if f.get('data') else None
        abertura = _quando(f.get('abertura'), 'abertura da sessão')
        encerramento = _quando(f.get('encerramento'), 'fim do prazo de propostas')
        valor = _valor(f.get('valor'))
        dup = db.um(b, "SELECT id FROM licitacoes WHERE fonte='manual' AND lower(numero)=lower(%s) AND ano=%s AND lower(modalidade)=lower(%s) AND id<>%s",
                    (numero, ano, modalidade, lid or 0))
        if dup:
            raise ValueError(f'{modalidade} {numero} de {ano} já está cadastrada')
        for i in range(1, NOVOS + 1):
            arq, link = _arquivo(f, f'novo_arquivo_{i}'), _link(f.get(f'novo_link_{i}'))
            if not arq and not link:
                continue
            tipo = f.get(f'novo_tipo_{i}', '')
            if tipo not in L.TIPOS_ANEXO:
                raise ValueError(f'documento {i}: escolha o tipo (edital, homologação…)')
            dt = date.fromisoformat(f[f'novo_data_{i}']) if f.get(f'novo_data_{i}') else None
            titulo = ' '.join(str(f.get(f'novo_titulo_{i}') or '').split())[:200]
            novos.append(dict(tipo=tipo, data=dt, titulo=titulo, arq=arq, link=link))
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
    campos = dict(ano=ano, numero=numero, modalidade=modalidade, objeto=objeto, situacao=situacao, data=data, abertura=abertura,
                  encerramento=encerramento, valor=valor, unidade=unidade)
    if atual:
        db.exe(b, 'UPDATE licitacoes SET ' + ', '.join(f'{k}=%s' for k in campos) + ', atualizado_em=now() WHERE id=%s', (*campos.values(), lid))
        for a in db.todos(b, 'SELECT * FROM licitacao_anexos WHERE licitacao_id=%s', (lid,)):
            if f.get(f"remover_anexo_{a['id']}") == '1':
                db.exe(b, 'DELETE FROM licitacao_anexos WHERE id=%s', (a['id'],))
                LA.apagar(o, a['url'])
    else:
        campos.update(chave='manual:' + secrets.token_hex(8), fonte='manual', criado_por=u['nome'], link='')
        lid = db.exe(b, f"INSERT INTO licitacoes ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))['id']
    for n in novos:
        db.exe(b, 'INSERT INTO licitacao_anexos (licitacao_id, tipo, titulo, url, tamanho, data, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s)',
               (lid, n['tipo'], n['titulo'], n['url'], n['tamanho'], n['data'], u['nome']))
    auditar(request, f"Licitações: {modalidade} {numero} {'editada' if atual else 'cadastrada'}" + (f' ({len(novos)} documento(s) incluído(s))' if novos else ''))
    aviso = ''
    pub = L.publicadas(b)
    if pub and 'manual' not in pub.get(L.grupo(modalidade), []):
        aviso = f' Atenção: para {L.GRUPOS[L.grupo(modalidade)]}, a página não busca o cadastro no painel; marque “Cadastro no painel” nessa modalidade em “De onde a página busca”.'
    msg = 'Licitação salva.' if atual else 'Licitação cadastrada.'
    if novos:
        msg += f' {len(novos)} documento(s) incluído(s).'
    return ir(f'/admin/licitacoes/{lid}', msg + aviso, request)

@r.post('/licitacoes/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not x:
        return ir('/admin/licitacoes', 'Licitação não encontrada.', request)
    docs = db.todos(b, 'SELECT url FROM licitacao_anexos WHERE licitacao_id=%s', (x['id'],))
    db.exe(b, 'DELETE FROM licitacoes WHERE id=%s', (x['id'],))
    for a in docs:
        LA.apagar(o, a['url'])
    LA.apagar(o, x['link'])
    auditar(request, f"Licitações: {x['modalidade']} {x['numero']} apagada")
    return ir('/admin/licitacoes', f"{x['modalidade']} {x['numero']} apagada.", request)
