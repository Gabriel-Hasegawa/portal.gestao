"""Painel — Pessoal (09/12/2026, PNTP 6.1 a 6.5): abas Estagiários, Terceirizados e Folha de pagamento.

Estagiários e terceirizados não existem na API do sistema de folha: o órgão cadastra cada um (com os campos que o PNTP
exige), confere a lista todo mês (“A lista está em dia”) e, no ano em que não houver nenhum, publica a declaração de
inexistência, que o portal mostra no lugar da lista para aquele ano. A aba Folha mostra o que veio do sistema de folha."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request, HTTPException
from . import db, pessoal as PS, config
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')


def _data(s, rotulo):
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        raise ValueError(f'{rotulo}: data inválida')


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
    if v < 0 or v > Decimal('9999999'):
        raise ValueError(f'{rotulo}: valor fora do limite')
    return v.quantize(Decimal('0.01'))


def _tela(request, u, aba, x=None, filtro=None):
    b = request.state.orgao['banco']
    hoje = config.hoje()
    ctx = dict(aba=aba, PS=PS, x=x, hoje=hoje, anos=list(range(hoje.year, hoje.year - 6, -1)), exe=request.state.orgao['tipo'] == 'executivo')
    if aba == 'folha':
        ua, um_ = PS.ultimo_mes(b)
        _, _, cargos = PS.padrao(b)
        ctx.update(cob=PS.cobertura(b, hoje.year - 4), ult=(ua, um_), n_cargos=len(cargos), sem_valor=sum(1 for c in cargos if c['valor_inicial'] is None),
                   coletas=db.todos(db.LOCAL, """SELECT fim, ok, registros, mensagem FROM coletas WHERE orgao_slug=%s AND fonte='fiorilli:servidores'
                                                 ORDER BY id DESC LIMIT 1""", (request.state.orgao['slug'],)))
    elif x is None:
        filtro = filtro or {}
        do_ano = PS.listar(b, aba, hoje.year)
        ctx.update(itens=PS.listar(b, aba, filtro.get('ano'), filtro.get('falta')), f=filtro, n_ano=len(do_ano), n_falta=len([i for i in do_ano if i['falta']]),
                   dec=PS.declaracoes(b, aba), conferido=PS.conferido(b, aba), pntp=PS.pntp(b, aba, hoje))
    return T('pessoal', request, u, **ctx)


def _rota(aba):
    def tela(request: Request, ano: int = 0, falta: int = 0):
        u = exige(request, 'editar')
        return _tela(request, u, aba, filtro=dict(ano=ano or None, falta=bool(falta)))
    tela.__name__ = f'pessoal_{aba}'
    r.add_api_route(f'/pessoal/{aba}', tela, methods=['GET'])
for _a in PS.LISTAS:
    _rota(_a)


@r.get('/pessoal/folha')
def folha(request: Request):
    u = exige(request, 'editar')
    return _tela(request, u, 'folha')


@r.get('/pessoal')
def inicio(request: Request):
    exige(request, 'editar')
    return ir('/admin/pessoal/estagiarios', '', request)


# ---------------- 16/12/2026: cargos e referências pela lei (PNTP 6.3) ----------------
from . import padrao_leis as PL

def _so_prefeitura(request):
    if request.state.orgao['tipo'] != 'executivo':
        raise HTTPException(404)

@r.get('/pessoal/cargos')
def cargos(request: Request):
    u = exige(request, 'editar'); _so_prefeitura(request); b = request.state.orgao['banco']
    return T('pessoal_cargos', request, u, itens=PL.cargos(b), texto=PL.como_texto(b), leis=PL.leis(b), vinculos=PL.VINCULOS)

@r.post('/pessoal/cargos')
async def cargos_post(request: Request):
    u = exige(request, 'editar'); _so_prefeitura(request); b = request.state.orgao['banco']
    f = await ler_form(request)
    volta = '/admin/pessoal/cargos'
    acao = f.get('acao')
    if acao == 'lei':
        from . import fase8 as F
        lid = F.localizar(b, f.get('lei') or '')
        if not lid:
            return ir(volta, f"Não marcada: “{(f.get('lei') or '').strip()}” não está na Legislação (escreva como Lei 909/2026).", request)
        PL.marcar(b, lid, True)
        auditar(request, f"Padrão remuneratório: lei {f.get('lei')} marcada como alteração salarial")
        return ir(volta, 'Lei marcada como alteração salarial.', request)
    if acao == 'desmarcar':
        lid = int(f['id']) if str(f.get('id') or '').isdigit() else 0
        PL.marcar(b, lid, False)
        return ir(volta, 'Lei retirada da lista.', request)
    if acao != 'salvar':
        raise HTTPException(400)
    try:
        linhas = PL.ler(b, f.get('cargos') or '')
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    PL.gravar(b, linhas, u['nome'])
    if linhas:
        from . import sistemas as SIS
        SIS.manter_excecao(b, 'padrao')  # com a transparência só externa, a página continua no portal
    auditar(request, f'Padrão remuneratório: {len(linhas)} cargos salvos')
    sem = sum(1 for x in linhas if x['ato'] and not x['legislacao_id'])
    return ir(volta, f'{len(linhas)} cargo(s) salvo(s).' + (f' {sem} lei(s) citada(s) não estão na Legislação: aparecem sem link.' if sem else ''), request)


@r.get('/pessoal/novo/{aba}')
def novo(request: Request, aba: str):
    u = exige(request, 'editar')
    if aba not in PS.LISTAS:
        raise HTTPException(404)
    return _tela(request, u, aba, x={'id': None, 'falta': [], **{k: None for k in PS.LISTAS[aba]['campos']}})


@r.get('/pessoal/editar/{aba}/{xid}')
def editar(request: Request, aba: str, xid: int):
    u = exige(request, 'editar')
    if aba not in PS.LISTAS:
        raise HTTPException(404)
    x = PS.um(request.state.orgao['banco'], aba, xid)
    if not x:
        raise HTTPException(404)
    return _tela(request, u, aba, x=x)


@r.post('/pessoal/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    aba = f.get('aba', '')
    if aba not in PS.LISTAS:
        raise HTTPException(400)
    L = PS.LISTAS[aba]
    xid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    if xid and not PS.um(b, aba, xid):
        return ir(f'/admin/pessoal/{aba}', 'Cadastro não encontrado.', request)
    volta = f'/admin/pessoal/editar/{aba}/{xid}' if xid else f'/admin/pessoal/novo/{aba}'
    try:
        txt = lambda k, n: ' '.join(str(f.get(k) or '').split())[:n]
        d = dict(nome=txt('nome', 200), lotacao=txt('lotacao', 200), inicio=_data(f.get('inicio'), 'Início'), fim=_data(f.get('fim'), 'Término'),
                 obs=str(f.get('obs') or '').strip()[:1000])
        if aba == 'estagiarios':
            ch = str(f.get('carga_horaria') or '').strip()
            if ch and not (ch.isdigit() and 1 <= int(ch) <= 44):
                raise ValueError('carga horária: informe as horas por semana (1 a 44)')
            d.update(instituicao=txt('instituicao', 200), curso=txt('curso', 200), carga_horaria=int(ch) if ch else None,
                     bolsa=_valor(f.get('bolsa'), 'Bolsa'), desligamento=_data(f.get('desligamento'), 'Desligamento'))
        else:
            d.update(funcao=txt('funcao', 200), empresa=txt('empresa', 200), empresa_cnpj=re.sub(r'[^\d./-]', '', str(f.get('empresa_cnpj') or ''))[:20],
                     contrato=txt('contrato', 60))
        if not d['nome']:
            raise ValueError('informe o nome completo')
        if not d['inicio']:
            raise ValueError('informe a data de início (contratação)')
        if d['fim'] and d['fim'] < d['inicio']:
            raise ValueError('o término é anterior ao início')
        if aba == 'terceirizados' and not (d['funcao'] and d['empresa']):
            raise ValueError('informe a função e a empresa empregadora')
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    d['ano'] = d['inicio'].year
    if xid:
        db.exe(b, f"UPDATE {L['tabela']} SET " + ', '.join(f'{k}=%s' for k in d) + ', coletado_em=now() WHERE id=%s', (*d.values(), xid))
    else:
        d['criado_por'] = u['nome']
        xid = db.exe(b, f"INSERT INTO {L['tabela']} ({', '.join(d)}) VALUES ({', '.join(['%s'] * len(d))}) RETURNING id", tuple(d.values()))['id']
    auditar(request, f"Pessoal: {L['um']} {d['nome']} {'editado' if f.get('id') else 'cadastrado'}")
    if f.get('mais') == '1':
        return ir(f'/admin/pessoal/novo/{aba}', f"{d['nome']} salvo. Cadastre o próximo.", request)
    return ir(f'/admin/pessoal/{aba}', f"{d['nome']} salvo.", request)


@r.post('/pessoal/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    aba = f.get('aba', '')
    if aba not in PS.LISTAS or not str(f.get('id') or '').isdigit():
        raise HTTPException(400)
    x = PS.um(b, aba, int(f['id']))
    if x:
        db.exe(b, f"DELETE FROM {PS.LISTAS[aba]['tabela']} WHERE id=%s", (x['id'],))
        auditar(request, f"Pessoal: {PS.LISTAS[aba]['um']} {x['nome']} apagado")
    return ir(f'/admin/pessoal/{aba}', 'Cadastro apagado.' if x else 'Cadastro não encontrado.', request)


@r.post('/pessoal/declarar')
async def declarar(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    aba = f.get('aba', '')
    if aba not in PS.LISTAS:
        raise HTTPException(400)
    L = PS.LISTAS[aba]
    try:
        ano = int(f.get('ano') or 0)
    except ValueError:
        ano = 0
    hoje = config.hoje()
    if not 1990 <= ano <= hoje.year:
        return ir(f'/admin/pessoal/{aba}', 'Escolha o ano da declaração.', request)
    if f.get('retirar') == '1':
        PS.declarar(b, aba, ano, '')
        auditar(request, f"Pessoal: declaração de inexistência de {L['titulo'].lower()} de {ano} retirada")
        return ir(f'/admin/pessoal/{aba}', f'Declaração de {ano} retirada.', request)
    if PS.listar(b, aba, ano):
        return ir(f'/admin/pessoal/{aba}', f"Há {L['titulo'].lower()} cadastrados em {ano}: a declaração de inexistência não cabe nesse ano.", request)
    ate = f' até {hoje:%d/%m/%Y}' if ano == hoje.year else ''
    texto = ' '.join(str(f.get('texto') or '').split())[:600] or f"Não houve {L['titulo'].lower()} no órgão em {ano}{ate}."
    PS.declarar(b, aba, ano, f"{texto} (declarado por {u['nome']} em {hoje:%d/%m/%Y})")
    if ano == hoje.year:
        PS.conferir(b, aba, hoje)
    auditar(request, f"Pessoal: declaração de inexistência de {L['titulo'].lower()} de {ano}")
    return ir(f'/admin/pessoal/{aba}', f'Declaração de {ano} publicada.', request)


@r.post('/pessoal/conferir')
async def conferir(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    aba = f.get('aba', '')
    if aba not in PS.LISTAS:
        raise HTTPException(400)
    hoje = config.hoje()
    PS.conferir(b, aba, hoje)
    d = PS.declaracao(b, aba, hoje.year)
    if d and not PS.listar(b, aba, hoje.year):  # declaração do ano: renova a data
        PS.declarar(b, aba, hoje.year, re.sub(r' até \d{2}/\d{2}/\d{4}', f' até {hoje:%d/%m/%Y}', d.split(' (declarado por')[0]) + f" (conferido por {u['nome']} em {hoje:%d/%m/%Y})")
    auditar(request, f"Pessoal: lista de {PS.LISTAS[aba]['titulo'].lower()} conferida")
    return ir(f'/admin/pessoal/{aba}', f'Lista marcada como em dia em {hoje:%d/%m/%Y}.', request)
