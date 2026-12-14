"""Painel administrativo: tela "Painel de indicadores" (módulo "bi").
Catálogo com a situação da última coleta, ativar/ocultar, ordem, meta, texto explicativo, destaque na página inicial,
lançamento manual (com motivo, histórico e auditoria) para indicadores sem fonte automática e botão "coletar agora"."""
import re
from datetime import date, datetime
from fastapi import APIRouter, Request, HTTPException
from fastapi.concurrency import run_in_threadpool
from . import db, painel as P
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')

# Classe "transp" (transparência obrigatória): continua no ar no período eleitoral, por isso o texto precisa ser neutro.
TOM_PROPAGANDA = re.compile(r'prefeit[oa]|vice-prefeit|secret[áa]ri[oa]s? municipa|graças|recorde|melhor|conquist|orgulho|compromisso|!', re.I)
CPF = re.compile(r'\d{3}\.?\d{3}\.?\d{3}-?\d{2}')

def _mods(request, u):
    from .web import modulos_do_orgao
    if not modulos_do_orgao(request.state.orgao).get('bi'):
        raise HTTPException(404, 'O módulo "Painel de indicadores" não está contratado para este órgão.')

def _origem_iegm():
    from .coletores.inep_iegm import origem_credencial
    try:
        return origem_credencial()
    except Exception:
        return None

def _num(s):
    s = (s or '').strip().replace(' ', '')
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return float(s)

@r.get('/indicadores')
def lista(request: Request, area: str = 'fin', sub: str = '', todos: int = 0):
    u = exige(request, 'config'); _mods(request, u)
    from . import sistemas as SIS
    so_ext = SIS.so_externo(request.state.externos if hasattr(request.state, 'externos') else SIS.conf(request.state.orgao['banco']))
    todos = bool(todos or 'area' in request.query_params or 'sub' in request.query_params)
    b = request.state.orgao['banco']
    itens = []
    for ind in P.catalogo(b, so_visiveis=False):
        ult = db.um(b, 'SELECT * FROM indicador_valores WHERE indicador_id=%s ORDER BY data_ref DESC, periodo DESC LIMIT 1', (ind['id'],))
        itens.append(dict(ind, ult=ult, valor=P.exibir(ind, ult) if ult else '', aviso=P.aviso_antigo(ind), tema_nome=P.TEMA_NOME[ind['tema']]))
    fontes = db.todos(db.LOCAL, 'SELECT fonte, ativo FROM fontes WHERE orgao_id=%s AND fonte = ANY(%s) ORDER BY fonte', (request.state.orgao['id'], list(FONTES_PAINEL)))
    coletas = db.todos(db.LOCAL, "SELECT * FROM coletas WHERE orgao_slug=%s AND split_part(fonte, ':', 1) = ANY(%s) ORDER BY id DESC LIMIT 15", (request.state.orgao['slug'], list(FONTES_PAINEL)))
    hist = db.todos(b, 'SELECT h.*, i.nome FROM indicador_historico h LEFT JOIN indicadores i ON i.id=h.indicador_id ORDER BY h.id DESC LIMIT 40')
    from .coletores.inep_iegm import aviso_certificado
    try:
        aviso_cert = aviso_certificado()
    except Exception as e:
        aviso_cert = f'Não foi possível ler o certificado intermediário do INEP ({type(e).__name__}).'
    from . import config
    ano = config.hoje().year
    areas = db.todos(b, """SELECT a.*, d.empenhado FROM areas_unidades a LEFT JOIN despesas_unidade d ON d.codigo=a.codigo AND d.ano=%s ORDER BY a.codigo""", (ano,))
    opcoes = sorted({r['f'] for r in db.todos(b, "SELECT DISTINCT funcao f FROM empenhos WHERE funcao<>''")} | {a['area'] for a in areas} | set(AREAS_TEMA))
    from . import consultas as CS
    from .admin_fase9 import painel_completo
    for i in itens:
        i['origem'] = CS.origem(i)
    area = area if area in dict(P.TEMAS) or area == 'geral' else 'fin'
    subs = []
    for i in itens:
        if i['tema'] == area and i['origem'] not in subs:
            subs.append(i['origem'])
    if 'manual' not in subs and area != 'geral':
        subs.append('manual')
    sub = sub if sub in subs else (subs[0] if subs else '')
    cp = painel_completo(request.state.orgao, sub) if sub in CS.ESQUEMA else None
    fin_pm = None
    if request.state.orgao['tipo'] == 'legislativo':  # 23/11/2026: finanças da Prefeitura por fonte pública
        from .coletores import financas_prefeitura as FP
        from .painel_blocos import _data
        g = FP.atual(b); rs = g.get('resumo') or {}
        fin_pm = {'tem': bool(rs), 'origem': {'cliente': 'Prefeitura cliente do portal (API pública do painel dela)'}.get(rs.get('origem'), FP.MODOS.get(rs.get('origem'), '')),
                  'periodo': rs.get('periodo', ''), 'fonte': rs.get('fonte', ''), 'coletado': _data(rs.get('coletado_em')), 'falha': _data(g.get('falha_em')), 'falha_msg': g.get('falha_msg', ''),
                  'cadastrada': any(f['fonte'] == 'financas_prefeitura' for f in fontes)}
    return T('indicadores', request, u, itens=itens, fin_pm=fin_pm, fontes=fontes, coletas=coletas, hist=hist, max_dest=P.MAX_DESTAQUES, aviso_cert=aviso_cert, origem_iegm=_origem_iegm(),
             so_ext=so_ext, todos=todos, destaques_lista=[i for i in itens if i['destaque']], areas=areas, opcoes_area=opcoes, areas_tema=AREAS_TEMA, temas=P.TEMAS, area=area, subs=[(k, CS.NOMES.get(k, k)) for k in subs], sub=sub, cp=cp,
             da_aba=[i for i in itens if i['tema'] == area and (i['origem'] == sub or (sub == 'manual' and i['modo'] == 'manual'))])

def coleta_falhou(ind):
    """A última tentativa de coleta automática falhou (ou nunca deu certo): libera o lançamento manual de reserva."""
    return ind['modo'] == 'automatico' and bool(ind['ultima_tentativa']) and (not ind['ultima_ok'] or ind['ultima_ok'] < ind['ultima_tentativa'])

FONTES_PAINEL = ('ibge', 'cnes', 'inep', 'iegm', 'mds', 'pni', 'painel', 'financas', 'financas_prefeitura', 'financas_camara')
# nomes de área usados pelas seções temáticas do painel (nomes das funções de governo, Portaria MOG 42/1999)
AREAS_TEMA = ('Saúde', 'Educação', 'Assistência Social')

def coletar_agora(o, so=None):
    """Roda as fontes ativas do painel deste órgão (mesma rotina do worker, com registro em `coletas`)."""
    from .worker import rodar
    res = []
    from . import orgaos
    oo = orgaos.por_id(o['id']) or o
    for f in db.todos(db.LOCAL, 'SELECT fonte, params FROM fontes WHERE orgao_id=%s AND ativo AND fonte = ANY(%s) ORDER BY fonte',
                      (o['id'], [so] if so else list(FONTES_PAINEL))):
        from . import sistemas as SIS
        pa = SIS.coleta_ajustada(oo, f['fonte'], f['params'])
        if pa is not None:
            res += rodar(dict(oo, fonte=f['fonte'], params=pa), f['fonte'], pa)
    return res

@r.post('/indicadores')
async def lista_post(request: Request):
    u = exige(request, 'config'); _mods(request, u)
    f = await ler_form(request)
    o = request.state.orgao
    if f.get('acao') == 'areas':
        b = o['banco']
        mud = []
        for a in db.todos(b, 'SELECT * FROM areas_unidades'):
            nova = re.sub(r'\s+', ' ', f.get(f"area_{a['codigo']}", a['area'])).strip()[:60]
            volta = f.get(f"sugestao_{a['codigo']}") == '1'
            if volta and a['origem'] == 'admin':
                db.exe(b, "UPDATE areas_unidades SET origem='sugestao', usuario=%s, atualizado_em=now() WHERE codigo=%s", (u['nome'], a['codigo']))
                mud.append(f"{a['unidade']}: volta à sugestão")
            elif nova and nova != a['area']:
                db.exe(b, "UPDATE areas_unidades SET area=%s, origem='admin', usuario=%s, atualizado_em=now() WHERE codigo=%s", (nova, u['nome'], a['codigo']))
                mud.append(f"{a['unidade']}: {a['area']} → {nova}")
        if mud:
            P.historico(b, None, u['nome'], 'Agrupamento das unidades por área: ' + '; '.join(mud)[:280])
            auditar(request, 'Painel de indicadores: agrupamento das unidades por área alterado (' + '; '.join(mud)[:200] + ')')
        return ir('/admin/indicadores', f'{len(mud)} unidade(s) alterada(s) no agrupamento por área. A sugestão automática volta na próxima coleta para as marcadas.' if mud else 'Nada mudou.', request)
    if f.get('acao') == 'coletar':
        res = await run_in_threadpool(coletar_agora, o)
        ok = sum(1 for x in res if x[1]); falhas = [x for x in res if not x[1]]
        auditar(request, f'Painel de indicadores: coleta manual ({ok} ok, {len(falhas)} com falha)')
        msg = f'Coleta concluída: {ok} etapa(s) sem erro' + (f"; {len(falhas)} com falha ({'; '.join(x[3][:80] for x in falhas)})" if falhas else '') + '.'
        return ir('/admin/indicadores', msg, request)
    return ir('/admin/indicadores', '', request)

@r.get('/indicadores/{iid}')
def editar(request: Request, iid: int):
    u = exige(request, 'config'); _mods(request, u)
    b = request.state.orgao['banco']
    ind = db.um(b, 'SELECT * FROM indicadores WHERE id=%s', (iid,))
    if not ind:
        raise HTTPException(404, 'Indicador não encontrado.')
    serie = list(reversed(P.serie(b, iid)))
    hist = db.todos(b, 'SELECT * FROM indicador_historico WHERE indicador_id=%s ORDER BY id DESC LIMIT 50', (iid,))
    cat = P.CAT.get(ind['chave'], {})
    from . import config
    ult_coleta = db.um(db.LOCAL, "SELECT * FROM coletas WHERE orgao_slug=%s AND split_part(fonte, ':', 1)=%s ORDER BY id DESC LIMIT 1", (request.state.orgao['slug'], ind['coletor'])) if ind['coletor'] else None
    return T('indicador', request, u, i=ind, serie=serie, hist=hist, exibir=P.exibir, faixas=P.FAIXAS_IEGM, tema_nome=P.TEMA_NOME[ind['tema']],
             link=P.link_fonte(ind, request.state.orgao), aviso=P.aviso_antigo(ind), alternavel=cat.get('alternavel'), reserva=cat.get('reserva') or coleta_falhou(ind),
             credencial=_origem_iegm() if ind['coletor'] == 'iegm' else None, ult_coleta=ult_coleta)

@r.post('/indicadores/{iid}')
async def editar_post(request: Request, iid: int):
    u = exige(request, 'config'); _mods(request, u)
    f = await ler_form(request)
    b = request.state.orgao['banco']
    ind = db.um(b, 'SELECT * FROM indicadores WHERE id=%s', (iid,))
    if not ind:
        raise HTTPException(404, 'Indicador não encontrado.')
    volta = f'/admin/indicadores/{iid}'
    acao = f.get('acao')
    if acao == 'config':
        curto = re.sub(r'\s+', ' ', f.get('titulo_curto', '')).strip()
        if not curto or len(curto) > 32:
            return ir(volta, 'O título curto do cartão é obrigatório e tem no máximo 32 caracteres (o nome completo continua na página do indicador).', request)
        desc = f.get('descricao', '')[:1200]
        if TOM_PROPAGANDA.search(desc) and desc != ind['descricao']:
            return ir(volta, 'Texto explicativo recusado: use linguagem neutra, sem nomes de agentes políticos, adjetivos de promoção ou exclamações (o painel continua no ar no período eleitoral como transparência; Constituição, art. 37, § 1º).', request)
        try:
            meta = _num(f.get('meta'))
            ordem = int(f.get('ordem') or ind['ordem'])
        except ValueError:
            return ir(volta, 'Meta e ordem precisam ser números.', request)
        destaque = f.get('destaque') == '1'
        if destaque and not ind['destaque'] and db.um(b, 'SELECT count(*) n FROM indicadores WHERE destaque AND id<>%s', (iid,))['n'] >= P.MAX_DESTAQUES:
            return ir(volta, f'Já há {P.MAX_DESTAQUES} indicadores em destaque na página inicial. Tire um deles antes.', request)
        meta_bl = f.get('meta_base_legal', '')[:400]
        if meta is not None and not meta_bl:
            return ir(volta, 'Informe a base legal (ou o documento) que define a meta.', request)
        antes = {k: ind[k] for k in ('titulo_curto', 'descricao', 'meta', 'meta_base_legal', 'visivel', 'destaque', 'ordem')}
        depois = {'titulo_curto': curto, 'descricao': desc, 'meta': meta, 'meta_base_legal': meta_bl, 'visivel': f.get('visivel') == '1', 'destaque': destaque, 'ordem': ordem}
        db.exe(b, 'UPDATE indicadores SET titulo_curto=%s, descricao=%s, meta=%s, meta_base_legal=%s, visivel=%s, destaque=%s, ordem=%s WHERE id=%s',
               (curto, desc, meta, meta_bl, depois['visivel'], destaque, ordem, iid))
        mud = [k for k in antes if (float(antes[k]) if k == 'meta' and antes[k] is not None else antes[k]) != depois[k]]
        if mud:
            P.historico(b, iid, u['nome'], 'Configuração alterada: ' + ', '.join(mud), {k: antes[k] for k in mud}, {k: depois[k] for k in mud})
            auditar(request, f"Painel de indicadores: {ind['nome']} — alterado ({', '.join(mud)})")
        return ir(volta, 'Indicador atualizado.' if mud else 'Nada mudou.', request)
    cat = P.CAT.get(ind['chave'], {})
    if acao == 'modo':
        if not cat.get('alternavel'):
            return ir(volta, 'Este indicador não tem modo de atualização alternável.', request)
        novo = 'automatico' if f.get('modo') == 'automatico' else 'manual'
        if novo == ind['modo']:
            return ir(volta, 'Nada mudou.', request)
        grupo = [c['chave'] for c in P.CATALOGO if c.get('alternavel') and c['coletor'] == ind['coletor']]
        for x in db.todos(b, 'SELECT id, modo FROM indicadores WHERE chave = ANY(%s)', (grupo,)):
            db.exe(b, 'UPDATE indicadores SET modo=%s WHERE id=%s', (novo, x['id']))
            P.historico(b, x['id'], u['nome'], f"Modo de atualização: {x['modo']} → {novo}", {'modo': x['modo']}, {'modo': novo})
        rot = 'automático (acesso anônimo do TCESP)' if novo == 'automatico' else 'manual'
        auditar(request, f"Painel de indicadores: IEG-M — modo de atualização alterado para {rot} ({len(grupo)} indicadores)")
        return ir(volta, f'Modo de atualização do IEG-M: {rot}.', request)
    if acao == 'coletar':
        if not ind['coletor']:
            return ir(volta, 'Este indicador não tem coletor.', request)
        res = await run_in_threadpool(coletar_agora, request.state.orgao, ind['coletor'])
        auditar(request, f"Painel de indicadores: coleta manual da fonte {ind['coletor']}")
        if not res:
            return ir(volta, 'Nada a coletar: a fonte está desligada, sem credencial ou o indicador está em modo manual.', request)
        return ir(volta, ' '.join(('OK: ' if x[1] else 'FALHA: ') + x[3][:160] for x in res), request)
    if acao == 'lancar':
        if ind['modo'] != 'manual' and not cat.get('reserva') and not coleta_falhou(ind):
            return ir(volta, 'Este indicador tem fonte automática que está funcionando: o valor vem do coletor. O lançamento manual fica disponível quando a consulta falhar.', request)
        fonte_inf = re.sub(r'\s+', ' ', f.get('fonte_informada', '')).strip()[:200]
        if len(fonte_inf) < 3:
            return ir(volta, 'Informe a fonte do valor lançado (documento, órgão ou sistema de onde ele veio).', request)
        periodo = f.get('periodo', '').strip()[:40]
        motivo = f.get('motivo', '').strip()
        n0 = f.get('nota', '').strip()
        nota = (f'Fonte: {fonte_inf}' + (f' · {n0}' if n0 else ''))[:300]
        try:
            data_ref = date.fromisoformat(f.get('data_ref', ''))
        except ValueError:
            return ir(volta, 'Informe a data de referência (fim do período).', request)
        if not periodo or len(motivo) < 10:
            return ir(volta, 'Informe o período e o motivo do lançamento (pelo menos 10 caracteres, com o documento de origem).', request)
        if CPF.search(nota + motivo):
            return ir(volta, 'Não inclua CPF (LGPD).', request)
        if ind['formato'] == 'faixa':
            texto, valor = f.get('texto', ''), None
            if texto not in P.FAIXAS_IEGM:
                return ir(volta, 'Escolha a faixa publicada pelo Tribunal de Contas.', request)
        else:
            texto = ''
            try:
                valor = _num(f.get('valor'))
            except ValueError:
                valor = None
            if valor is None:
                return ir(volta, 'Informe o valor como número (ex.: 215,4).', request)
        antes = db.um(b, 'SELECT periodo, valor, texto, nota, origem, motivo FROM indicador_valores WHERE indicador_id=%s AND periodo=%s', (iid, periodo))
        P.gravar(b, ind['chave'], periodo, data_ref, valor, texto=texto, nota=nota, origem='manual', usuario=u['nome'], motivo=motivo)
        db.exe(b, 'UPDATE indicadores SET ultima_ok=now(), ultima_tentativa=now(), ultima_msg=%s WHERE id=%s', (f"lançamento manual por {u['nome']}", iid))
        P.historico(b, iid, u['nome'], f'Lançamento manual: {periodo} — motivo: {motivo[:200]}', antes, {'periodo': periodo, 'valor': valor, 'texto': texto, 'nota': nota})
        auditar(request, f"Painel de indicadores: lançamento manual em {ind['nome']} ({periodo}) — motivo: {motivo[:150]}")
        return ir(volta, 'Valor lançado e registrado no histórico e na auditoria.', request)
    if acao == 'excluir':
        vid = int(f.get('valor_id') or 0)
        motivo = f.get('motivo', '').strip()
        v = db.um(b, "SELECT * FROM indicador_valores WHERE id=%s AND indicador_id=%s AND origem='manual'", (vid, iid))
        if not v or len(motivo) < 10:
            return ir(volta, 'Para excluir um lançamento manual, informe o motivo (pelo menos 10 caracteres).', request)
        db.exe(b, 'DELETE FROM indicador_valores WHERE id=%s', (vid,))
        P.historico(b, iid, u['nome'], f"Lançamento manual excluído: {v['periodo']} — motivo: {motivo[:200]}", {'periodo': v['periodo'], 'valor': v['valor'], 'texto': v['texto'], 'motivo': v['motivo']}, None)
        auditar(request, f"Painel de indicadores: lançamento de {ind['nome']} ({v['periodo']}) excluído — motivo: {motivo[:150]}")
        return ir(volta, 'Lançamento excluído e registrado.', request)
    return ir(volta, '', request)
