"""Painel — Licitações (04/12/2026): cadastro manual de processos licitatórios e escolha do que a página pública mostra
(cadastro manual, PNCP, os dois e, se quiser, o sistema de compras). O edital pode ser enviado (fica no repositório do
portal) ou informado por link. Processos que vêm do PNCP ou do sistema de compras não se editam aqui: corrigem-se na fonte."""
import re, secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, licitacoes as L, legis_arquivos as LA
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')

def _so_executivo(request):
    if request.state.orgao['tipo'] != 'executivo':
        raise HTTPException(404)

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

def _tela(request, u, x):
    return T('licitacao', request, u, x=x, situacoes=L.SITUACOES, modalidades=L.MODALIDADES, local=LA.local, aceitos=LA.ACEITOS, hoje=date.today())

@r.get('/licitacoes')
def lista(request: Request, q: str = '', situacao: str = ''):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    sql, p = "SELECT *, " + L.ABERTA_SQL + " aberta FROM licitacoes WHERE fonte='manual'", []
    if situacao in L.SITUACOES:
        sql += ' AND situacao=%s'; p.append(situacao)
    if q.strip():
        sql += ' AND (objeto ILIKE %s OR numero ILIKE %s)'; p += [f'%{q.strip()[:80]}%'] * 2
    itens = db.todos(b, sql + ' ORDER BY coalesce(abertura, data::timestamp) DESC NULLS LAST, id DESC LIMIT 300', p)
    res = L.resumo(b)
    pub = L.publicadas(b)
    presentes = [x['fonte'] for x in res]
    opcoes = [k for k in L.FONTES if k == 'manual' or k == 'pncp' or k in presentes]
    return T('licitacoes', request, u, itens=itens, res=res, fontes=L.FONTES, opcoes=opcoes, pub=pub, escolhidas=pub or presentes or ['manual'],
             situacoes=L.SITUACOES, f=dict(q=q, situacao=situacao), local=LA.local)

@r.get('/licitacoes/nova')
def nova(request: Request):
    u = exige(request, 'editar'); _so_executivo(request)
    return _tela(request, u, None)

@r.get('/licitacoes/{lid}')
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
    esc = [k for k in L.FONTES if f.get(f'fonte_{k}') == '1']
    if not esc:
        return ir('/admin/licitacoes', 'Não salvo: escolha ao menos uma fonte para publicar.', request)
    db.set_cfg(b, L.CHAVE, esc)
    nomes = ', '.join(L.FONTES[k] for k in esc)
    auditar(request, f'Licitações: publicar {nomes}')
    return ir('/admin/licitacoes', f'A página de licitações passa a mostrar: {nomes}.', request)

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
        link = str(f.get('link') or '').strip()
        if link and not re.fullmatch(r'https?://[^\s<>"]{4,490}', link):
            raise ValueError('o link do edital deve começar com https:// ou http://')
        arq = _arquivo(f, 'arquivo')
        novo_arq = await run_in_threadpool(LA.guardar, o, await arq.read(LA.LIMITE + 1)) if arq else None
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    antigo = atual['link'] if atual else ''
    if novo_arq:
        doc = novo_arq[0]
    elif f.get('remover_arquivo') == '1' or (link and link != antigo):
        doc = link
    else:
        doc = antigo if LA.local(antigo) else link
    campos = dict(ano=ano, numero=numero, modalidade=modalidade, objeto=objeto, situacao=situacao, data=data, abertura=abertura,
                  encerramento=encerramento, valor=valor, unidade=unidade, link=doc)
    if atual:
        db.exe(b, 'UPDATE licitacoes SET ' + ', '.join(f'{k}=%s' for k in campos) + ', atualizado_em=now() WHERE id=%s', (*campos.values(), lid))
        if antigo != doc:
            LA.apagar(o, antigo)
    else:
        campos.update(chave='manual:' + secrets.token_hex(8), fonte='manual', criado_por=u['nome'])
        lid = db.exe(b, f"INSERT INTO licitacoes ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))['id']
    auditar(request, f"Licitações: {modalidade} {numero} {'editada' if atual else 'cadastrada'}")
    aviso = ''
    pub = L.publicadas(b)
    if pub and 'manual' not in pub:
        aviso = ' Atenção: o cadastro manual não está entre as fontes publicadas; marque “Cadastro no painel” em “O que a página mostra”.'
    return ir(f'/admin/licitacoes/{lid}', ('Licitação salva.' if atual else 'Licitação cadastrada.') + aviso, request)

@r.post('/licitacoes/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not x:
        return ir('/admin/licitacoes', 'Licitação não encontrada.', request)
    db.exe(b, 'DELETE FROM licitacoes WHERE id=%s', (x['id'],))
    LA.apagar(o, x['link'])
    auditar(request, f"Licitações: {x['modalidade']} {x['numero']} apagada")
    return ir('/admin/licitacoes', f"{x['modalidade']} {x['numero']} apagada.", request)
