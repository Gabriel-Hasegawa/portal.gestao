"""Painel → e-SIC → Página do e-SIC (09/12/2026, PNTP 12.1, 12.5 e 12.6) e declaração anual de inexistência de
informações classificadas (12.8 e 12.9). Regras em app/sic.py. Fica fora de /atendimento/... porque a rota
/atendimento/{pid} (ficha do pedido) pegaria qualquer nome."""
from fastapi import APIRouter, Request
from . import db, atendimento as A, sic as SIC
from .admin import T
from .web import ler_form, ir, exige, auditar
from .admin_atendimento import _abas, _ctx, _autoridades
from . import atendimento as _A2

r = APIRouter(prefix='/_a')
VOLTA = '/admin/esic/pagina'
VOLTA_CL = '/admin/atendimento/classificadas'


def _tipos(b):
    try:
        return [x['tipo'] for x in db.todos(b, 'SELECT tipo, count(*) n FROM legislacao GROUP BY tipo ORDER BY n DESC, tipo')]
    except Exception:
        return []


def _ident(b):
    i = db.cfg(b, "identidade", {}) or {}
    return {k: (i.get(k) or "") for k in ("endereco", "telefone", "email", "horario")}


@r.get('/esic/pagina')
def pagina(request: Request):
    u = exige(request, 'atendimento_config')
    o = request.state.orgao; b = o['banco']
    c = A.conf(b)
    nome, url, ato = SIC.norma(b, c)
    sug = [] if ato else SIC.sugestoes_norma(b)
    from . import sistemas as SIS
    return T('esic_pagina', request, u, A=A, abas=_abas('pagina', 'esic', b), c=c, ato=ato, norma_nome=nome, norma_url=url, sugestoes=sug,
             tipos_leg=_tipos(b), autoridades=_autoridades(b), ident=_ident(b), externo=SIS.conf(b).get('esic'), **_ctx('esic'))


@r.post('/esic/pagina')
async def pagina_post(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    b = request.state.orgao['banco']
    c = A.conf(b)
    if f.get('acao') == 'usar_norma':
        lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
        if not lid or not db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)):
            return ir(VOLTA, 'Ato não encontrado na Legislação.', request)
        c['norma_legislacao_id'] = lid
        db.set_cfg(b, 'atendimento', c)
        auditar(request, 'e-SIC: norma local da LAI vinculada à Legislação')
        return ir(VOLTA, 'Norma vinculada. Ela já aparece na página do e-SIC.', request)
    for k in ('unidade', 'autoridade1_cargo', 'autoridade2_cargo', 'norma_nome', 'norma_url', 'autoridade_monitoramento'):
        c[k] = (f.get(k) or '').strip()[:300]
    for k, padrao in A.PRAZOS_PADRAO.items():  # 09/12/2026: prazos da norma local (só aparecem com o e-SIC em sistema externo)
        if k in f:
            v = str(f.get(k) or '').strip()
            if not v.isdigit() or not 1 <= int(v) <= 60:
                return ir(VOLTA, 'Os prazos são números de dias, de 1 a 60.', request)
            c[k] = int(v)
    if c['norma_url'] and not c['norma_url'].startswith(('https://', 'http://', '/')):
        return ir(VOLTA, 'O endereço da norma precisa começar com https:// (ou /).', request)
    lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
    c['norma_legislacao_id'] = lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None
    ids = {x['id'] for x in _autoridades(b)}
    for k in ('autoridade1_id', 'autoridade2_id'):
        v = str(f.get(k) or '')
        c[k] = int(v) if v.isdigit() and int(v) in ids else None
    if c.get('autoridade1_id') and c['autoridade1_id'] == c.get('autoridade2_id'):
        return ir(VOLTA, 'A autoridade da 2ª instância precisa ser outra pessoa.', request)
    db.set_cfg(b, 'atendimento', c)
    auditar(request, 'e-SIC: página do e-SIC (unidade, norma, autoridades) salva')
    return ir(VOLTA, 'Página do e-SIC salva.', request)


@r.post('/esic/classificadas/declarar')
async def declarar(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    b = request.state.orgao['banco']
    anos_ok = set(SIC.anos(b))
    if f.get('retirar'):
        a = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
        SIC.retirar(b, a)
        auditar(request, f'Informações classificadas: declaração de inexistência de {a} retirada')
        return ir(VOLTA_CL, f'Declaração de {a} retirada.', request)
    anos = sorted((a for a in anos_ok if f.get(f"ano_{a}")), reverse=True)
    if not anos:
        return ir(VOLTA_CL, 'Marque pelo menos um ano.', request)
    com = [a for a in anos if SIC.tem_no_ano(b, a)]
    if com:
        return ir(VOLTA_CL, f"Há informação classificada cadastrada em {', '.join(map(str, com))}: a declaração de inexistência não cabe nesse ano.", request)
    for a in anos:
        SIC.declarar(b, a, f.get('texto', ''), u['nome'])
    auditar(request, f"Informações classificadas: declaração de inexistência de {', '.join(map(str, anos))}")
    return ir(VOLTA_CL, f"Declaração publicada para {', '.join(map(str, anos))}.", request)


@r.post('/esic/classificadas/conferir')
async def conferir(request: Request):
    exige(request, 'atendimento_config'); await ler_form(request)
    SIC.conferir(request.state.orgao['banco'])
    auditar(request, 'Informações classificadas: rol conferido')
    return ir(VOLTA_CL, 'Rol marcado como conferido hoje.', request)


# ---------- 09/12/2026: página da Ouvidoria (unidade, responsável, normas locais) ----------
VOLTA_OUV = '/admin/ouvidoria/pagina'


@r.get('/ouvidoria/pagina')
def ouvidoria_pagina(request: Request):
    u = exige(request, 'atendimento_config')
    b = request.state.orgao['banco']
    c = A.conf(b)
    from . import sistemas as SIS
    escolhidas = SIC.normas_ouvidoria(b, c)
    ids = {a['id'] for a in escolhidas}
    sug = [a for a in SIC.sugestoes_ouvidoria(b) if a['id'] not in ids]
    return T('ouvidoria_pagina', request, u, A=A, abas=_abas('pagina', 'ouvidoria', b), c=c, escolhidas=escolhidas, sugestoes=sug, ident=_ident(b),
             externo=SIS.conf(b).get('ouvidoria'), **_ctx('ouvidoria'))


@r.post('/ouvidoria/pagina')
async def ouvidoria_pagina_post(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    b = request.state.orgao['banco']
    c = A.conf(b)
    if f.get('acao') in ('incluir_norma', 'retirar_norma'):
        lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
        if not lid or not db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)):
            return ir(VOLTA_OUV, 'Ato não encontrado na Legislação.', request)
        lista = [i for i in (c.get('ouv_normas') or []) if i != lid]
        if f['acao'] == 'incluir_norma':
            if len(lista) >= 8:
                return ir(VOLTA_OUV, 'Até 8 normas na página da Ouvidoria.', request)
            lista.append(lid)
        c['ouv_normas'] = lista
        db.set_cfg(b, 'atendimento', c)
        auditar(request, 'Ouvidoria: normas locais da página alteradas')
        return ir(VOLTA_OUV, 'Norma incluída na página da Ouvidoria.' if f['acao'] == 'incluir_norma' else 'Norma retirada da página da Ouvidoria.', request)
    for k in ('unidade_ouvidoria', 'ouvidor'):
        c[k] = (f.get(k) or '').strip()[:300]
    db.set_cfg(b, 'atendimento', c)
    auditar(request, 'Ouvidoria: página da Ouvidoria salva')
    return ir(VOLTA_OUV, 'Página da Ouvidoria salva.', request)


# ---------- 09/12/2026: números do relatório informados quando o serviço funciona em sistema externo ----------
def _volta_num(s, ano):
    return f'/admin/atendimento/numeros?s={s}&ano={ano}'


@r.get('/atendimento/numeros')
def numeros(request: Request, s: str = 'esic', ano: int = 0):
    u = exige(request, 'atendimento_config')
    b = request.state.orgao['banco']
    s = 'ouvidoria' if s == 'ouvidoria' else 'esic'
    hoje = A.hoje()
    ano = ano if 2000 <= ano <= hoje.year else hoje.year - 1
    from . import sistemas as SIS
    man = A.numeros_manuais(b, s)
    campos = A.ROTULOS_EST if s == 'esic' else A.NUMEROS_OUV
    return T('atendimento_numeros_manuais', request, u, A=A, abas=_abas('numeros', s, b), s=s, ano=ano, anos=list(range(hoje.year, hoje.year - 8, -1)),
             campos=campos, valores=man.get(str(ano)) or {}, link_num=A.link_numeros(b, s), informados=sorted(man, reverse=True), externo=SIS.conf(b).get(s), **_ctx(s))


@r.post('/atendimento/numeros')
async def numeros_post(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    b = request.state.orgao['banco']
    s = 'ouvidoria' if f.get('s') == 'ouvidoria' else 'esic'
    a = str(f.get('ano') or '')
    if not a.isdigit() or not 2000 <= int(a) <= A.hoje().year:
        return ir(_volta_num(s, A.hoje().year - 1), 'Ano inválido.', request)
    ano = int(a)
    if f.get('acao') in ('link', 'tirar_link'):  # 16/12/2026: o sistema externo já publica os números
        from . import sistemas as SIS
        url = '' if f['acao'] == 'tirar_link' else (f.get('link') or '').strip()
        if url and not SIS.url_valida(url):
            return ir(_volta_num(s, ano), 'Endereço inválido: use o endereço completo, começando por https://.', request)
        A.salvar_link_numeros(b, s, url)
        auditar(request, f'{s}: link dos números no sistema externo ' + ('salvo' if url else 'retirado'))
        return ir(_volta_num(s, ano), 'Link salvo: aparece no relatório do portal.' if url else 'Link retirado.', request)
    if f.get('acao') == 'apagar':
        A.salvar_numeros(b, s, ano, None)
        auditar(request, f'{s}: números informados de {ano} apagados')
        return ir(_volta_num(s, ano), f'Números de {ano} apagados.', request)
    campos = A.ROTULOS_EST if s == 'esic' else A.NUMEROS_OUV
    val = {}
    for k, nome in campos:
        v = str(f.get(k) or '').strip().replace(',', '.')
        if v == '':
            continue
        try:
            n = float(v)
        except ValueError:
            return ir(_volta_num(s, ano), f'{nome}: use só números.', request)
        if n < 0:
            return ir(_volta_num(s, ano), f'{nome}: o número não pode ser negativo.', request)
        val[k] = (round(n, 1) if k == 'dias_medios' else int(n))
    if not val:
        return ir(_volta_num(s, ano), 'Preencha pelo menos um número.', request)
    A.salvar_numeros(b, s, ano, val, (f.get('fonte') or '').strip())
    auditar(request, f'{s}: números de {ano} informados ({len(val)} indicadores)')
    return ir(_volta_num(s, ano), f'Números de {ano} salvos. Já aparecem no relatório do portal.', request)


# ---------- 16/12/2026: relatórios avulsos quando o serviço é externo (Ouvidoria, e-SIC e Protocolo) ----------
from . import relatorios_atend as RA

def _svc_rel(s):
    if s == 'protocolo':
        return dict(svc={'chave': 'protocolo', 'nome': 'Protocolo digital', 'portal': '/protocolo'}, servico='protocolo')
    return _ctx(s)

@r.get('/protocolo')
def protocolo_painel(request: Request):
    exige(request, 'atendimento_config')
    from starlette.responses import RedirectResponse
    return RedirectResponse('/admin/relatorios-atendimento?s=protocolo', status_code=303)

@r.get('/relatorios-atendimento')
def relatorios_avulsos(request: Request, s: str = 'esic'):
    u = exige(request, 'atendimento_config')
    o = request.state.orgao; b = o['banco']
    s = s if s in RA.SERVICOS else 'esic'
    from . import sistemas as SIS
    ext = SIS.conf(b).get(s)
    abas = _abas('relatorios', s, b) if s != 'protocolo' else [('/admin/relatorios-atendimento?s=protocolo', 'Relatórios publicados', True), ('/admin/sistemas-terceiros', 'Endereço do sistema', False)]
    return T('atendimento_relatorios_avulsos', request, u, abas=abas, s=s, nome_svc=RA.SERVICOS[s], portal=RA.PORTAL[s], itens=RA.listar(b, s), externo=ext,
             aceitos=RA.ACEITOS, anos=list(range(_A2.hoje().year, _A2.hoje().year - 10, -1)), **_svc_rel(s))

@r.post('/relatorios-atendimento')
async def relatorios_avulsos_post(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    o = request.state.orgao
    s = f.get('s') if f.get('s') in RA.SERVICOS else 'esic'
    volta = f'/admin/relatorios-atendimento?s={s}'
    if f.get('acao') == 'apagar':
        ok = RA.remover(o, int(f['id']) if str(f.get('id') or '').isdigit() else 0, s)
        if ok:
            auditar(request, f'{RA.SERVICOS[s]}: relatório apagado')
        return ir(volta, 'Relatório apagado.' if ok else 'Relatório não encontrado.', request)
    arq = f.get('arquivo')
    if not arq or not getattr(arq, 'filename', ''):
        return ir(volta, 'Não publicado: escolha o arquivo.', request)
    ano = int(f['ano']) if str(f.get('ano') or '').isdigit() else None
    try:
        dados = await arq.read(RA.AX.LIMITE + 1)
        RA.salvar(o, s, dados, f.get('titulo'), ano, u['nome'])
    except ValueError as e:
        return ir(volta, f'Não publicado: {e}', request)
    auditar(request, f"{RA.SERVICOS[s]}: relatório publicado ({f.get('titulo')})")
    return ir(volta, 'Relatório publicado na página do serviço.', request)
