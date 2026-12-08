"""Painel — Planejamento e LRF (08/12/2026): um menu com abas PPA, LDO, LOA, RREO e RGF.

PPA, LDO e LOA: período, ato legal (da Legislação do portal ou descrito), alterações e anexos; sugestões tiradas da
Legislação, que podem ser cadastradas de uma vez. RREO e RGF: os períodos lidos do Siconfi e o relatório completo (PDF) de
cada período, opcional. A Câmara só tem a aba RGF (o PPA, a LDO, a LOA e o RREO são do Executivo)."""
import re
from datetime import date
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, planejamento as PL, legis_arquivos as LA, fase8 as F
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
ABAS = ['ppa', 'ldo', 'loa', 'rreo', 'rgf']
NOVOS = 3

def _abas(o):
    return ABAS if o['tipo'] == 'executivo' else ['rgf']

def _arquivo(f, k):
    a = f.get(k)
    return a if a is not None and not isinstance(a, str) and getattr(a, 'filename', '') else None

def _link(s):
    s = str(s or '').strip()
    if s and not re.fullmatch(r'https?://[^\s<>"]{4,490}', s):
        raise ValueError('o link do documento deve começar com https:// ou http://')
    return s

def _tela(request, u, aba, x=None, novo=False):
    o = request.state.orgao; b = o['banco']
    if aba not in _abas(o):
        raise HTTPException(404)
    ctx = dict(aba=aba, abas=_abas(o), P=PL, x=x, novo=novo, hoje=date.today(), tam=LA.tamanho_txt, aceitos=LA.ACEITOS, novos=NOVOS)
    if aba in PL.TIPOS:
        ctx.update(itens=PL.listar(b, aba), sug=PL.sugestoes(b, aba), vig=PL.vigente(b, aba, date.today().year), tipos_leg=F.TIPOS_LEGISLACAO)
    else:
        dem = aba.upper()
        ctx.update(dem=dem, pers=PL.periodos(b, dem), devido=PL.ultimo_devido(dem, date.today()))
    return T('planejamento', request, u, **ctx)

def _rota(aba):
    def tela(request: Request):
        u = exige(request, 'editar')
        return _tela(request, u, aba)
    tela.__name__ = f'planejamento_{aba}'
    r.add_api_route(f'/planejamento/{aba}', tela, methods=['GET'])
for _a in ABAS:
    _rota(_a)

@r.get('/planejamento')
def inicio(request: Request):
    exige(request, 'editar')
    return ir('/admin/planejamento/' + _abas(request.state.orgao)[0], '', request)

@r.get('/planejamento/novo/{tipo}')
def novo(request: Request, tipo: str, leg: int = 0):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    if tipo not in PL.TIPOS:
        raise HTTPException(404)
    x = {'id': None, 'tipo': tipo, 'ano_inicio': None, 'ano_fim': None, 'legislacao_id': None, 'ato': '', 'ato_data': None, 'obs': '',
         'ato_leg': None, 'alteracoes': [], 'anexos': []}
    if leg:
        a = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (leg,))
        if a:
            per = PL.anos_de(a['ementa'], tipo) or (None, None)
            x.update(legislacao_id=a['id'], ato_leg=a, ano_inicio=per[0], ano_fim=per[1], ato_data=a['data'])
    return _tela(request, u, tipo, x=x, novo=True)

@r.get('/planejamento/editar/{pid}')
def editar(request: Request, pid: int):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    x = PL.um(b, pid)
    if not x:
        raise HTTPException(404)
    return _tela(request, u, x['tipo'], x=x)

@r.post('/planejamento/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    f = await ler_form(request)
    tipo = f.get('tipo', '')
    if tipo not in PL.TIPOS:
        raise HTTPException(400)
    pid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = PL.um(b, pid) if pid else None
    if pid and not atual:
        return ir(f'/admin/planejamento/{tipo}', 'Cadastro não encontrado.', request)
    volta = f'/admin/planejamento/editar/{pid}' if pid else f'/admin/planejamento/novo/{tipo}'
    novos = []
    try:
        ini = int(f.get('ano_inicio') or 0)
        if not 1990 <= ini <= date.today().year + 5:
            raise ValueError('informe o ano ' + ('de início do PPA' if tipo == 'ppa' else 'do exercício'))
        fim = int(f.get('ano_fim') or 0) if tipo == 'ppa' else ini
        if tipo == 'ppa' and fim - ini != 3:
            raise ValueError('o PPA vale por quatro anos (ex.: 2026 a 2029)')
        lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
        if lid and not db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)):
            lid = None
        ato = ' '.join(str(f.get('ato') or '').split())[:200]
        if not lid and not ato:
            raise ValueError('escolha o ato na Legislação do portal ou descreva o ato legal (ex.: Lei nº 902, de 10/12/2025)')
        ato_data = date.fromisoformat(f['ato_data']) if f.get('ato_data') else None
        obs = str(f.get('obs') or '').strip()[:2000]
        dup = db.um(b, 'SELECT id FROM planejamento WHERE tipo=%s AND ano_inicio=%s AND id<>%s', (tipo, ini, pid or 0))
        if dup:
            raise ValueError(f"já existe {PL.CURTO[tipo]} cadastrado para {ini}")
        for i in range(1, NOVOS + 1):
            arq, link = _arquivo(f, f'novo_arquivo_{i}'), _link(f.get(f'novo_link_{i}'))
            if arq or link:
                novos.append(dict(titulo=' '.join(str(f.get(f'novo_titulo_{i}') or '').split())[:200] or 'Anexo', arq=arq, link=link))
        for n in novos:
            if n['arq']:
                dados = await n['arq'].read(LA.LIMITE + 1)
                if len(dados) > LA.LIMITE:
                    raise ValueError(f"o arquivo “{n['titulo']}” passa de 40 MB")
                n['url'], n['tamanho'] = await run_in_threadpool(LA.guardar, o, dados)
            else:
                n['url'], n['tamanho'] = n['link'], None
    except ValueError as e:
        for n in novos:
            if n.get('tamanho') is not None:
                LA.apagar(o, n['url'])
        return ir(volta, f'Não salvo: {e}.', request)
    campos = dict(tipo=tipo, ano_inicio=ini, ano_fim=fim, legislacao_id=lid, ato=ato, ato_data=ato_data, obs=obs)
    if atual:
        db.exe(b, 'UPDATE planejamento SET ' + ', '.join(f'{k}=%s' for k in campos) + ', atualizado_em=now() WHERE id=%s', (*campos.values(), pid))
        for a in atual['anexos']:
            if f.get(f"remover_anexo_{a['id']}") == '1':
                db.exe(b, 'DELETE FROM planejamento_anexos WHERE id=%s', (a['id'],))
                LA.apagar(o, a['url'])
        for a in atual['alteracoes']:
            if f.get(f"remover_alt_{a['id']}") == '1':
                db.exe(b, 'DELETE FROM planejamento_atos WHERE planejamento_id=%s AND legislacao_id=%s', (pid, a['id']))
    else:
        campos['criado_por'] = u['nome']
        pid = db.exe(b, f"INSERT INTO planejamento ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))['id']
    alt = int(f['alt_legislacao_id']) if str(f.get('alt_legislacao_id') or '').isdigit() else None
    if alt and alt != lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (alt,)):
        db.exe(b, 'INSERT INTO planejamento_atos (planejamento_id, legislacao_id) VALUES (%s,%s) ON CONFLICT DO NOTHING', (pid, alt))
    for n in novos:
        db.exe(b, 'INSERT INTO planejamento_anexos (planejamento_id, titulo, url, tamanho, criado_por) VALUES (%s,%s,%s,%s,%s)', (pid, n['titulo'], n['url'], n['tamanho'], u['nome']))
    x = PL.um(b, pid)
    auditar(request, f"Planejamento: {PL.CURTO[tipo]} {x['periodo_txt']} {'editado' if atual else 'cadastrado'}")
    return ir(f'/admin/planejamento/editar/{pid}', f"{PL.CURTO[tipo]} {x['periodo_txt']} salvo." + ('' if x['documento'] else ' Falta o documento: escolha o ato da Legislação com o PDF ou anexe o arquivo.'), request)

@r.post('/planejamento/sugestoes')
async def cadastrar_sugestoes(request: Request):
    """Cadastra de uma vez as sugestões da Legislação que têm o período na ementa."""
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    f = await ler_form(request)
    tipo = f.get('tipo', '')
    if tipo not in PL.TIPOS:
        raise HTTPException(400)
    n = 0
    for s in PL.sugestoes(b, tipo, limite=200):
        if not s['periodo'] or (tipo == 'ppa' and s['periodo'][1] - s['periodo'][0] != 3):
            continue
        if db.um(b, 'SELECT 1 x FROM planejamento WHERE tipo=%s AND ano_inicio=%s', (tipo, s['periodo'][0])):
            continue
        db.exe(b, 'INSERT INTO planejamento (tipo, ano_inicio, ano_fim, legislacao_id, ato_data, criado_por) VALUES (%s,%s,%s,%s,%s,%s)',
               (tipo, s['periodo'][0], s['periodo'][1], s['id'], s['data'], u['nome']))
        n += 1
    auditar(request, f'Planejamento: {n} {PL.CURTO[tipo]} cadastrado(s) a partir da Legislação')
    return ir(f'/admin/planejamento/{tipo}', f'{n} cadastro(s) criado(s) a partir da Legislação. Confira os períodos e inclua as alterações e os anexos, se houver.' if n else
              'Nenhuma sugestão com o período na ementa: cadastre pelo botão “Cadastrar”.', request)

@r.post('/planejamento/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = PL.um(b, int(f['id'])) if str(f.get('id') or '').isdigit() else None
    if not x:
        return ir('/admin/planejamento', 'Cadastro não encontrado.', request)
    for a in x['anexos']:
        LA.apagar(o, a['url'])
    db.exe(b, 'DELETE FROM planejamento WHERE id=%s', (x['id'],))
    auditar(request, f"Planejamento: {PL.CURTO[x['tipo']]} {x['periodo_txt']} apagado")
    return ir(f"/admin/planejamento/{x['tipo']}", f"{PL.CURTO[x['tipo']]} {x['periodo_txt']} apagado (o ato continua na Legislação).", request)

@r.post('/planejamento/lrf')
async def lrf(request: Request):
    """Relatório completo (PDF) de um período do RREO ou do RGF: incluir ou remover."""
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    dem = f.get('dem', '')
    aba = dem.lower()
    if aba not in _abas(o) or aba not in PL.LRF:
        raise HTTPException(400)
    volta = f'/admin/planejamento/{aba}'
    if str(f.get('remover') or '').isdigit():
        a = db.um(b, 'SELECT * FROM planejamento_anexos WHERE id=%s AND planejamento_id IS NULL AND demonstrativo=%s', (int(f['remover']), dem))
        if a:
            db.exe(b, 'DELETE FROM planejamento_anexos WHERE id=%s', (a['id'],))
            LA.apagar(o, a['url'])
            auditar(request, f"{dem}: relatório do {PL.nome_periodo(dem, a['periodo'])} de {a['ano']} removido")
        return ir(volta, 'Relatório removido.', request)
    try:
        ano, per = int(f.get('ano') or 0), int(f.get('periodo') or 0)
        if not 2000 <= ano <= date.today().year or not 1 <= per <= (6 if dem == 'RREO' else 3):
            raise ValueError('escolha o ano e o período')
        arq, link = _arquivo(f, 'arquivo'), _link(f.get('link'))
        if not arq and not link:
            raise ValueError('escolha o arquivo do relatório (ou informe o link)')
        if arq:
            dados = await arq.read(LA.LIMITE + 1)
            if len(dados) > LA.LIMITE:
                raise ValueError('o arquivo passa de 40 MB')
            url, tam = await run_in_threadpool(LA.guardar, o, dados)
        else:
            url, tam = link, None
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    titulo = f"{dem} — {PL.nome_periodo(dem, per)} de {ano}"
    db.exe(b, 'INSERT INTO planejamento_anexos (demonstrativo, ano, periodo, titulo, url, tamanho, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s)',
           (dem, ano, per, titulo, url, tam, u['nome']))
    auditar(request, f'{titulo}: relatório completo incluído')
    return ir(volta, f'{titulo}: relatório incluído.', request)
