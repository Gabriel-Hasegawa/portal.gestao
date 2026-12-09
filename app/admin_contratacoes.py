"""Painel — Plano de contratações e sanções (09/12/2026, PNTP 8.6 e 8.7; Prefeitura e Câmara). Regras em app/contratacoes.py."""
import re
from datetime import date
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, contratacoes as CT, legis_arquivos as LA, fase8 as F
from .admin_licitacoes import _arquivo, _valor, _link
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
ABAS = {'pca': '/admin/contratacoes', 'sancoes': '/admin/contratacoes/sancoes'}


def _data(s, rotulo, obrig=False):
    if not s:
        if obrig:
            raise ValueError(f'{rotulo}: informe a data')
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise ValueError(f'{rotulo}: data inválida')


def _ato(b, f):
    lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
    return lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None


def _tela(request, u, aba, x=None, ano=None):
    b = request.state.orgao['banco']; h = CT.hoje()
    P = CT.pntp(b, h)
    ctx = dict(aba=aba, CT=CT, x=x, f_ano=ano, ano_atual=h.year, pntp=P, p=P['8.6' if aba == 'pca' else '8.7'], dec=CT.declaracoes(b, aba),
               anos=CT.anos(b, aba), tipos_leg=F.TIPOS_LEGISLACAO, aceitos=LA.ACEITOS, local=LA.local, tam=LA.tamanho_txt)
    ctx['com'] = [a for a in ctx['anos'] if CT.tem_no_ano(b, aba, a)]
    if aba == 'pca':
        ctx.update(cnpj=CT.cnpj(b), linhas=[dict(x) for x in db.todos(b, 'SELECT * FROM pca ORDER BY ano DESC')], planos={p_['ano']: p_ for p_ in CT.planos(b)})
    elif x is None:
        ctx['itens'] = CT.sancoes(b, ano)
    return T('contratacoes', request, u, **ctx)


@r.get('/contratacoes')
def pca(request: Request):
    return _tela(request, exige(request, 'editar'), 'pca')


@r.get('/contratacoes/sancoes')
def sancoes(request: Request, ano: int = 0):
    return _tela(request, exige(request, 'editar'), 'sancoes', ano=ano or None)


@r.get('/contratacoes/sancoes/novo')
def sancao_nova(request: Request):
    return _tela(request, exige(request, 'editar'), 'sancoes', x=dict(id=None, papel='Contratado', sancao='Advertência', aplicada_em=CT.hoje()))


@r.get('/contratacoes/sancoes/editar/{sid}')
def sancao_editar(request: Request, sid: int):
    u = exige(request, 'editar')
    xs = CT.sancoes(request.state.orgao['banco'], sid=sid)
    if not xs:
        raise HTTPException(404)
    return _tela(request, u, 'sancoes', x=xs[0])


@r.post('/contratacoes/pncp')
async def pncp(request: Request):
    exige(request, 'editar'); await ler_form(request); b = request.state.orgao['banco']
    if len(CT.cnpj(b)) != 14:
        return ir('/admin/contratacoes', 'Informe o CNPJ do órgão em Dados do órgão para o portal consultar o PNCP.', request)
    res = await run_in_threadpool(CT.consultar_pncp, b)
    txt = '; '.join(f"{a}: {'encontrado' if v else 'não publicado' if v is False else 'PNCP não respondeu'}" for a, v in sorted(res.items()))
    auditar(request, f'Plano de contratações: consulta ao PNCP ({txt})'[:500])
    return ir('/admin/contratacoes', f'Consulta ao PNCP — {txt}.', request)


@r.post('/contratacoes/pca/salvar')
async def pca_salvar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    try:
        ano = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
        if not 2000 <= ano <= CT.hoje().year + 1:
            raise ValueError('ano inválido')
        arq, link = _arquivo(f, 'arquivo'), _link(f.get('link'))
        aprovado = _data(f.get('aprovado_em'), 'Data de aprovação')
        lid = _ato(b, f)
        obs = (f.get('obs') or '').strip()[:1000]
        x = CT.pca_do_ano(b, ano)
        url, tamanho = (x['documento'], x['tamanho']) if x else ('', None)
        if arq:
            novo, tamanho = await run_in_threadpool(LA.guardar, o, await arq.read(LA.LIMITE + 1))
        elif link:
            novo, tamanho = link, None
        else:
            novo = None
        if novo is None and not url and not (x and x['pncp_publicado']) and not (lid or obs):
            raise ValueError('anexe o documento do plano (arquivo ou link)')
    except ValueError as e:
        return ir('/admin/contratacoes', f'Não salvo: {e}.', request)
    if novo is not None:
        if url and LA.local(url):
            LA.apagar(o, url)
        url = novo
    db.exe(b, """INSERT INTO pca (ano, documento, tamanho, legislacao_id, aprovado_em, obs, criado_por, alterado_em) VALUES (%s,%s,%s,%s,%s,%s,%s,now())
                 ON CONFLICT (ano) DO UPDATE SET documento=EXCLUDED.documento, tamanho=EXCLUDED.tamanho, legislacao_id=EXCLUDED.legislacao_id,
                 aprovado_em=EXCLUDED.aprovado_em, obs=EXCLUDED.obs, alterado_em=now()""", (ano, url, tamanho, lid, aprovado, obs, u['nome']))
    tirou = str(ano) in CT.declaracoes(b, 'pca') and CT.tem_no_ano(b, 'pca', ano)
    if tirou:
        CT.retirar(b, 'pca', ano)
    auditar(request, f'Plano de contratações: PCA de {ano} salvo')
    return ir('/admin/contratacoes', f'PCA de {ano} salvo.' + (f' A declaração de não elaboração de {ano} foi retirada.' if tirou else ''), request)


@r.post('/contratacoes/pca/retirar-documento')
async def pca_retirar_doc(request: Request):
    exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    ano = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
    x = CT.pca_do_ano(b, ano)
    if x and x['documento']:
        if LA.local(x['documento']):
            LA.apagar(o, x['documento'])
        db.exe(b, "UPDATE pca SET documento='', tamanho=NULL, alterado_em=now() WHERE ano=%s", (ano,))
        auditar(request, f'Plano de contratações: documento do PCA de {ano} retirado')
    return ir('/admin/contratacoes', f'Documento do PCA de {ano} retirado.', request)


@r.post('/contratacoes/sancoes/salvar')
async def sancao_salvar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    sid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = CT.sancoes(b, sid=sid)[0] if sid and CT.sancoes(b, sid=sid) else None
    volta = f'/admin/contratacoes/sancoes/editar/{sid}' if atual else '/admin/contratacoes/sancoes/novo'
    limpa = lambda k, n: ' '.join(str(f.get(k) or '').split())[:n]
    try:
        nome = limpa('nome', 200)
        if len(nome) < 3:
            raise ValueError('informe o nome ou a razão social do sancionado')
        doc = re.sub(r'\D', '', f.get('documento') or '')
        if doc and len(doc) not in (11, 14):
            raise ValueError('CPF ou CNPJ: use 11 ou 14 dígitos (ou deixe em branco)')
        papel = f.get('papel') if f.get('papel') in CT.PAPEIS else 'Contratado'
        sancao = f.get('sancao') if f.get('sancao') in CT.SANCOES else ''
        if not sancao:
            raise ValueError('escolha a sanção')
        aplicada = _data(f.get('aplicada_em'), 'Data da aplicação', obrig=True)
        if aplicada > CT.hoje():
            raise ValueError('a data da aplicação está no futuro')
        inicio, fim = _data(f.get('inicio'), 'Início'), _data(f.get('fim'), 'Fim')
        if inicio and fim and fim < inicio:
            raise ValueError('o fim é anterior ao início')
        valor = _valor(f.get('valor')) if sancao == 'Multa' else None
        fund = limpa('fundamento', 300) or CT.FUNDAMENTO.get(sancao, '')
        arq, link = _arquivo(f, 'arquivo'), _link(f.get('link'))
        url, tamanho = (atual['url'], atual['tamanho']) if atual else ('', None)
        if arq:
            novo, ntam = await run_in_threadpool(LA.guardar, o, await arq.read(LA.LIMITE + 1))
        elif link:
            novo, ntam = link, None
        else:
            novo = None
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    if novo is not None:
        if url and LA.local(url):
            LA.apagar(o, url)
        url, tamanho = novo, ntam
    v = dict(nome=nome, documento=doc, papel=papel, sancao=sancao, fundamento=fund, processo=limpa('processo', 80), referencia=limpa('referencia', 200),
             valor=valor, aplicada_em=aplicada, inicio=inicio, fim=fim, url=url, tamanho=tamanho, obs=limpa('obs', 1000))
    if atual:
        db.exe(b, 'UPDATE sancoes SET ' + ', '.join(f'{k}=%s' for k in v) + ', alterado_em=now() WHERE id=%s', (*v.values(), sid))
    else:
        v['criado_por'] = u['nome']
        sid = db.um(b, f"INSERT INTO sancoes ({', '.join(v)}) VALUES ({', '.join(['%s'] * len(v))}) RETURNING id", tuple(v.values()))['id']
    tirou = str(aplicada.year) in CT.declaracoes(b, 'sancoes')
    if tirou:
        CT.retirar(b, 'sancoes', aplicada.year)
    auditar(request, f"Sancionados: {'alterou' if atual else 'cadastrou'} {sancao} — {nome}"[:300])
    msg = 'Sanção salva.' + (f' A declaração de inexistência de {aplicada.year} foi retirada.' if tirou else '')
    if f.get('mais'):
        return ir('/admin/contratacoes/sancoes/novo', msg, request)
    return ir(f'/admin/contratacoes/sancoes?ano={aplicada.year}', msg, request)


@r.post('/contratacoes/sancoes/apagar')
async def sancao_apagar(request: Request):
    exige(request, 'editar'); f = await ler_form(request); o = request.state.orgao; b = o['banco']
    sid = int(f['id']) if str(f.get('id') or '').isdigit() else 0
    x = db.um(b, 'SELECT * FROM sancoes WHERE id=%s', (sid,))
    if x:
        db.exe(b, 'DELETE FROM sancoes WHERE id=%s', (sid,))
        if x['url'] and LA.local(x['url']):
            LA.apagar(o, x['url'])
        auditar(request, f"Sancionados: apagou {x['sancao']} — {x['nome']}"[:300])
    return ir('/admin/contratacoes/sancoes', 'Sanção apagada.', request)


@r.post('/contratacoes/declarar')
async def declarar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request); b = request.state.orgao['banco']
    lista = f.get('lista') if f.get('lista') in ABAS else 'sancoes'
    volta = ABAS[lista]
    if f.get('retirar'):
        a = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
        CT.retirar(b, lista, a)
        auditar(request, f'Contratações: declaração ({lista}) de {a} retirada')
        return ir(volta, f'Declaração de {a} retirada.', request)
    anos = sorted((a for a in CT.anos(b, lista) if f.get(f'ano_{a}')), reverse=True)
    if not anos:
        return ir(volta, 'Marque pelo menos um ano.', request)
    com = [a for a in anos if CT.tem_no_ano(b, lista, a)]
    if com:
        return ir(volta, f"Há cadastro em {', '.join(map(str, com))}: a declaração não cabe nesse ano.", request)
    for a in anos:
        CT.declarar(b, lista, a, f.get('texto', ''), u['nome'])
    auditar(request, f"Contratações: declaração ({lista}) de {', '.join(map(str, anos))}")
    return ir(volta, f"Declaração publicada no portal para {', '.join(map(str, anos))}.", request)


@r.post('/contratacoes/conferir')
async def conferir(request: Request):
    exige(request, 'editar'); f = await ler_form(request); b = request.state.orgao['banco']
    lista = f.get('lista') if f.get('lista') in ABAS else 'sancoes'
    CT.conferir(b, lista)
    auditar(request, f'Contratações: lista conferida ({lista})')
    return ir(ABAS[lista], 'Lista marcada como conferida hoje.', request)
