"""Painel — Renúncia de receitas (09/12/2026, PNTP 16.1 a 16.4; só Prefeitura). Abas Desonerações e Incentivo à cultura
e ao esporte. Regras em app/renuncias.py."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request, HTTPException
from . import db, renuncias as RN, fase8 as F
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
LINHAS_BEN = 5
ABAS = {'desoneracoes': '/admin/renuncias', 'incentivos': '/admin/renuncias/incentivos'}


def _b(request):
    if request.state.orgao['tipo'] != 'executivo':
        raise HTTPException(404, 'Renúncia de receitas é da Prefeitura.')
    return request.state.orgao['banco']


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
    if v < 0 or v > Decimal('999999999'):
        raise ValueError(f'{rotulo}: valor fora do limite')
    return v.quantize(Decimal('0.01'))


def _ano(s):
    a = int(s) if str(s or '').isdigit() else 0
    if not 2000 <= a <= RN.hoje().year + 1:
        raise ValueError('Ano inválido.')
    return a


def _ato(b, f):
    lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
    return lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None


def _doc(s):
    n = re.sub(r'\D', '', s or '')
    if s and len(n) not in (11, 14):
        raise ValueError('CPF ou CNPJ: use 11 ou 14 dígitos (ou deixe em branco).')
    return n


def _tela(request, u, aba, ano=None, x=None):
    b = _b(request)
    h = RN.hoje()
    anos = RN.anos(b)
    P = RN.pntp(b, h)
    ctx = dict(aba=aba, RN=RN, anos=anos, f_ano=ano, x=x, tipos_leg=F.TIPOS_LEGISLACAO, linhas_ben=LINHAS_BEN, ano_atual=h.year,
               pntp=P, p=P['16.4'] if aba == 'incentivos' else P['16.2'], dec=RN.declaracoes(b, aba),
               com=[a for a in anos if RN.tem_no_ano(b, aba, a)])
    if x is None:
        ctx['itens'] = RN.desoneracoes(b, ano) if aba == 'desoneracoes' else RN.incentivos(b, ano)
    return T('renuncias', request, u, **ctx)


@r.get('/renuncias')
def desoneracoes(request: Request, ano: int = 0):
    return _tela(request, exige(request, 'editar'), 'desoneracoes', ano or None)


@r.get('/renuncias/incentivos')
def incentivos(request: Request, ano: int = 0):
    return _tela(request, exige(request, 'editar'), 'incentivos', ano or None)


@r.get('/renuncias/{aba}/novo')
def novo(request: Request, aba: str):
    u = exige(request, 'editar')
    if aba not in ABAS:
        raise HTTPException(404)
    x = dict(id=None, ano=RN.hoje().year, beneficiarios=[], ato=None, area='Cultura')
    return _tela(request, u, aba, x=x)


@r.get('/renuncias/{aba}/editar/{xid}')
def editar(request: Request, aba: str, xid: int):
    u = exige(request, 'editar'); b = _b(request)
    if aba not in ABAS:
        raise HTTPException(404)
    xs = RN.desoneracoes(b, rid=xid) if aba == 'desoneracoes' else RN.incentivos(b, iid=xid)
    if not xs:
        raise HTTPException(404)
    return _tela(request, u, aba, x=xs[0])


@r.post('/renuncias/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); b = _b(request)
    aba = f.get('aba') if f.get('aba') in ABAS else 'desoneracoes'
    xid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    volta = ABAS[aba]
    try:
        ano = _ano(f.get('ano'))
        lid = _ato(b, f)
        fund = (f.get('fundamento') or '').strip()[:400]
        if aba == 'desoneracoes':
            ben = (f.get('beneficio') or '').strip()[:400]
            if not ben:
                raise ValueError('Descreva o benefício (ex.: isenção de IPTU para aposentados).')
            esp = f.get('especie') if f.get('especie') in RN.ESPECIES else ''
            trib = f.get('tributo') if f.get('tributo') in RN.TRIBUTOS else ''
            prev, real = _valor(f.get('previsto'), 'Valor previsto'), _valor(f.get('realizado'), 'Valor realizado')
            bens = []
            for i in range(60):
                nome = (f.get(f'bn_{i}') or '').strip()[:200]
                if not nome and not f.get(f'bd_{i}') and not f.get(f'bv_{i}'):
                    continue
                if not nome:
                    raise ValueError(f'Beneficiário {i + 1}: falta o nome.')
                bens.append((nome, _doc(f.get(f'bd_{i}')), _valor(f.get(f'bv_{i}'), f'Beneficiário {i + 1}')))
            v = (ano, esp, trib, ben, lid, fund, prev, real, (f.get('obs') or '').strip()[:1000])
            if xid:
                db.exe(b, """UPDATE renuncias SET ano=%s, especie=%s, tributo=%s, beneficio=%s, legislacao_id=%s, fundamento=%s, previsto=%s, realizado=%s, obs=%s,
                             alterado_em=now() WHERE id=%s""", v + (xid,))
                db.exe(b, 'DELETE FROM renuncia_beneficiarios WHERE renuncia_id=%s', (xid,))
            else:
                xid = db.um(b, """INSERT INTO renuncias (ano, especie, tributo, beneficio, legislacao_id, fundamento, previsto, realizado, obs, criado_por)
                                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""", v + (u['nome'],))['id']
            for i, (nome, doc, val) in enumerate(bens):
                db.exe(b, 'INSERT INTO renuncia_beneficiarios (renuncia_id, ordem, nome, documento, valor) VALUES (%s,%s,%s,%s,%s)', (xid, i, nome, doc, val))
        else:
            proj = (f.get('projeto') or '').strip()[:400]
            if not proj:
                raise ValueError('Informe o projeto aprovado.')
            area = f.get('area') if f.get('area') in RN.AREAS else 'Cultura'
            try:
                apr = date.fromisoformat(f['aprovado_em']) if f.get('aprovado_em') else None
            except ValueError:
                raise ValueError('Data de aprovação inválida.')
            v = (ano, area, proj, (f.get('beneficiario') or '').strip()[:200], _doc(f.get('documento')), _valor(f.get('valor_aprovado'), 'Valor aprovado'),
                 apr, lid, fund, (f.get('obs') or '').strip()[:1000])
            if xid:
                db.exe(b, """UPDATE incentivos_cultura SET ano=%s, area=%s, projeto=%s, beneficiario=%s, documento=%s, valor_aprovado=%s, aprovado_em=%s,
                             legislacao_id=%s, fundamento=%s, obs=%s, alterado_em=now() WHERE id=%s""", v + (xid,))
            else:
                db.exe(b, """INSERT INTO incentivos_cultura (ano, area, projeto, beneficiario, documento, valor_aprovado, aprovado_em, legislacao_id, fundamento, obs, criado_por)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", v + (u['nome'],))
    except ValueError as e:
        return ir(f"/admin/renuncias/{aba}/" + (f'editar/{xid}' if xid else 'novo'), str(e), request)
    tirou = str(ano) in RN.declaracoes(b, aba)
    if tirou:
        RN.retirar(b, aba, ano)
    auditar(request, f"Renúncia de receitas: {'alterou' if f.get('id') else 'cadastrou'} ({RN.LISTAS[aba]['um']} de {ano})")
    msg = 'Cadastro salvo.' + (f' A declaração de inexistência de {ano} foi retirada.' if tirou else '')
    if f.get('mais'):
        return ir(f'/admin/renuncias/{aba}/novo', msg, request)
    return ir(volta + f'?ano={ano}', msg, request)


@r.post('/renuncias/apagar')
async def apagar(request: Request):
    exige(request, 'editar'); f = await ler_form(request); b = _b(request)
    aba = f.get('aba') if f.get('aba') in ABAS else 'desoneracoes'
    xid = int(f['id']) if str(f.get('id') or '').isdigit() else 0
    db.exe(b, f"DELETE FROM {RN.LISTAS[aba]['tabela']} WHERE id=%s", (xid,))
    auditar(request, f"Renúncia de receitas: apagou {RN.LISTAS[aba]['um']} {xid}")
    return ir(ABAS[aba], 'Cadastro apagado.', request)


@r.post('/renuncias/declarar')
async def declarar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); b = _b(request)
    aba = f.get('aba') if f.get('aba') in ABAS else 'desoneracoes'
    volta = ABAS[aba]
    if f.get('retirar'):
        a = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
        RN.retirar(b, aba, a)
        auditar(request, f'Renúncia de receitas: declaração de inexistência ({aba}) de {a} retirada')
        return ir(volta, f'Declaração de {a} retirada.', request)
    anos = sorted((a for a in RN.anos(b) if f.get(f'ano_{a}')), reverse=True)
    if not anos:
        return ir(volta, 'Marque pelo menos um ano.', request)
    com = [a for a in anos if RN.tem_no_ano(b, aba, a)]
    if com:
        return ir(volta, f"Há cadastro em {', '.join(map(str, com))}: a declaração de inexistência não cabe nesse ano.", request)
    for a in anos:
        RN.declarar(b, aba, a, f.get('texto', ''), u['nome'])
    auditar(request, f"Renúncia de receitas: declaração de inexistência ({aba}) de {', '.join(map(str, anos))}")
    return ir(volta, f"Declaração publicada para {', '.join(map(str, anos))}.", request)


@r.post('/renuncias/conferir')
async def conferir(request: Request):
    exige(request, 'editar'); f = await ler_form(request); b = _b(request)
    aba = f.get('aba') if f.get('aba') in ABAS else 'desoneracoes'
    RN.conferir(b, aba)
    auditar(request, f'Renúncia de receitas: lista conferida ({aba})')
    return ir(ABAS[aba], 'Lista marcada como conferida hoje.', request)
