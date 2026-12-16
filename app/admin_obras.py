"""Painel — Obras (16/12/2026; PNTP 10.1 a 10.4; Prefeitura e Câmara)."""
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from . import obras as OB, legis_arquivos as LA, config, db
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
VOLTA = '/admin/obras'
ABAS = {'lista': 'Obras', 'paralisadas': 'Paralisadas e declaração', 'sugestoes': 'Sugestões dos contratos'}
PARTES = {'dados': 'Dados e localização', 'planilha': 'Planilha contratada', 'medicoes': 'Medições e pagamentos', 'arquivos': 'Fotos e documentos'}
MODELO = ('item;descrição;unidade;quantidade;preço unitário;total\n'
          '1.1;Locação da obra com gabarito de madeira;m²;250,00;12,35;3087,50\n'
          '2.1;Concreto usinado fck 25 MPa, lançado e adensado;m³;18,50;612,40;11329,40\n')


def _centro(o):
    try:
        from . import vitrine as VT
        return VT.centro(o.get('ibge'))
    except Exception:
        return None


def _data(s, rot, obrig=False):
    s = (s or '').strip()
    if not s:
        if obrig:
            raise ValueError(f'{rot}: informe a data')
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f'{rot}: data inválida')


def _num(s, rot, obrig=False):
    try:
        v = OB.num(s)
    except ValueError:
        raise ValueError(f'{rot}: número inválido')
    if v is None and obrig:
        raise ValueError(f'{rot}: obrigatório')
    return v


def _link(s):
    s = (s or '').strip()
    if s and not (s.startswith('https://') or s.startswith('http://') or LA.local(s)):
        raise ValueError('Link: use um endereço completo (https://…)')
    return s


@r.get('/obras')
def tela(request: Request, aba: str = 'lista', id: int = 0, parte: str = 'dados', novo: str = '', mid: int = 0, q: str = '', situacao: str = ''):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    aba = aba if aba in ABAS else 'lista'; parte = parte if parte in PARTES else 'dados'
    x = OB.uma(b, id) if id else None
    if id and not x:
        raise HTTPException(404)
    med = None; vig = OB.declaracao_vigente(b) if aba == 'paralisadas' and not id else None
    if x and mid:
        med = next((m for m in OB.medicoes(b, x['id']) if m['id'] == mid), None)
    return T('obras', request, u, aba=aba, ABAS=ABAS, PARTES=PARTES, parte=parte, x=x, form=bool(x or novo), med=med, nova_med=bool(novo and x),
             obras=OB.listar(b, situacao=situacao, q=q) if aba == 'lista' and not (x or novo) else [], q=q, situacao=situacao,
             itens=OB.itens(b, x['id']) if x else [], medicoes=OB.medicoes(b, x['id']) if x else [], arquivos=OB.arquivos(b, x['id']) if x else [],
             pagamentos=OB.pagamentos(b, x) if x and parte == 'medicoes' else [],
             paralisadas=OB.paralisadas(b) if aba == 'paralisadas' else [], declaracoes=OB.declaracoes(b) if aba == 'paralisadas' else [],
             vigente=vig, vigente_ate=vig['data_ref'] + timedelta(days=OB.VALIDADE_DECLARACAO) if vig else None,
             texto_decl=OB.texto_declaracao(o['nome'], config.hoje()),
             sugestoes=OB.sugestoes(b) if aba == 'sugestoes' else [], SIT=OB.SITUACOES, TIPOS=OB.TIPOS, ARQ=OB.ARQUIVOS,
             centro=_centro(o), hoje=config.hoje())


@r.get('/obras/modelo-planilha.csv')
def modelo(request: Request):
    exige(request, 'editar')
    return Response(MODELO.encode('utf-8-sig'), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="modelo-planilha-obra.csv"'})


@r.get('/obras/declaracao/{did}.pdf')
def declaracao_pdf(request: Request, did: int):
    exige(request, 'editar'); o = request.state.orgao
    d = db.um(o['banco'], 'SELECT * FROM obra_declaracoes WHERE id=%s', (did,))
    if not d:
        raise HTTPException(404)
    return Response(OB.pdf_declaracao(d, o['nome'], o.get('municipio') or ''), media_type='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="declaracao-obras-paralisadas-{d["data_ref"]}.pdf"'})


def _dados_obra(f):
    if not (f.get('titulo') or '').strip():
        raise ValueError('Informe o nome da obra.')
    sit = f.get('situacao') if f.get('situacao') in OB.SITUACOES else 'andamento'
    pos = OB.coordenadas(f.get('coord'))
    if (f.get('coord') or '').strip() and not pos:
        raise ValueError('Localização: use "latitude, longitude" (ex.: -22.4567, -50.1234) ou cole o link do Google Maps.')
    pc = _num(f.get('percentual'), 'Percentual') or 0
    if not 0 <= pc <= 100:
        raise ValueError('Percentual: entre 0 e 100.')
    d = dict(titulo=f['titulo'].strip()[:200], objeto=(f.get('objeto') or '').strip()[:4000], tipo=(f.get('tipo') or '')[:60], categoria=(f.get('categoria') or '')[:80],
             endereco=(f.get('endereco') or '')[:300], bairro=(f.get('bairro') or '')[:120], lat=pos[0] if pos else None, lon=pos[1] if pos else None,
             empresa=(f.get('empresa') or '')[:200], empresa_cnpj=(f.get('empresa_cnpj') or '')[:20],
             contrato_id=int(f['contrato_id']) if str(f.get('contrato_id') or '').isdigit() else None, contrato_numero=(f.get('contrato_numero') or '')[:60],
             processo=(f.get('processo') or '')[:60], valor=_num(f.get('valor'), 'Valor'), fonte_recurso=(f.get('fonte_recurso') or '')[:200],
             inicio=_data(f.get('inicio'), 'Início'), previsao=_data(f.get('previsao'), 'Previsão de conclusão'), conclusao=_data(f.get('conclusao'), 'Conclusão'),
             situacao=sit, percentual=100 if sit == 'concluida' and not pc else pc,
             par_motivo=(f.get('par_motivo') or '').strip()[:2000], par_responsavel=(f.get('par_responsavel') or '').strip()[:200],
             par_desde=_data(f.get('par_desde'), 'Paralisada desde'), par_reinicio=_data(f.get('par_reinicio'), 'Previsão de reinício'),
             responsavel_tecnico=(f.get('responsavel_tecnico') or '')[:200], fiscal=(f.get('fiscal') or '')[:200], publicado=f.get('publicado') == '1')
    if sit == 'paralisada' and not (d['par_motivo'] and d['par_responsavel'] and d['par_reinicio']):
        raise ValueError('Obra paralisada: informe o motivo, o responsável pela paralisação e a data prevista de reinício (exigência do PNTP 10.4).')
    if sit == 'concluida' and not d['conclusao']:
        raise ValueError('Obra concluída: informe a data de conclusão.')
    return d


@r.post('/obras')
async def salvar(request: Request):
    u = exige(request, 'editar'); o = request.state.orgao; b = o['banco']
    f = await ler_form(request)
    acao = f.get('acao') or 'salvar'
    oid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    ficha = lambda p: f'{VOLTA}?id={oid}&parte={p}'
    try:
        if acao == 'apagar' and oid:
            OB.remover(b, oid); auditar(request, f'Obras: obra {oid} apagada')
            return ir(VOLTA, 'Obra apagada.', request)
        if acao == 'de_contrato':
            nid = OB.de_contrato(b, int(f.get('contrato') or 0), u['nome'])
            auditar(request, f'Obras: obra {nid} criada do contrato {f.get("contrato")}')
            return ir(f'{VOLTA}?id={nid}', 'Obra criada a partir do contrato, ainda não publicada. Complete a localização, a situação e o percentual e marque "Publicar no portal".', request)
        if acao == 'declarar':
            dr = _data(f.get('data_ref'), 'Data de referência', True)
            if not (f.get('declarante') or '').strip():
                raise ValueError('Informe o nome de quem declara.')
            did = OB.salvar_declaracao(b, dr, f['declarante'].strip()[:160], (f.get('cargo') or '').strip()[:160],
                                       (f.get('texto') or '').strip()[:3000] or OB.texto_declaracao(o['nome'], dr), u['nome'])
            auditar(request, f'Obras: declaração de inexistência de obras paralisadas ({dr})')
            return ir(f'{VOLTA}?aba=paralisadas', f'Declaração gerada (nº {did}). Baixe o PDF, assine e, se quiser, envie a versão assinada. Ela já aparece no portal.', request)
        if acao == 'assinada':
            did = int(f.get('declaracao') or 0); arq = f.get('arquivo')
            if not (arq is not None and getattr(arq, 'filename', '')):
                raise ValueError('Escolha o PDF assinado.')
            url, _ = LA.guardar(o, await arq.read(LA.LIMITE + 1))
            db.exe(b, 'UPDATE obra_declaracoes SET url_assinada=%s WHERE id=%s', (url, did))
            auditar(request, f'Obras: declaração {did} assinada enviada')
            return ir(f'{VOLTA}?aba=paralisadas', 'Declaração assinada publicada.', request)
        if acao == 'apagar_declaracao':
            did = int(f.get('declaracao') or 0)
            d = db.um(b, 'SELECT url_assinada FROM obra_declaracoes WHERE id=%s', (did,))
            if d:
                LA.apagar(o, d['url_assinada'])
                db.exe(b, 'DELETE FROM obra_declaracoes WHERE id=%s', (did,))
            auditar(request, f'Obras: declaração {did} apagada')
            return ir(f'{VOLTA}?aba=paralisadas', 'Declaração apagada.', request)
        if acao == 'planilha' and oid:
            arq = f.get('arquivo')
            if not (arq is not None and getattr(arq, 'filename', '')):
                raise ValueError('Escolha o arquivo CSV da planilha.')
            linhas = OB.ler_planilha(await arq.read(5 * 1024 * 1024))
            OB.gravar_planilha(b, oid, linhas)
            auditar(request, f'Obras: planilha contratada da obra {oid} ({len(linhas)} itens)')
            return ir(ficha('planilha'), f'Planilha importada: {len(linhas)} item(ns).', request)
        if acao == 'medicao' and oid:
            mid = int(f['mid']) if str(f.get('mid') or '').isdigit() else None
            pc = _num(f.get('percentual'), 'Percentual acumulado')
            if pc is not None and not 0 <= pc <= 100:
                raise ValueError('Percentual acumulado: entre 0 e 100.')
            d = dict(numero=int(f.get('numero') or 1) if str(f.get('numero') or '1').isdigit() else 1, data=_data(f.get('data'), 'Data da medição', True),
                     periodo_ini=_data(f.get('periodo_ini'), 'Período (início)'), periodo_fim=_data(f.get('periodo_fim'), 'Período (fim)'),
                     valor_medido=_num(f.get('valor_medido'), 'Valor medido') or 0, valor_pago=_num(f.get('valor_pago'), 'Valor pago') or 0,
                     data_pagamento=_data(f.get('data_pagamento'), 'Data do pagamento'), percentual=pc, obs=(f.get('obs') or '')[:1000], url=_link(f.get('url')))
            arq = f.get('boletim')
            if arq is not None and getattr(arq, 'filename', ''):
                d['url'], _ = LA.guardar(o, await arq.read(LA.LIMITE + 1))
            exe = None
            ex = f.get('execucao')
            if ex is not None and getattr(ex, 'filename', ''):
                exe = OB.ler_execucao(b, oid, await ex.read(5 * 1024 * 1024))
            else:
                q = {int(k[3:]): OB.num(v) for k, v in f.items() if k.startswith('qe_') and k[3:].isdigit() and str(v or '').strip()}
                if q:
                    exe = {k: v for k, v in q.items() if v}
            mid = OB.salvar_medicao(b, oid, d, exe, mid, u["nome"])
            fotos = (await request.form()).getlist("fotos")
            for ft in fotos:
                if ft is not None and getattr(ft, 'filename', ''):
                    url, _ = LA.guardar(o, await ft.read(LA.LIMITE + 1))
                    db.exe(b, 'INSERT INTO obra_arquivos (obra_id, medicao_id, tipo, titulo, url, criado_por) VALUES (%s,%s,%s,%s,%s,%s)',
                           (oid, mid, 'foto', f"Medição {d['numero']}", url, u['nome']))
            auditar(request, f'Obras: medição {d["numero"]} da obra {oid}')
            return ir(ficha('medicoes'), 'Medição salva.', request)
        if acao == 'apagar_medicao' and oid:
            db.exe(b, 'DELETE FROM obra_medicoes WHERE id=%s AND obra_id=%s', (int(f.get('mid') or 0), oid))
            auditar(request, f'Obras: medição apagada da obra {oid}')
            return ir(ficha('medicoes'), 'Medição apagada.', request)
        if acao == 'arquivo' and oid:
            tipo = f.get('tipo') if f.get('tipo') in OB.ARQUIVOS else 'outro'
            urls = []
            for arq in (await request.form()).getlist("arquivo"):
                if arq is not None and getattr(arq, 'filename', ''):
                    urls.append(LA.guardar(o, await arq.read(LA.LIMITE + 1))[0])
            if (f.get('url') or '').strip():
                urls.append(_link(f.get('url')))
            if not urls:
                raise ValueError('Envie o arquivo ou informe o link.')
            for url in urls:
                db.exe(b, 'INSERT INTO obra_arquivos (obra_id, tipo, titulo, url, criado_por) VALUES (%s,%s,%s,%s,%s)',
                       (oid, tipo, (f.get('titulo') or OB.ARQUIVOS[tipo])[:200], url, u['nome']))
            auditar(request, f'Obras: {len(urls)} arquivo(s) na obra {oid}')
            return ir(ficha('arquivos'), f'{len(urls)} arquivo(s) adicionado(s).', request)
        if acao == 'apagar_arquivo' and oid:
            a = db.um(b, 'SELECT url FROM obra_arquivos WHERE id=%s AND obra_id=%s', (int(f.get('aid') or 0), oid))
            if a:
                LA.apagar(o, a['url']); db.exe(b, 'DELETE FROM obra_arquivos WHERE id=%s', (int(f['aid']),))
            return ir(ficha('arquivos'), 'Arquivo apagado.', request)
        d = _dados_obra(f)
        nid = OB.salvar(b, d, oid, u['nome'])
        auditar(request, f'Obras: obra {nid} salva')
        return ir(f'{VOLTA}?id={nid}', 'Obra salva.' + (' Publicada em Transparência › Obras.' if d['publicado'] else ' Ainda não publicada.'), request)
    except ValueError as e:
        if acao == 'salvar':
            return ir(f'{VOLTA}?id={oid}' if oid else f'{VOLTA}?novo=1', f'Não salvo: {e}', request)
        if acao in ('declarar', 'assinada'):
            return ir(f'{VOLTA}?aba=paralisadas', f'Não salvo: {e}', request)
        return ir(ficha({'planilha': 'planilha', 'medicao': 'medicoes'}.get(acao, 'arquivos')) if oid else VOLTA, f'Não salvo: {e}', request)
