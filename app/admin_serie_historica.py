"""Painel: série histórica das métricas da Transparência (07/12/2026).

- Cobertura: cada métrica × ano, com a situação (parcial, aberto, fechado, sem dado).
- Apurar agora (DTIC e administrador).
- Carga histórica: pedir anos anteriores; o worker executa um por vez com os coletores do órgão.
- Revisões: quando a origem muda um período fechado, o controle interno ou o administrador aceita ou recusa, com motivo
  (as aceitas aparecem no portal, na página da métrica)."""
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from . import config, db, serie_historica as SH
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')

@r.get('/serie-historica')
def tela(request: Request):
    u = exige(request, 'pntp_ver')
    o = request.state.orgao; b = o['banco']; hoje = config.hoje()
    mets = SH.do_orgao(o)
    sit = {(x['metrica'], x['ano']): x for x in db.todos(b, "SELECT metrica, ano, valor, parcial, fechado FROM serie_historica WHERE mes=0 AND recorte=''")}
    anos = sorted({a for _, a in sit} | {hoje.year}, reverse=True)
    pend = db.todos(b, "SELECT * FROM serie_historica_revisoes WHERE situacao='pendente' ORDER BY ano DESC, metrica, mes, recorte LIMIT 200")
    decididas = db.todos(b, "SELECT * FROM serie_historica_revisoes WHERE situacao<>'pendente' ORDER BY decidida_em DESC LIMIT 30")
    cargas = db.todos(b, 'SELECT * FROM serie_historica_cargas ORDER BY id DESC LIMIT 30')
    fontes = sorted(SH._fontes(o))
    return T('serie_historica', request, u, mets=mets, sit=sit, anos=anos, revs=pend, decididas=decididas, cargas=cargas, fontes=fontes, fmt=SH.fmt,
             mes_nome=SH.MES_CURTO, st=db.cfg(b, 'serie_historica', {}) or {}, anos_carga=list(range(hoje.year - 1, hoje.year - 13, -1)), hoje=hoje)

@r.post('/serie-historica')
async def acao(request: Request):
    f = await ler_form(request)
    o = request.state.orgao; b = o['banco']
    a = f.get('acao')
    if a == 'apurar':
        u = exige(request, 'pntp_ver')
        res = await run_in_threadpool(SH.apurar, o)
        auditar(request, f"Série histórica: apuração manual ({res['gravadas']} valor(es) gravado(s), {res['revisoes']} revisão(ões) nova(s))")
        msg = f"Apuração concluída: {res['gravadas']} valor(es) atualizado(s), {res['revisoes']} revisão(ões) nova(s)."
        if res['erros']:
            msg += f" {len(res['erros'])} métrica(s) com erro: {res['erros'][0]}"
        return ir('/admin/serie-historica', msg, request)
    if a == 'carga':
        u = exige(request, 'pntp_ver')
        ano_atual = config.hoje().year
        anos = []
        form = await request.form()  # o Starlette guarda o formulário já lido; getlist pega todas as caixas marcadas
        for x in form.getlist('anos'):
            try:
                v = int(x)
            except ValueError:
                continue
            if 2000 <= v < ano_atual:
                anos.append(v)
        if not anos:
            return ir('/admin/serie-historica', 'Escolha ao menos um ano encerrado para a carga.', request)
        n = SH.pedir_carga(b, sorted(set(anos), reverse=True), u['nome'])
        auditar(request, f"Série histórica: carga pedida para {', '.join(map(str, sorted(set(anos))))}")
        return ir('/admin/serie-historica', f'{n} ano(s) na fila. O serviço de coleta roda um ano por vez; acompanhe aqui.', request)
    if a in ('aceitar', 'recusar'):
        u = exige(request, 'pntp_marcar')
        motivo = (f.get('motivo') or '').strip()
        if len(motivo) < 10:
            return ir('/admin/serie-historica', 'Escreva o motivo da decisão (ao menos 10 caracteres). Ele fica registrado e, se aceita, aparece no portal.', request)
        try:
            rid = int(f.get('id') or 0)
        except ValueError:
            rid = 0
        rv = SH.decidir_revisao(b, rid, a == 'aceitar', motivo, u['nome'])
        if not rv:
            return ir('/admin/serie-historica', 'Revisão não encontrada ou já decidida.', request)
        auditar(request, f"Série histórica: revisão {rid} ({rv['metrica']} {rv['mes']}/{rv['ano']} {rv['recorte'] or 'total'}) {'aceita' if a == 'aceitar' else 'recusada'}: {motivo[:200]}")
        return ir('/admin/serie-historica', 'Revisão aceita: o valor novo está no portal, com o motivo.' if a == 'aceitar' else 'Revisão recusada: o valor fechado continua no portal.', request)
    return ir('/admin/serie-historica', '', request)

# ---------- fundos dos cartões da central da Transparência (07/12/2026) ----------
def _cartoes(request):
    from .transparencia import bases_do, cartoes_extras, fundo
    from .web import modulos_do_orgao
    o = request.state.orgao
    cfg = db.cfg(o['banco'], 'transparencia_cartoes', {}) or {}
    from .transparencia import TEMAS
    itens = [('tema-' + t[0], 'Assunto: ' + t[1]) for t in TEMAS] + [(x['chave'], x['titulo']) for x in cartoes_extras(o, modulos_do_orgao(o))] + [(k, b['titulo']) for k, b in bases_do(o).items()]
    return [dict(chave=k, titulo=t, fundo=fundo(o, k, cfg)[0], exemplo=fundo(o, k, cfg)[1], credito=(cfg.get(k) or {}).get('credito', '')) for k, t in itens], cfg

@r.get('/transparencia-cartoes')
def cartoes_tela(request: Request):
    u = exige(request, 'config')
    itens, _ = _cartoes(request)
    return T('transparencia_cartoes', request, u, itens=itens)

@r.post('/transparencia-cartoes')
async def cartoes_salvar(request: Request):
    u = exige(request, 'config')
    f = await ler_form(request)
    o = request.state.orgao
    itens, cfg = _cartoes(request)
    chave = f.get('chave') or ''
    item = next((i for i in itens if i['chave'] == chave), None)
    if not item:
        return ir('/admin/transparencia-cartoes', 'Cartão não encontrado.', request)
    if f.get('acao') == 'exemplo':
        cfg.pop(chave, None)
        db.set_cfg(o['banco'], 'transparencia_cartoes', cfg)
        auditar(request, f'Transparência: cartão "{item["titulo"]}" voltou ao fundo de exemplo')
        return ir('/admin/transparencia-cartoes', f'"{item["titulo"]}" voltou ao fundo de exemplo.', request)
    arq = (await request.form()).get('imagem')
    if not arq or not getattr(arq, 'filename', ''):
        return ir('/admin/transparencia-cartoes', 'Escolha uma imagem (PNG, JPG ou WEBP, até 3 MB).', request)
    from .admin import salvar_midia
    try:
        url = await salvar_midia(request, u, arq, f'transparencia_cartao:{chave}', '', f.get('credito', ''))
    except Exception as e:
        return ir('/admin/transparencia-cartoes', f'Imagem recusada: {e}', request)
    cfg[chave] = {'imagem': url, 'credito': (f.get('credito') or '')[:200]}
    db.set_cfg(o['banco'], 'transparencia_cartoes', cfg)
    auditar(request, f'Transparência: novo fundo no cartão "{item["titulo"]}"')
    return ir('/admin/transparencia-cartoes', f'Fundo de "{item["titulo"]}" atualizado.', request)
