"""Painel — Legislação (04/12/2026): cadastro manual de atos (para quando o Diário Oficial é de terceiros e os atos não
chegam sozinhos), documento guardado no repositório da VPS e fila de download dos links externos (importação ou cadastro).
Atos vindos do Diário Oficial eletrônico do portal não são editados aqui: corrigem-se pelo Diário (retificação)."""
import re
from datetime import date
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, fase8 as F, legis_arquivos as LA
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
ORIGENS = {'diario': 'Diário Oficial do portal', 'importado': 'Importado (acervo)', 'cadastro': 'Cadastrado no painel'}
EDITAVEIS = ('importado', 'cadastro')

def _so_executivo(request):
    """09/12/2026: a Legislação vale para a Prefeitura e para a Câmara (nome mantido por compatibilidade)."""
    return None

def _arquivo(f, k):
    a = f.get(k)
    return a if a is not None and not isinstance(a, str) and getattr(a, 'filename', '') else None

@r.get('/legislacao')
def lista(request: Request, q: str = '', origem: str = '', tipo: str = ''):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    F.sincronizar(b)
    sql, p = 'SELECT * FROM legislacao WHERE TRUE', []
    if origem in ORIGENS:
        sql += ' AND origem=%s'; p.append(origem)
    if tipo in F.TIPOS_LEGISLACAO:
        sql += ' AND tipo=%s'; p.append(tipo)
    if q.strip():
        sql += ' AND (ementa ILIKE %s OR numero = %s)'; p += [f'%{q.strip()[:80]}%', F.num_ato(q)]
    itens = db.todos(b, sql + ' ORDER BY data DESC NULLS LAST, ano DESC NULLS LAST, id DESC LIMIT 300', p)
    cont = {k: v for k, v in ((x['origem'], x['n']) for x in db.todos(b, 'SELECT origem, count(*) n FROM legislacao GROUP BY origem'))}
    externos = db.um(b, "SELECT count(*) n FROM legislacao WHERE origem IN ('importado','cadastro') AND pdf_url LIKE 'https://%%'")['n']
    falhas = db.todos(b, "SELECT id, tipo, numero, ano, baixar_erro FROM legislacao WHERE NOT baixar AND baixar_erro <> '' AND pdf_url LIKE 'https://%%' ORDER BY id LIMIT 50")
    pref = None
    if request.state.orgao['tipo'] == 'legislativo':  # 09/12/2026: tipos que vêm da base da Prefeitura
        from . import orgaos
        pm = orgaos.prefeitura_da_camara(request.state.orgao)
        pref = dict(tipos=F.tipos_da_prefeitura(b), pm=pm, dominio=db.cfg(b, orgaos.CHAVE_DOM_PREF, '') or '')
    return T('legislacao', request, u, itens=itens, cont=cont, origens=ORIGENS, tipos=F.TIPOS_LEGISLACAO, f=dict(q=q, origem=origem, tipo=tipo),
             externos=externos, pendentes=LA.pendentes(b), falhas=falhas, rotulo=F.rotulo, tam=LA.tamanho_txt, pref=pref)


@r.post('/legislacao/prefeitura')
async def usar_prefeitura(request: Request):
    """Câmara: quais tipos de ato vêm da base da Prefeitura (os demais são cadastrados na Câmara)."""
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    if request.state.orgao['tipo'] != 'legislativo':
        raise HTTPException(404)
    f = await ler_form(request)
    tipos = [t for t in F.TIPOS_LEGISLACAO if f.get(f'pref_{t}') == '1']
    from . import orgaos
    dom_txt = (f.get('pref_dominio') or '').strip()
    dom = orgaos.dominio_limpo(dom_txt)
    if dom_txt and not dom:
        return ir('/admin/legislacao', 'Domínio da Prefeitura inválido: informe só o endereço público, como bora.sp.gov.br.', request)
    db.set_cfg(b, orgaos.CHAVE_DOM_PREF, dom)  # 10/12/2026
    db.set_cfg(b, F.CHAVE_PREF, {'tipos': tipos})
    auditar(request, 'Legislação: tipos da base da Prefeitura — ' + (', '.join(tipos) or 'nenhum') + (f'; domínio {dom}' if dom else '; domínio pelo município'))
    return ir('/admin/legislacao', 'Escolha salva: ' + (f"{', '.join(tipos)} vêm da base da Prefeitura." if tipos else 'nenhum tipo vem da Prefeitura; todos os atos são da Câmara.'), request)

def _relacoes_txt(b, lid):
    rs = db.todos(b, 'SELECT r.tipo rel, l.tipo, l.numero, l.ano FROM legislacao_relacoes r JOIN legislacao l ON l.id=r.destino_id WHERE r.origem_id=%s ORDER BY r.tipo, l.ano, l.numero', (lid,))
    return '\n'.join(f"{x['rel']}: {x['tipo']} {x['numero']}/{x['ano']}" for x in rs)

@r.get('/legislacao/novo')
def novo(request: Request):
    u = exige(request, 'editar'); _so_executivo(request)
    ul, us = _unidades_leg(request.state.orgao['banco'])
    return T('legislacao_ato', request, u, x=None, unidades_leg=ul, unidades_sel=us, tipos=F.TIPOS_LEGISLACAO, relacoes_txt='', origens=ORIGENS, rotulo=F.rotulo, tam=LA.tamanho_txt, local=LA.local, aceitos=LA.ACEITOS, ext=LA.ext_de)

@r.get('/legislacao/{lid}')
def editar(request: Request, lid: int):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    x = db.um(b, 'SELECT * FROM legislacao WHERE id=%s', (lid,))
    if not x:
        return ir('/admin/legislacao', 'Ato não encontrado.', request)
    ul, us = _unidades_leg(b, lid)
    return T('legislacao_ato', request, u, x=x, unidades_leg=ul, unidades_sel=us, tipos=F.TIPOS_LEGISLACAO, relacoes_txt=_relacoes_txt(b, lid), origens=ORIGENS, rotulo=F.rotulo,
             tam=LA.tamanho_txt, local=LA.local, aceitos=LA.ACEITOS, ext=LA.ext_de, relacoes=F.relacoes_do(b, lid))

def _ler_relacoes(b, txt, proprio_id=None):
    """Uma por linha: 'revoga: Lei 3/2001' (também 'altera', 'regulamenta'). Devolve [(tipo, destino_id)] ou levanta ValueError."""
    out = []
    for n, linha in enumerate((txt or '').splitlines(), 1):
        if not linha.strip():
            continue
        m = re.match(r'^\s*(altera|revoga|regulamenta)\s*:?\s*(.+)$', linha.strip(), re.I)
        if not m:
            raise ValueError(f'relação da linha {n}: comece com altera, revoga ou regulamenta (ex.: revoga: Lei 3/2001)')
        alvo = F.localizar(b, m.group(2))
        if not alvo:
            raise ValueError(f'relação da linha {n}: “{m.group(2).strip()}” não está na Legislação (cadastre esse ato antes)')
        if alvo == proprio_id:
            raise ValueError(f'relação da linha {n}: o ato não pode citar a si mesmo')
        out.append((m.group(1).lower(), alvo))
    return out

@r.post('/legislacao/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    lid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = db.um(b, 'SELECT * FROM legislacao WHERE id=%s', (lid,)) if lid else None
    if lid and not atual:
        return ir('/admin/legislacao', 'Ato não encontrado.', request)
    if atual and atual['origem'] not in EDITAVEIS:
        return ir(f'/admin/legislacao/{lid}', 'Ato do Diário Oficial: corrija pelo próprio Diário (retificação).', request)
    volta = f'/admin/legislacao/{lid}' if lid else '/admin/legislacao/novo'
    tipo, num = f.get('tipo', ''), F.num_ato(f.get('numero'))
    ementa = ' '.join(str(f.get('ementa') or '').split())
    try:
        if tipo not in F.TIPOS_LEGISLACAO:
            raise ValueError('escolha o tipo do ato')
        if not F.num_ato_ok(num):
            raise ValueError('número inválido: use algarismos e letras, com hífen se precisar (ex.: 1234, 12A ou 12-A)')
        if not str(f.get('ano') or '').isdigit() or not 1800 <= int(f['ano']) <= date.today().year + 1:
            raise ValueError('ano inválido')
        ano = int(f['ano'])
        data = date.fromisoformat(f['data']) if f.get('data') else None
        if data and data.year != ano:
            raise ValueError('a data de publicação deve ser do mesmo ano do ato')
        if len(ementa) < 5:
            raise ValueError('escreva a ementa')
        dup = db.um(b, 'SELECT id FROM legislacao WHERE lower(tipo)=lower(%s) AND numero=%s AND ano=%s AND id <> %s', (tipo, num, ano, lid or 0))
        if dup:
            raise ValueError(f'{tipo} {num}/{ano} já está na Legislação')
        rels = _ler_relacoes(b, f.get('relacoes', ''), lid)
        from .admin_fase8 import _rico
        html, texto = _rico(f, 'texto')
        if html is None:
            raise ValueError(texto)
        link = str(f.get('link') or '').strip()
        if link:
            LA.validar_link(link)
        arq = _arquivo(f, 'arquivo')
        novo_arq = await run_in_threadpool(LA.guardar, o, await arq.read(LA.LIMITE + 1)) if arq else None
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}.', request)
    campos = dict(tipo=tipo, numero=num, ano=ano, data=data, ementa=ementa, texto=texto or '', html=html or '')
    antigo_doc = atual['pdf_url'] if atual else ''
    if novo_arq:
        campos.update(pdf_url=novo_arq[0], arquivo_tamanho=novo_arq[1], link_origem='', baixar=False, baixar_erro='')
    elif f.get('remover_arquivo') == '1':
        campos.update(pdf_url=link, arquivo_tamanho=None, link_origem='', baixar=bool(link) and f.get('baixar_link') == '1', baixar_erro='', baixar_tentativas=0)
    elif link and link != (atual or {}).get('pdf_url') and link != (atual or {}).get('link_origem'):
        campos.update(pdf_url=link, arquivo_tamanho=None, link_origem='', baixar=f.get('baixar_link') == '1', baixar_erro='', baixar_tentativas=0)
    elif link and atual and link == atual['pdf_url'] and f.get('baixar_link') == '1' and not atual['baixar']:
        campos.update(baixar=True, baixar_erro='', baixar_tentativas=0)  # mesmo link externo: tenta baixar de novo
    if atual:
        db.exe(b, 'UPDATE legislacao SET ' + ', '.join(f'{k}=%s' for k in campos) + ', atualizado_em=now() WHERE id=%s', (*campos.values(), lid))
        if campos.get('pdf_url', antigo_doc) != antigo_doc:
            LA.apagar(o, antigo_doc)
    else:
        campos.update(origem='cadastro', criado_por=u['nome'])
        lid = db.exe(b, f"INSERT INTO legislacao ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))['id']
    db.exe(b, 'DELETE FROM legislacao_relacoes WHERE origem_id=%s', (lid,))
    for t, alvo in rels:
        db.exe(b, 'INSERT INTO legislacao_relacoes (origem_id, destino_id, tipo) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING', (lid, alvo, t))
    _gravar_unidades(b, lid, (await request.form()).getlist('unidades'))  # 16/12/2026: perfil dos departamentos
    auditar(request, f"Legislação: {tipo} {num}/{ano} {'editado' if atual else 'cadastrado'}")
    if db.um(b, 'SELECT baixar FROM legislacao WHERE id=%s', (lid,))['baixar']:
        await run_in_threadpool(LA.processar, o, 25)
    x = db.um(b, 'SELECT baixar_erro, pdf_url FROM legislacao WHERE id=%s', (lid,))
    aviso = f" O documento não foi baixado: {x['baixar_erro']} (o link externo continua; tente de novo mais tarde)." if x['baixar_erro'] and x['pdf_url'].startswith('https://') else ''
    return ir(f'/admin/legislacao/{lid}', ('Ato salvo.' if atual else 'Ato cadastrado e publicado na Legislação.') + aviso, request)

@r.post('/legislacao/apagar')
async def apagar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    x = db.um(b, 'SELECT * FROM legislacao WHERE id=%s', (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not x:
        return ir('/admin/legislacao', 'Ato não encontrado.', request)
    if x['origem'] not in EDITAVEIS:
        return ir(f"/admin/legislacao/{x['id']}", 'Ato do Diário Oficial não se apaga aqui.', request)
    db.exe(b, 'UPDATE secretarias SET legislacao_id=NULL WHERE legislacao_id=%s', (x['id'],))
    db.exe(b, 'DELETE FROM legislacao_relacoes WHERE origem_id=%s OR destino_id=%s', (x['id'], x['id']))
    db.exe(b, 'DELETE FROM legislacao WHERE id=%s', (x['id'],))
    LA.apagar(o, x['pdf_url'])
    auditar(request, f"Legislação: {F.rotulo(x)} apagado")
    return ir('/admin/legislacao', f'{F.rotulo(x)} apagado da Legislação.', request)

@r.post('/legislacao/baixar')
async def baixar(request: Request):
    """Põe na fila todos os documentos que ainda são link externo e baixa o que der em ~40 s; o worker continua o resto."""
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    await ler_form(request)
    n = LA.marcar_externos(b)
    ok, falhas = await run_in_threadpool(LA.processar, o, 40)
    resta = LA.pendentes(b)
    auditar(request, f'Legislação: download dos documentos externos ({ok} baixado(s), {falhas} falha(s), {resta} na fila)')
    msg = f'{ok} documento(s) baixado(s) para o repositório do portal.'
    if resta:
        msg += f' Faltam {resta}: o sistema continua sozinho a cada minuto.'
    if falhas:
        msg += f' {falhas} tentativa(s) falharam (veja a lista abaixo).'
    return ir('/admin/legislacao', msg if n or ok or falhas else 'Nenhum documento externo para baixar.', request)

@r.post('/legislacao/salarial')
async def salarial(request: Request):
    """16/12/2026: marca o ato (de qualquer origem) como alteração salarial, para o Padrão remuneratório (PNTP 6.3)."""
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    f = await ler_form(request)
    lid = int(f['id']) if str(f.get('id') or '').isdigit() else 0
    x = db.um(b, 'SELECT tipo, numero, ano FROM legislacao WHERE id=%s', (lid,))
    if not x:
        return ir('/admin/legislacao', 'Ato não encontrado.', request)
    sim = f.get('salarial') == '1'
    db.exe(b, 'UPDATE legislacao SET alteracao_salarial=%s WHERE id=%s', (sim, lid))
    auditar(request, f"Legislação: {x['tipo']} {x['numero']}/{x['ano']} {'marcado' if sim else 'desmarcado'} como alteração salarial")
    return ir(f'/admin/legislacao/{lid}', 'Marcado como alteração salarial: aparece no Padrão remuneratório.' if sim else 'Retirado do Padrão remuneratório.', request)

def _unidades_leg(b, lid=None):
    """16/12/2026: unidades da Estrutura para marcar no ato, e as já marcadas."""
    try:
        todas = db.todos(b, 'SELECT id, nome, publicada FROM secretarias WHERE ativa ORDER BY nome')
    except Exception:
        return [], set()
    sel = {r['secretaria_id'] for r in db.todos(b, 'SELECT secretaria_id FROM legislacao_unidades WHERE legislacao_id=%s', (lid,))} if lid else set()
    return todas, sel

def _gravar_unidades(b, lid, ids):
    validas = {r['id'] for r in db.todos(b, 'SELECT id FROM secretarias WHERE ativa')}
    db.exe(b, 'DELETE FROM legislacao_unidades WHERE legislacao_id=%s', (lid,))
    n = 0
    for s in {int(i) for i in ids if str(i).isdigit()} & validas:
        db.exe(b, 'INSERT INTO legislacao_unidades (legislacao_id, secretaria_id) VALUES (%s,%s) ON CONFLICT DO NOTHING', (lid, s)); n += 1
    return n

@r.post('/legislacao/unidades')
async def unidades_ato(request: Request):
    """16/12/2026: unidades em cujo perfil o ato aparece (vale para qualquer origem, inclusive o Diário)."""
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    f = await ler_form(request); form = await request.form()
    lid = int(f["id"]) if str(f.get("id") or "").isdigit() else 0
    x = db.um(b, 'SELECT tipo, numero, ano FROM legislacao WHERE id=%s', (lid,))
    if not x:
        return ir('/admin/legislacao', 'Ato não encontrado.', request)
    n = _gravar_unidades(b, lid, form.getlist('unidades'))
    auditar(request, f"Legislação: {x['tipo']} {x['numero']}/{x['ano']} exibido em {n} unidade(s)")
    return ir(f'/admin/legislacao/{lid}', f'Ato exibido no perfil de {n} unidade(s).' if n else 'Ato não aparece em nenhum perfil de unidade.', request)
