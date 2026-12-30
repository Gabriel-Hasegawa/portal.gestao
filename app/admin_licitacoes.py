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
NOVOS = 1  # 11/12/2026: um só bloco de campos; cada documento incluído vai para uma tabela e o bloco volta vazio (admin.js)
MAX_DOCS = 60  # 11/12/2026: documentos por envio (arrastar vários de uma vez)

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
    agora = db.um(b, f'SELECT {L.AGORA_SQL} t')['t']
    return T('licitacao', request, u, x=x, situacoes=L.SITUACOES, modalidades=L.MODALIDADES, local=LA.local, aceitos=LA.ACEITOS_LICITACAO, hoje=date.today(),
             anexos=L.anexos(b, x['id']) if x else [], tipos_anexo=L.TIPOS_ANEXO, novos=NOVOS, tam=LA.tamanho_txt,
             eventos=L.eventos(b, x['id'], publico=False) if x else [], agora=agora, pncp_link=L.pncp_link(x['pncp_id']) if x else '',
             agendada=bool(x and x.get('publicar_em') and x['publicar_em'] > agora))

def _num(s, rotulo):
    """Número da modalidade ou do processo: só o número (ex.: 012 ou 12-A), sem o ano."""
    s = ' '.join(str(s or '').split())
    if s and not re.fullmatch(r'[0-9A-Za-z.\-]{1,20}', s):
        raise ValueError(f'{rotulo}: informe só o número (ex.: 012), sem barra nem ano')
    return s

def _ano(s, rotulo, obrigatorio=False):
    s = str(s or '').strip()
    if not s:
        if obrigatorio:
            raise ValueError(f'{rotulo}: informe o ano')
        return None
    if not s.isdigit() or not 2000 <= int(s) <= date.today().year + 1:
        raise ValueError(f'{rotulo}: ano inválido')
    return int(s)

def _docs_do_form(f):
    """Documentos novos do formulário: as linhas fixas (novo_*_1..4) e as que a área de arrastar criou (novo_*_5 em diante)."""
    idx = sorted({int(m.group(1)) for k in f for m in [re.fullmatch(r'novo_(?:arquivo|link|tipo)_(\d{1,3})', k)] if m})
    novos = []
    for i in idx:
        arq, link = _arquivo(f, f'novo_arquivo_{i}'), _link(f.get(f'novo_link_{i}'))
        if not arq and not link:
            continue
        if len(novos) >= MAX_DOCS:
            raise ValueError(f'envie no máximo {MAX_DOCS} documentos de cada vez')
        tipo = f.get(f'novo_tipo_{i}', '') or L.palpite_tipo(getattr(arq, 'filename', '') or link)
        if tipo not in L.TIPOS_ANEXO:
            nome = getattr(arq, 'filename', '') or link
            raise ValueError(f'documento “{nome[:60]}”: escolha o tipo, isto é, a fase (edital, homologação…)')
        dt = date.fromisoformat(f[f'novo_data_{i}']) if f.get(f'novo_data_{i}') else None
        titulo = ' '.join(str(f.get(f'novo_titulo_{i}') or '').split())[:200]
        if not titulo and arq:  # sem descrição: o nome do arquivo, sem a extensão
            titulo = ' '.join(re.sub(r'\.[A-Za-z0-9]{2,5}$', '', arq.filename).replace('_', ' ').split())[:200]
        novos.append(dict(tipo=tipo, data=dt, titulo=titulo, arq=arq, link=link))
    return novos

@r.get('/licitacoes')
def lista(request: Request, q: str = '', situacao: str = ''):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    sql, p = ("SELECT l.*, " + L.ABERTA_SQL + " aberta, (SELECT count(*) FROM licitacao_anexos a WHERE a.licitacao_id=l.id) docs, "
              "(publicar_em > " + L.AGORA_SQL + ") agendada "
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

def _quadro(b, chave, tabela):
    res = L.resumo(b, tabela) if tabela else L.resumo(b)
    return dict(cel={(x['grupo'], x['fonte']): x for x in res}, marcado=L.publicadas(b, chave), pub=L.publicadas(b, chave), escolhida=L.escolhida(b) if chave == L.CHAVE else True)

@r.get('/licitacoes/fontes')
def fontes(request: Request):
    """11/12/2026: aba "De onde vêm os dados" — a escolha de fontes das licitações e dos contratos."""
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']

    return T('licitacoes_fontes', request, u, fontes=L.FONTES, colunas=list(L.FONTES), grupos=L.GRUPOS, lic=_quadro(b, L.CHAVE, None), ctr=_quadro(b, L.CHAVE_CONTRATOS, 'contratos'))

@r.post('/licitacoes/publicar')
async def publicar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); b = request.state.orgao['banco']
    f = await ler_form(request)
    esc = {g: [k for k in L.FONTES if f.get(f'f_{g}_{k}') == '1'] for g in L.GRUPOS}
    if not any(esc.values()):
        return ir('/admin/licitacoes/fontes#licitacoes', 'Não salvo: escolha ao menos uma fonte para alguma modalidade.', request)
    db.set_cfg(b, L.CHAVE, esc)
    txt = '; '.join(f"{L.GRUPOS[g]}: {', '.join(L.FONTES[k] for k in fs) or 'nenhuma'}" for g, fs in esc.items())
    auditar(request, f'Licitações: fontes por modalidade — {txt}'[:500])
    return ir('/admin/licitacoes/fontes#licitacoes', 'Escolha salva: a página de licitações passa a buscar cada modalidade nas fontes marcadas.', request)

@r.post('/licitacoes/salvar')
async def salvar(request: Request):
    u = exige(request, 'editar'); _so_executivo(request); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    lid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    atual = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (lid,)) if lid else None
    if lid and not atual:
        return ir('/admin/licitacoes', 'Licitação não encontrada.', request)
    volta = f'/admin/licitacoes/{lid}' if lid else '/admin/licitacoes/nova'
    objeto = ' '.join(str(f.get('objeto') or '').split())[:800]
    modalidade = ' '.join(str(f.get('modalidade') or '').split())[:60]
    situacao = f.get('situacao', '')
    unidade = ' '.join(str(f.get('unidade') or '').split())[:200]
    novos = []
    try:
        # 11/12/2026: modalidade (tipo, número, ano) e processo (número, ano) em campos separados
        if 'modalidade_numero' not in f and f.get('numero'):  # formulário antigo (número "012/2026" e ano num campo só)
            m = re.fullmatch(r'\s*([0-9A-Za-z.\-]{1,20})\s*/\s*(\d{4})\s*', str(f['numero']))
            f['modalidade_numero'], f['modalidade_ano'] = (m.group(1), m.group(2)) if m else (f['numero'], f.get('ano'))
        mod_num =_num(f.get('modalidade_numero'), 'número da modalidade')
        if not mod_num:
            raise ValueError('informe o número da modalidade (ex.: 012)')
        mod_ano = _ano(f.get('modalidade_ano'), 'ano da modalidade', obrigatorio=True)
        proc_num = _num(f.get('processo_numero'), 'número do processo')
        proc_ano = _ano(f.get('processo_ano'), 'ano do processo')
        if bool(proc_num) != bool(proc_ano):
            raise ValueError('processo: informe o número e o ano juntos (ou deixe os dois em branco)')
        numero = f'{mod_num}/{mod_ano}'
        ano = proc_ano or mod_ano
        publicar_em = _quando(f.get('publicar_em'), 'agendamento da publicação')
        pncp_txt = str(f.get('pncp_id') or '').strip()
        pncp_id = L.pncp_id_de(pncp_txt)
        if pncp_txt and not pncp_id:
            raise ValueError('identificador do PNCP não reconhecido: cole o número de controle (ex.: 44544906000142-1-000544/2025) ou o endereço da página no PNCP')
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
        if pncp_id and db.um(b, "SELECT id FROM licitacoes WHERE fonte='manual' AND pncp_id=%s AND id<>%s", (pncp_id, lid or 0)):
            raise ValueError('essa contratação do PNCP já está vinculada a outra licitação do cadastro')
        novos = _docs_do_form(f)
        for n in novos:  # só grava os arquivos depois de tudo conferido
            if n['arq']:
                n['url'], n['tamanho'] = await run_in_threadpool(LA.guardar, o, await n['arq'].read(LA.LIMITE + 1), LA.EXTRAS_LICITACAO)
            else:
                n['url'], n['tamanho'] = n['link'], None
    except ValueError as e:
        for n in novos:
            if n.get('url') and n.get('tamanho') is not None:
                LA.apagar(o, n['url'])
        return ir(volta, f'Não salvo: {e}.', request)
    campos = dict(ano=ano, numero=numero, modalidade=modalidade, objeto=objeto, situacao=situacao, data=data, abertura=abertura,
                  encerramento=encerramento, valor=valor, unidade=unidade, modalidade_numero=mod_num, modalidade_ano=mod_ano,
                  processo_numero=proc_num, processo_ano=proc_ano, publicar_em=publicar_em, pncp_id=pncp_id)
    agora = db.um(b, f'SELECT {L.AGORA_SQL} t')['t']
    publica = max(publicar_em, agora) if publicar_em else agora  # o que entra antes da publicação aparece junto com ela
    if atual:
        if pncp_id != atual['pncp_id']:
            campos.update(pncp_situacao='', pncp_sync_em=None, pncp_erro='')
        db.exe(b, 'UPDATE licitacoes SET ' + ', '.join(f'{k}=%s' for k in campos) + ', atualizado_em=now() WHERE id=%s', (*campos.values(), lid))
        for a in db.todos(b, 'SELECT * FROM licitacao_anexos WHERE licitacao_id=%s', (lid,)):
            if f.get(f"remover_anexo_{a['id']}") == '1':
                db.exe(b, 'DELETE FROM licitacao_anexos WHERE id=%s', (a['id'],))
                if a['origem'] != 'pncp':
                    LA.apagar(o, a['url'])
        # movimentações automáticas: mudanças que o cidadão precisa ver
        if situacao != atual['situacao']:
            L.evento(b, lid, f"Situação alterada de {atual['situacao'] or 'não informada'} para {situacao}.", quando=publica, criado_por=u['nome'])
        if abertura != atual['abertura'] and abertura:
            L.evento(b, lid, f'Data da sessão pública alterada para {L.quando_br(abertura)}.', quando=publica, criado_por=u['nome'])
        if encerramento != atual['encerramento'] and encerramento:
            L.evento(b, lid, f'Prazo para envio das propostas alterado para {L.quando_br(encerramento)}.', quando=publica, criado_por=u['nome'])
    else:
        campos.update(chave='manual:' + secrets.token_hex(8), fonte='manual', criado_por=u['nome'], link='')
        lid = db.exe(b, f"INSERT INTO licitacoes ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))['id']
    # a publicação do edital (data e hora do agendamento, ou agora) — atualiza se o agendamento ou a sessão mudarem
    ev = db.um(b, "SELECT quando FROM licitacao_eventos WHERE licitacao_id=%s AND chave='cadastro'", (lid,))
    if not ev or publicar_em != (atual or {}).get('publicar_em') or abertura != (atual or {}).get('abertura'):
        L.evento(b, lid, 'O edital foi publicado no portal.' + (f' Realização: {L.quando_br(abertura)}.' if abertura else ''),
                 quando=publica if (not ev or publicar_em != (atual or {}).get('publicar_em')) else ev['quando'], chave='cadastro', criado_por=u['nome'])
    for n in novos:
        aid = db.exe(b, 'INSERT INTO licitacao_anexos (licitacao_id, tipo, titulo, url, tamanho, data, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id',
                     (lid, n['tipo'], n['titulo'], n['url'], n['tamanho'], n['data'], u['nome']))['id']
        L.evento(b, lid, f"Arquivo cadastrado. {n['tipo'].upper()}{(' / ' + n['titulo']) if n['titulo'] else ''}.", quando=publica, anexo_id=aid,
                 chave=f'doc:{aid}', criado_por=u['nome'])
    auditar(request, f"Licitações: {modalidade} {numero} {'editada' if atual else 'cadastrada'}" + (f' ({len(novos)} documento(s) incluído(s))' if novos else ''))
    aviso = ''
    if publicar_em and publicar_em > agora:
        aviso += f' Publicação agendada: a licitação aparece no portal em {L.quando_br(publicar_em)}.'
    if pncp_id and pncp_id != (atual or {}).get('pncp_id'):
        res = await run_in_threadpool(L.pncp_sincronizar_logo, b, lid)
        aviso += f' PNCP: {res}.'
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

# ---- 11/12/2026: linha do tempo (movimentação escrita pelo órgão) e atualização do PNCP na hora ----
@r.post('/licitacoes/movimentacao')
async def movimentacao(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    x = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not x:
        return ir('/admin/licitacoes', 'Licitação não encontrada.', request)
    volta = f"/admin/licitacoes/{x['id']}#linha-tempo"
    if f.get('apagar_evento', '').isdigit():
        n = db.exe(b, "DELETE FROM licitacao_eventos WHERE id=%s AND licitacao_id=%s AND origem='manual' RETURNING id", (int(f['apagar_evento']), x['id']))
        auditar(request, f"Licitações: {x['modalidade']} {x['numero']} — movimentação retirada")
        return ir(volta, 'Movimentação retirada.' if n else 'Só as movimentações escritas no painel podem ser retiradas.', request)
    texto = ' '.join(str(f.get('texto') or '').split())[:1000]
    try:
        if len(texto) < 5:
            raise ValueError('descreva a movimentação (ex.: Sessão suspensa para análise das propostas)')
        quando = _quando(f.get('quando'), 'data e hora da movimentação')
    except ValueError as e:
        return ir(volta, f'Não registrada: {e}.', request)
    L.evento(b, x['id'], texto, quando=quando, origem='manual', criado_por=u['nome'])
    auditar(request, f"Licitações: {x['modalidade']} {x['numero']} — movimentação registrada")
    return ir(volta, 'Movimentação registrada na linha do tempo.', request)

@r.post('/licitacoes/pncp')
async def pncp_agora(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    f = await ler_form(request)
    x = db.um(b, "SELECT * FROM licitacoes WHERE id=%s AND fonte='manual'", (int(f['id']) if str(f.get('id') or '').isdigit() else 0,))
    if not x or not x['pncp_id']:
        return ir('/admin/licitacoes', 'Licitação sem vínculo com o PNCP.', request)
    res = await run_in_threadpool(L.pncp_sincronizar_logo, b, x['id'])
    auditar(request, f"Licitações: {x['modalidade']} {x['numero']} — atualizada do PNCP")
    return ir(f"/admin/licitacoes/{x['id']}#pncp", f'PNCP: {res}.', request)
