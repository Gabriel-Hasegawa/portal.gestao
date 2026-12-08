"""Painel — Convênios e parcerias (08/12/2026, PNTP 5.1 a 5.3): um menu com abas Recebidos, Concedidos e Sem repasse.

Cada convênio: número/ano, modalidade, a outra parte, objeto, vigência, valores (ou obrigações, no acordo sem repasse), o ato
da Legislação que autoriza, o inteiro teor e os aditivos. Os recebidos coletados das fontes públicas aparecem já preenchidos;
o que o órgão corrige passa a valer sobre a fonte (coluna `editados`). Ano sem convênio: declaração de inexistência."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, convenios as CV, legis_arquivos as LA, fase8 as F
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')

def _arquivo(f, k):
    a = f.get(k)
    return a if a is not None and not isinstance(a, str) and getattr(a, 'filename', '') else None

def _link(s):
    s = str(s or '').strip()
    if s and not re.fullmatch(r'https?://[^\s<>"]{4,490}', s):
        raise ValueError('o link deve começar com https:// ou http://')
    return s

def _valor(s, rotulo):
    s = str(s or '').strip().replace('R$', '').replace(' ', '')
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        v = Decimal(s)
    except InvalidOperation:
        raise ValueError(f'{rotulo}: valor inválido (use 1.234,56)')
    if v < 0 or v > Decimal('99999999999999'):
        raise ValueError(f'{rotulo}: valor fora do limite')
    return v.quantize(Decimal('0.01'))

def _data(s, rotulo):
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        raise ValueError(f'{rotulo}: data inválida')

async def _guardar(o, arq):
    dados = await arq.read(LA.LIMITE + 1)
    if len(dados) > LA.LIMITE:
        raise ValueError('o arquivo passa de 40 MB')
    return await run_in_threadpool(LA.guardar, o, dados)

def _tela(request, u, aba, x=None, filtro=None):
    o = request.state.orgao; b = o['banco']
    if aba not in CV.TIPOS:
        raise HTTPException(404)
    tipo = CV.TIPOS[aba]
    hoje = date.today()
    ctx = dict(aba=aba, tipo=tipo, CV=CV, x=x, hoje=hoje, tam=LA.tamanho_txt, aceitos=LA.ACEITOS, tipos_leg=F.TIPOS_LEGISLACAO, exe=o['tipo'] == 'executivo')
    if x is None:
        filtro = filtro or {}
        do_ano = CV.listar(b, tipo, hoje.year)
        ctx.update(itens=CV.listar(b, tipo, filtro.get('ano'), filtro.get('situacao', ''), filtro.get('falta')), f=filtro,
                   n_ano=len(do_ano), n_falta=len([i for i in do_ano if i['falta']]), dec=CV.declaracoes(b).get(tipo, {}),
                   anos=list(range(hoje.year, hoje.year - 6, -1)), pntp=CV.pntp(b, tipo, hoje),
                   sug=CV.sugestoes(b) if tipo != 'Sem repasse' else [])
        if tipo == 'Recebido' and o['tipo'] == 'executivo':
            from . import credenciais as CR
            ctx.update(cgu=CR.situacao_orgao(b, 'cgu'),
                       coletas=db.todos(db.LOCAL, """SELECT DISTINCT ON (fonte) fonte, fim, ok, registros, mensagem FROM coletas
                                                    WHERE orgao_slug=%s AND fonte LIKE 'convenios:%%' ORDER BY fonte, id DESC""", (o['slug'],)))
    return T('convenios', request, u, **ctx)

def _rota(aba):
    def tela(request: Request, ano: int = 0, situacao: str = '', falta: int = 0):
        u = exige(request, 'editar')
        return _tela(request, u, aba, filtro=dict(ano=ano or None, situacao=situacao if situacao in ('vigentes', 'encerrados') else '', falta=bool(falta)))
    tela.__name__ = f'convenios_{aba.replace("-", "_")}'
    r.add_api_route(f'/convenios/{aba}', tela, methods=['GET'])
for _a in CV.TIPOS:
    _rota(_a)

@r.get('/convenios')
def inicio(request: Request):
    exige(request, 'editar')
    return ir('/admin/convenios/recebidos', '', request)

def _vazio(tipo):
    return {'id': None, 'tipo': tipo, 'fonte': 'manual', 'numero': '', 'ano': date.today().year, 'modalidade': '', 'parte': '', 'parte_cnpj': '', 'objeto': '',
            'obrigacoes': '', 'inicio': None, 'fim': None, 'situacao': '', 'valor_previsto': None, 'contrapartida': None, 'valor_realizado': None,
            'legislacao_id': None, 'link': '', 'documento': '', 'documento_tamanho': None, 'obs': '', 'editados': [], 'publicado': True,
            'aditivos': [], 'ato': None, 'falta': []}

@r.get('/convenios/novo/{aba}')
def novo(request: Request, aba: str, leg: int = 0):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    if aba not in CV.TIPOS:
        raise HTTPException(404)
    x = _vazio(CV.TIPOS[aba])
    if leg:
        a = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (leg,))
        if a:
            x.update(legislacao_id=a['id'], ato=a, ano=a['ano'] or x['ano'], objeto=a['ementa'] or '')
    return _tela(request, u, aba, x=x)

@r.get('/convenios/editar/{cid}')
def editar(request: Request, cid: int):
    u = exige(request, 'editar')
    x = CV.um(request.state.orgao['banco'], cid)
    if not x:
        raise HTTPException(404)
    return _tela(request, u, CV.ABA[x['tipo']], x=x)

@r.post('/convenios/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    aba = f.get('aba', '')
    if aba not in CV.TIPOS:
        raise HTTPException(400)
    tipo = CV.TIPOS[aba]
    cid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = CV.um(b, cid) if cid else None
    if cid and (not atual or atual['tipo'] != tipo):
        return ir(f'/admin/convenios/{aba}', 'Convênio não encontrado.', request)
    volta = f'/admin/convenios/editar/{cid}' if cid else f'/admin/convenios/novo/{aba}'
    guardados = []
    try:
        d = dict(numero=' '.join(str(f.get('numero') or '').split())[:60], modalidade=str(f.get('modalidade') or '')[:60],
                 parte=' '.join(str(f.get('parte') or '').split())[:200], parte_cnpj=re.sub(r'[^\d./-]', '', str(f.get('parte_cnpj') or ''))[:20],
                 objeto=str(f.get('objeto') or '').strip()[:4000], obrigacoes=str(f.get('obrigacoes') or '').strip()[:4000],
                 inicio=_data(f.get('inicio'), 'Início da vigência'), fim=_data(f.get('fim'), 'Fim da vigência'), situacao=str(f.get('situacao') or '').strip()[:60],
                 valor_previsto=_valor(f.get('valor_previsto'), 'Valor previsto'), contrapartida=_valor(f.get('contrapartida'), 'Contrapartida'),
                 valor_realizado=_valor(f.get('valor_realizado'), CV.REALIZADO.get(tipo, 'Valor')), link=_link(f.get('link')), obs=str(f.get('obs') or '').strip()[:2000],
                 publicado=f.get('publicado') == '1')
        try:
            d['ano'] = int(f.get('ano') or 0)
        except ValueError:
            d['ano'] = 0
        if not 1990 <= d['ano'] <= date.today().year + 1:
            raise ValueError('informe o ano do convênio')
        if not d['numero'] and (not atual or atual['fonte'] == 'manual'):
            raise ValueError('informe o número do convênio, termo ou ajuste')
        if not d['parte']:
            raise ValueError('informe ' + CV.PARTE[tipo].split(' (')[0].lower())
        if not d['objeto']:
            raise ValueError('informe o objeto')
        if d['inicio'] and d['fim'] and d['fim'] < d['inicio']:
            raise ValueError('o fim da vigência é anterior ao início')
        lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
        d['legislacao_id'] = lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None
        arq, dlink = _arquivo(f, 'documento_arquivo'), _link(f.get('documento_link'))
        if arq:
            d['documento'], d['documento_tamanho'] = await _guardar(o, arq)
            guardados.append(d['documento'])
        elif dlink:
            d['documento'], d['documento_tamanho'] = dlink, None
        elif f.get('remover_documento') == '1':
            d['documento'], d['documento_tamanho'] = '', None
        adt = None
        a_arq, a_link = _arquivo(f, 'adt_arquivo'), _link(f.get('adt_link'))
        a_desc = str(f.get('adt_descricao') or '').strip()[:2000]
        if a_desc or a_arq or a_link:
            if not a_desc:
                raise ValueError('descreva o que o aditivo muda')
            adt = dict(numero=' '.join(str(f.get('adt_numero') or '').split())[:60], data=_data(f.get('adt_data'), 'Data do aditivo'), descricao=a_desc, documento='', tamanho=None)
            if a_arq:
                adt['documento'], adt['tamanho'] = await _guardar(o, a_arq)
                guardados.append(adt['documento'])
            elif a_link:
                adt['documento'] = a_link
    except ValueError as e:
        for g in guardados:
            LA.apagar(o, g)
        return ir(volta, f'Não salvo: {e}.', request)
    if atual:
        if atual['fonte'] != 'manual':  # o que o órgão muda num registro coletado passa a valer sobre a fonte
            ed = set(atual['editados'] or [])
            for k in CV.CAMPOS:
                if k in d and str(d[k] if d[k] is not None else '') != str(atual[k] if atual[k] is not None else ''):
                    ed.add(k)
            d['editados'] = sorted(ed)
            if not d['numero']:
                d['numero'] = atual['numero']
        if 'documento' in d and atual['documento'] and d['documento'] != atual['documento']:
            LA.apagar(o, atual['documento'])
        db.exe(b, 'UPDATE convenios SET ' + ', '.join(f'{k}=%s' for k in d) + ' WHERE id=%s', (*d.values(), cid))
        for a in atual['aditivos']:
            if f.get(f"remover_aditivo_{a['id']}") == '1':
                db.exe(b, 'DELETE FROM convenio_aditivos WHERE id=%s', (a['id'],))
                LA.apagar(o, a['documento'])
    else:
        d.update(tipo=tipo, fonte='manual', criado_por=u['nome'])
        cid = db.exe(b, f"INSERT INTO convenios ({', '.join(d)}) VALUES ({', '.join(['%s'] * len(d))}) RETURNING id", tuple(d.values()))['id']
    if adt:
        db.exe(b, 'INSERT INTO convenio_aditivos (convenio_id, numero, data, descricao, documento, tamanho, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s)',
               (cid, adt['numero'], adt['data'], adt['descricao'], adt['documento'], adt['tamanho'], u['nome']))
    x = CV.um(b, cid)
    auditar(request, f"Convênios: {tipo.lower()} {x['numero']} {'editado' if atual else 'cadastrado'}")
    return ir(f'/admin/convenios/editar/{cid}', f"Convênio {x['numero']} salvo." + (f" Ainda falta: {', '.join(x['falta'])}." if x['falta'] else ''), request)

@r.post('/convenios/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = CV.um(b, int(f['id'])) if str(f.get('id') or '').isdigit() else None
    if not x:
        return ir('/admin/convenios', 'Convênio não encontrado.', request)
    aba = CV.ABA[x['tipo']]
    if x['fonte'] != 'manual':
        return ir(f"/admin/convenios/editar/{x['id']}", 'Este convênio vem de uma fonte pública e voltaria na próxima coleta: para tirá-lo do portal, desmarque “Publicar no portal”.', request)
    for a in x['aditivos']:
        LA.apagar(o, a['documento'])
    LA.apagar(o, x['documento'])
    db.exe(b, 'DELETE FROM convenios WHERE id=%s', (x['id'],))
    auditar(request, f"Convênios: {x['tipo'].lower()} {x['numero']} apagado")
    return ir(f'/admin/convenios/{aba}', f"Convênio {x['numero']} apagado.", request)

@r.post('/convenios/declarar')
async def declarar(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    aba = f.get('aba', '')
    if aba not in CV.TIPOS:
        raise HTTPException(400)
    tipo = CV.TIPOS[aba]
    try:
        ano = int(f.get('ano') or 0)
    except ValueError:
        ano = 0
    if not 1990 <= ano <= date.today().year:
        return ir(f'/admin/convenios/{aba}', 'Escolha o ano da declaração.', request)
    if f.get('retirar') == '1':
        CV.declarar(b, tipo, ano, '')
        auditar(request, f'Convênios: declaração de inexistência ({tipo.lower()}) de {ano} retirada')
        return ir(f'/admin/convenios/{aba}', f'Declaração de {ano} retirada.', request)
    texto = ' '.join(str(f.get('texto') or '').split())[:600] or f"Não houve {CV.TITULO[tipo].lower()} em {ano}."
    CV.declarar(b, tipo, ano, f"{texto} (declarado por {u['nome']} em {date.today():%d/%m/%Y})")
    auditar(request, f'Convênios: declaração de inexistência ({tipo.lower()}) de {ano}')
    return ir(f'/admin/convenios/{aba}', f'Declaração de {ano} publicada.', request)

@r.post('/convenios/cgu')
async def chave_cgu(request: Request):
    u = exige(request, 'config'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    from . import credenciais as CR
    if f.get('remover') == '1':
        CR.apagar_orgao(b, 'cgu')
        auditar(request, 'Convênios: chave da API da CGU removida')
        return ir('/admin/convenios/recebidos', 'Chave da CGU removida.', request)
    try:
        st = CR.salvar_orgao(b, 'cgu', f.get('chave'), u['nome'])
    except ValueError as e:
        return ir('/admin/convenios/recebidos', f'Não salvo: {e}.', request)
    except CR.SemChave:
        return ir('/admin/convenios/recebidos', 'Não salvo: o servidor está sem a chave de cifragem das credenciais (fale com o suporte).', request)
    auditar(request, f'Convênios: chave da API da CGU {st}')
    return ir('/admin/convenios/recebidos', f'Chave da CGU {st}. Os convênios federais entram na próxima coleta diária.', request)
