"""Painel — Julgamento das contas do Prefeito (16/12/2026; PNTP 11.3 e 11.4; só Prefeitura)."""
import re
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from . import contas_julgamento as CJ, legis_arquivos as LA, governantes as GV, config
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
VOLTA = '/admin/julgamento-contas'


def _o(request):
    o = request.state.orgao
    if o['tipo'] != 'executivo':
        raise HTTPException(404, 'O julgamento das contas do Prefeito é cadastrado pela Câmara no painel dela.')
    return o


def _data(s, rot):
    s = (s or '').strip()
    if not s:
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f'{rot}: data inválida')


def _link(s, rot):
    s = (s or '').strip()
    if s and not (s.startswith('https://') or s.startswith('http://') or LA.local(s)):
        raise ValueError(f'{rot}: use um endereço completo (https://…)')
    return s


@r.get('/julgamento-contas')
def tela(request: Request, id: int = 0, novo: str = ''):
    u = exige(request, 'editar'); o = _o(request); b = o['banco']
    x = CJ.um(b, id) if id else None
    if id and not x:
        raise HTTPException(404)
    hoje = config.hoje()
    return T('contas_julgamento', request, u, itens=CJ.listar(b), x=x, form=bool(x or novo), RES=CJ.RESULTADOS, PAR=CJ.PARECERES,
             prefeitos=GV.lista(b, 'prefeito'), anos=list(range(hoje.year - 1, 1988, -1)))


@r.post('/julgamento-contas')
async def salvar(request: Request):
    u = exige(request, 'editar'); o = _o(request); b = o['banco']
    f = await ler_form(request)
    cid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    if f.get('acao') == 'apagar' and cid:
        CJ.remover(b, cid)
        auditar(request, f'Julgamento das contas: exercício apagado (id {cid})')
        return ir(VOLTA, 'Exercício apagado.', request)
    try:
        ano = int(f.get('exercicio') or 0)
        if not 1989 <= ano <= config.hoje().year:
            raise ValueError('Exercício inválido.')
        ja = CJ.db.um(b, 'SELECT id FROM contas_prefeito WHERE exercicio=%s', (ano,))
        if ja and ja['id'] != cid:
            raise ValueError(f'O exercício {ano} já está cadastrado.')
        d = dict(exercicio=ano, resultado=f.get('resultado') if f.get('resultado') in CJ.RESULTADOS else '',
                 tce_processo=(f.get('tce_processo') or '')[:80], tce_parecer=f.get('tce_parecer') if f.get('tce_parecer') in CJ.PARECERES else '',
                 tce_data=_data(f.get('tce_data'), 'Data da decisão do TCESP'), tce_url=_link(f.get('tce_url'), 'Decisão do TCESP'),
                 decreto=(f.get('decreto') or '')[:120], decreto_data=_data(f.get('decreto_data'), 'Data do decreto'),
                 decreto_url=_link(f.get('decreto_url'), 'Decreto legislativo'), ata_url=_link(f.get('ata_url'), 'Ata da sessão'),
                 obs=(f.get('obs') or '')[:1000], governante_id=int(f['governante_id']) if str(f.get('governante_id') or '').isdigit() else None)
        for campo in ('tce', 'decreto', 'ata'):
            arq = f.get(f'{campo}_arquivo')
            if arq is not None and getattr(arq, 'filename', ''):
                dados = await arq.read(LA.LIMITE + 1)
                url, _ = LA.guardar(o, dados)
                d[f'{campo}_url'] = url
    except ValueError as e:
        return ir(VOLTA + (f'?id={cid}' if cid else '?novo=1'), f'Não salvo: {e}', request)
    novo = CJ.salvar(b, d, cid, u['nome'])
    auditar(request, f'Julgamento das contas: exercício {ano} salvo')
    return ir(VOLTA, f'Exercício {ano} salvo. Aparece em Transparência › Julgamento das contas e na galeria de prefeitos.', request)
