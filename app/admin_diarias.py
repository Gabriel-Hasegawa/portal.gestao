"""Painel — Diárias (09/12/2026, PNTP 7.1 e 7.2).

Prefeitura: aba Pagamentos (os que vêm do sistema contábil, com o que falta em cada um, o modelo de histórico para o
setor de empenho e o complemento à mão dos já pagos) e aba Tabela de valores. Câmara: a tela de lançamentos que já existia
(/admin/diarias) e a mesma aba Tabela de valores. A tabela tem vigência, a norma que a fixa (ato da Legislação do portal,
número da norma, documento ou link) e uma linha por cargo ou categoria, com os valores dentro do Estado, fora do Estado
e fora do país."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, config, diarias as DI, legis_arquivos as LA, fase8 as F
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
LINHAS_NOVAS = 4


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
    if v < 0 or v > Decimal('999999'):
        raise ValueError(f'{rotulo}: valor fora do limite')
    return v.quantize(Decimal('0.01'))


def _data(s, rotulo):
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        raise ValueError(f'{rotulo}: data inválida')


def _link(s):
    s = str(s or '').strip()
    if s and not re.fullmatch(r'https?://[^\s<>"]{4,490}', s):
        raise ValueError('o link deve começar com https:// ou http://')
    return s


def _exe(request):
    if request.state.orgao['tipo'] != 'executivo':
        raise HTTPException(404, 'Na Câmara, os lançamentos ficam em Diárias e verbas.')
    return request.state.orgao['banco']


def _abas(request, aba):
    exe = request.state.orgao['tipo'] == 'executivo'
    return [('/admin/diarias/pagamentos' if exe else '/admin/diarias', 'Pagamentos' if exe else 'Lançamentos', aba == 'pagamentos'),
            ('/admin/diarias/valores', 'Tabela de valores', aba == 'valores')]


# ---------------- 7.1: pagamentos (Prefeitura) ----------------
@r.get('/diarias/pagamentos')
def pagamentos(request: Request, ano: int = 0, mes: int = 0, falta: int = 0, q: str = ''):
    u = exige(request, 'editar'); b = _exe(request)
    hoje = config.hoje()
    ano = ano or hoje.year
    w, p = ['ano=%s'], [ano]
    if 1 <= mes <= 12:
        w.append('extract(month from data)=%s'); p.append(mes)
    q = ' '.join(q.split())[:80]
    if q:
        w.append('(favorecido ILIKE %s OR motivo ILIKE %s)'); p += [f'%{q}%'] * 2
    itens = db.todos(b, f"SELECT * FROM diarias WHERE {' AND '.join(w)} ORDER BY data DESC NULLS LAST, id DESC LIMIT 400", p)
    for i in itens:
        i['falta'] = DI.falta(i)
    if falta:
        itens = [i for i in itens if i['falta']]
    anos = [x['ano'] for x in db.todos(b, 'SELECT DISTINCT ano FROM diarias ORDER BY 1 DESC')] or [hoje.year]
    return T('diarias_exec', request, u, aba='pagamentos', abas=_abas(request, 'pagamentos'), DI=DI, itens=itens, rs=DI.resumo(b, hoje),
             f=dict(ano=ano, mes=mes, falta=bool(falta), q=q), anos=anos, hoje=hoje, x=None)


@r.get('/diarias/completar/{did}')
def completar(request: Request, did: int):
    u = exige(request, 'editar'); b = _exe(request)
    x = db.um(b, 'SELECT * FROM diarias WHERE id=%s', (did,))
    if not x:
        raise HTTPException(404)
    x['falta'] = DI.falta(x)
    x['comp'] = db.um(b, 'SELECT * FROM diarias_complemento WHERE chave=%s', (x['chave'],))
    return T('diarias_exec', request, u, aba='pagamentos', abas=_abas(request, 'pagamentos'), DI=DI, x=x, hoje=config.hoje())


@r.post('/diarias/completar')
async def completar_post(request: Request):
    u = exige(request, 'editar'); b = _exe(request)
    f = await ler_form(request)
    x = db.um(b, 'SELECT * FROM diarias WHERE id=%s', (int(f['id']),)) if str(f.get('id') or '').isdigit() else None
    if not x:
        return ir('/admin/diarias/pagamentos', 'Pagamento não encontrado.', request)
    volta = f"/admin/diarias/completar/{x['id']}"
    try:
        qt = str(f.get('quantidade') or '').strip().replace(',', '.')
        try:
            qt = Decimal(qt) if qt else None
        except InvalidOperation:
            raise ValueError('quantidade de diárias inválida')
        if qt is not None and not (Decimal('0.5') <= qt <= 365):
            raise ValueError('quantidade de diárias fora do limite')
        c = dict(cargo=' '.join(str(f.get('cargo') or '').split())[:120], quantidade=qt, saida=_data(f.get('saida'), 'Saída'), retorno=_data(f.get('retorno'), 'Retorno'),
                 destino=' '.join(str(f.get('destino') or '').split())[:200], finalidade=' '.join(str(f.get('finalidade') or '').split())[:600])
        if c['saida'] and c['retorno'] and c['retorno'] < c['saida']:
            raise ValueError('o retorno é anterior à saída')
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    if not any(v not in (None, '') for v in c.values()):
        db.exe(b, 'DELETE FROM diarias_complemento WHERE chave=%s', (x['chave'],))
    else:
        db.exe(b, f"""INSERT INTO diarias_complemento (chave, {', '.join(c)}, por) VALUES (%s, {', '.join(['%s'] * len(c))}, %s)
                      ON CONFLICT (chave) DO UPDATE SET {', '.join(f'{k}=EXCLUDED.{k}' for k in c)}, por=EXCLUDED.por, em=now()""", (x['chave'], *c.values(), u['nome']))
        DI.completar(b, x['ano'])
    auditar(request, f"Diárias: pagamento {x['empenho']} completado")
    y = db.um(b, 'SELECT * FROM diarias WHERE id=%s', (x['id'],))
    fl = DI.falta(y)
    return ir('/admin/diarias/pagamentos?falta=1', f"Pagamento {x['empenho']} salvo." + (f" Ainda falta: {', '.join(fl)}." if fl else ' Completo.'), request)


# ---------------- 7.2: tabela de valores (Prefeitura e Câmara) ----------------
@r.get('/diarias/valores')
def valores(request: Request, editar: int = 0, novo: int = 0):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    hoje = config.hoje()
    xs = DI.tabelas(b)
    x = None
    if editar:
        x = DI.tabela(b, editar)
        if not x:
            raise HTTPException(404)
    elif novo:
        base = xs[0] if xs else None  # nova tabela parte da última (muda só o que mudou)
        x = dict(id=None, inicio=None, fim=None, legislacao_id=None, ato=None, norma='', documento='', documento_tamanho=None, obs='',
                 valores=[dict(v, id=None) for v in (base['valores'] if base else [])],
                 simples=[dict(v, id=None) for v in (base['simples'] if base else [])],
                 simples_titulo=base['simples_titulo'] if base else '', simples_col1=base['simples_col1'] if base else 'Sem pernoite',
                 simples_col2=base['simples_col2'] if base else 'Com pernoite')
    return T('diarias_exec', request, u, aba='valores', abas=_abas(request, 'valores'), DI=DI, tabelas=xs, x=x, hoje=hoje, novas=LINHAS_NOVAS,
             vig=DI.vigente_em(xs, hoje), pntp=DI.pntp_72(b, hoje), tam=LA.tamanho_txt, aceitos=LA.ACEITOS, tipos_leg=F.TIPOS_LEGISLACAO)


@r.post('/diarias/valores/salvar')
async def valores_salvar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    tid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = DI.tabela(b, tid) if tid else None
    if tid and not atual:
        return ir('/admin/diarias/valores', 'Tabela não encontrada.', request)
    volta = f'/admin/diarias/valores?editar={tid}' if tid else '/admin/diarias/valores?novo=1'
    guardado = None
    try:
        d = dict(inicio=_data(f.get('inicio'), 'Início da vigência'), fim=_data(f.get('fim'), 'Fim da vigência'),
                 norma=' '.join(str(f.get('norma') or '').split())[:200], obs=str(f.get('obs') or '').strip()[:1000],
                 legislacao_link=_link(f.get('legislacao_link')))  # 16/12/2026: link da legislação que fixa os valores
        if not d['inicio']:
            raise ValueError('informe desde quando a tabela vale')
        if d['fim'] and d['fim'] < d['inicio']:
            raise ValueError('o fim da vigência é anterior ao início')
        lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
        d['legislacao_id'] = lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None
        linhas = []
        for k in sorted({m.group(1) for m in (re.match(r'cat_(\d+)$', c) for c in f.keys()) if m}, key=int):
            cat = ' '.join(str(f.get(f'cat_{k}') or '').split())[:160]
            vs = [_valor(f.get(f'{p}_{k}'), f'{rot} ({cat or "linha " + k})') for p, rot in (('de', 'Dentro do Estado'), ('fe', 'Fora do Estado'), ('fp', 'Fora do país'))]
            ob = ' '.join(str(f.get(f'ob_{k}') or '').split())[:300]
            if not cat and not any(v is not None for v in vs):
                continue
            if not cat:
                raise ValueError('dê o nome do cargo ou da categoria de cada linha com valores')
            if all(v is None for v in vs):
                raise ValueError(f'informe ao menos um valor para {cat}')
            linhas.append((cat, *vs, ob))
        # 09/12/2026: tabela como está na norma (opcional): código, local ou distância e dois valores
        simples = []
        for k in sorted({m.group(1) for m in (re.match(r'sd_(\d+)$', c) for c in f.keys()) if m}, key=int):
            cod = ' '.join(str(f.get(f'sc_{k}') or '').split())[:20]
            dsc = ' '.join(str(f.get(f'sd_{k}') or '').split())[:200]
            v1 = _valor(f.get(f's1_{k}'), f'valor 1 ({dsc or "linha " + k})')
            v2 = _valor(f.get(f's2_{k}'), f'valor 2 ({dsc or "linha " + k})')
            sob = ' '.join(str(f.get(f'so_{k}') or '').split())[:300]
            if not dsc and v1 is None and v2 is None and not cod:
                continue
            if not dsc:
                raise ValueError('na tabela da norma, escreva o local ou a distância de cada linha com valores')
            if v1 is None and v2 is None:
                raise ValueError(f'na tabela da norma, informe ao menos um valor para {dsc}')
            simples.append((cod, dsc, v1, v2, sob))
        d['simples_titulo'] = ' '.join(str(f.get('simples_titulo') or '').split())[:200]
        d['simples_col1'] = ' '.join(str(f.get('simples_col1') or '').split())[:60] or 'Sem pernoite'
        d['simples_col2'] = ' '.join(str(f.get('simples_col2') or '').split())[:60] or 'Com pernoite'
        if not linhas and not simples and not d['legislacao_link']:  # 16/12/2026: só o link da legislação também vale
            raise ValueError('informe ao menos uma linha de valores (na tabela completa ou na tabela como está na norma) ou o link da legislação')
        arq = f.get('documento_arquivo')
        arq = arq if arq is not None and not isinstance(arq, str) and getattr(arq, 'filename', '') else None
        dlink = _link(f.get('documento_link'))
        if arq:
            dados = await arq.read(LA.LIMITE + 1)
            if len(dados) > LA.LIMITE:
                raise ValueError('o arquivo passa de 40 MB')
            d['documento'], d['documento_tamanho'] = guardado = await run_in_threadpool(LA.guardar, o, dados)
        elif dlink:
            d['documento'], d['documento_tamanho'] = dlink, None
        elif f.get('remover_documento') == '1':
            d['documento'], d['documento_tamanho'] = '', None
    except ValueError as e:
        if guardado:
            LA.apagar(o, guardado[0])
        return ir(volta, f'Não salvo: {e}.', request)
    if atual:
        if 'documento' in d and atual['documento'] and d['documento'] != atual['documento']:
            LA.apagar(o, atual['documento'])
        db.exe(b, 'UPDATE diarias_tabelas SET ' + ', '.join(f'{k}=%s' for k in d) + ', alterado_em=now() WHERE id=%s', (*d.values(), tid))
        db.exe(b, 'DELETE FROM diarias_valores WHERE tabela_id=%s', (tid,))
        db.exe(b, 'DELETE FROM diarias_simples WHERE tabela_id=%s', (tid,))
    else:
        d['criado_por'] = u['nome']
        tid = db.exe(b, f"INSERT INTO diarias_tabelas ({', '.join(d)}) VALUES ({', '.join(['%s'] * len(d))}) RETURNING id", tuple(d.values()))['id']
        # a tabela anterior sem fim passa a terminar na véspera da nova
        db.exe(b, "UPDATE diarias_tabelas SET fim=%s - 1 WHERE id<>%s AND fim IS NULL AND inicio < %s", (d['inicio'], tid, d['inicio']))
    for i, (cat, de, fe, fp, ob) in enumerate(linhas):
        db.exe(b, 'INSERT INTO diarias_valores (tabela_id, ordem, categoria, dentro_estado, fora_estado, fora_pais, obs) VALUES (%s,%s,%s,%s,%s,%s,%s)', (tid, i, cat, de, fe, fp, ob))
    for i, (cod, dsc, v1, v2, sob) in enumerate(simples):
        db.exe(b, 'INSERT INTO diarias_simples (tabela_id, ordem, codigo, descricao, valor1, valor2, obs) VALUES (%s,%s,%s,%s,%s,%s,%s)', (tid, i, cod, dsc, v1, v2, sob))
    x = DI.tabela(b, tid)
    fl = DI.falta_tabela(x)
    auditar(request, f"Diárias: tabela de valores desde {x['inicio']:%d/%m/%Y} {'editada' if atual else 'cadastrada'}")
    return ir('/admin/diarias/valores', f"Tabela de valores desde {x['inicio']:%d/%m/%Y} salva." + (f" Ainda falta: {', '.join(fl)}." if fl else ''), request)


@r.post('/diarias/valores/apagar')
async def valores_apagar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = DI.tabela(b, int(f['id'])) if str(f.get('id') or '').isdigit() else None
    if not x:
        return ir('/admin/diarias/valores', 'Tabela não encontrada.', request)
    LA.apagar(o, x['documento'])
    db.exe(b, 'DELETE FROM diarias_tabelas WHERE id=%s', (x['id'],))
    auditar(request, f"Diárias: tabela de valores desde {x['inicio']:%d/%m/%Y} apagada")
    return ir('/admin/diarias/valores', 'Tabela apagada.', request)
