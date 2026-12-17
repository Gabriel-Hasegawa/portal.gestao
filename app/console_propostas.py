"""Console da gestão — propostas comerciais (17/12/2026; ver app/propostas.py)."""
import re
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from . import db, propostas as PR
from .web import ler_form, ir
from .console import gestor, log, T

r = APIRouter(prefix='/_g')
EMAIL = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')


def _demos():
    """Só portais hospedados na própria VPS da gestão (sem nó): nunca o portal de um cliente em outra VPS (pedido do DTIC, 17/12/2026)."""
    return db.todos(db.PLATAFORMA, 'SELECT id, nome, slug, tipo, dominio FROM orgaos WHERE no_id IS NULL ORDER BY id')


def _email_gestor(g):
    x = db.um(db.PLATAFORMA, 'SELECT email FROM gestores WHERE id=%s', (g.get('id'),)) if g.get('id') else None
    return x['email'] if x else ''


@r.get('/propostas')
def lista(request: Request):
    gestor(request)
    return T('propostas', request, ps=PR.listar(), SIT=PR.SITUACOES, cob=PR.COBRANCAS)


@r.get('/propostas/nova')
def nova(request: Request):
    g = gestor(request)
    p = dict(id=None, titulo='', cliente='', cliente_tipo='executivo', contato_nome='', contato_email='', demo_orgao_id=None, itens=[], texto='', condicoes='',
             validade=None, avisar_email=_email_gestor(g), codigo='')
    return T('proposta', request, p=p, demos=_demos(), mods=PR.modulos(), cob=PR.COBRANCAS, linhas=PR.LINHAS, r=None, url='', SIT=PR.SITUACOES, TIPOS_EV=PR.TIPOS_EV, totais={})


@r.get('/propostas/{pid}')
def ver(request: Request, pid: int):
    gestor(request)
    p = PR.uma(pid)
    if not p:
        raise HTTPException(404)
    return T('proposta', request, p=p, demos=_demos(), mods=PR.modulos(), cob=PR.COBRANCAS, linhas=PR.LINHAS, r=PR.resumo(pid), url=PR.link(p),
             SIT=PR.SITUACOES, TIPOS_EV=PR.TIPOS_EV, totais=PR.totais(p['itens']))


def _dados(f, demos):
    d = dict(titulo=(f.get('titulo') or '').strip()[:200], cliente=(f.get('cliente') or '').strip()[:200],
             cliente_tipo=f.get('cliente_tipo') if f.get('cliente_tipo') in ('executivo', 'legislativo') else 'executivo',
             contato_nome=(f.get('contato_nome') or '').strip()[:200], contato_email=(f.get('contato_email') or '').strip().lower()[:200],
             texto=(f.get('texto') or '').strip()[:20000], condicoes=(f.get('condicoes') or '').strip()[:20000], avisar_email=(f.get('avisar_email') or '').strip().lower()[:200])
    if not d['titulo'] or not d['cliente']:
        raise ValueError('informe o título e o cliente')
    for k in ('contato_email', 'avisar_email'):
        if d[k] and not EMAIL.fullmatch(d[k]):
            raise ValueError(f"e-mail inválido: {d[k]}")
    ids = {x['id']: x for x in demos}
    dm = int(f.get('demo_orgao_id') or 0)
    if dm not in ids:
        raise ValueError('escolha o portal de demonstração')
    d['demo_orgao_id'] = dm
    v = (f.get('validade') or '').strip()
    d['validade'] = datetime.strptime(v, '%Y-%m-%d').date() if v else None
    d['itens'] = PR.ler_itens(f)
    return d


@r.post('/propostas')
async def salvar(request: Request):
    g = gestor(request); f = await ler_form(request)
    pid = int(f.get('id') or 0) or None
    acao = f.get('acao') or 'salvar'
    volta = f'/propostas/{pid}' if pid else '/propostas/nova'
    if acao == 'apagar' and pid:
        p = PR.uma(pid)
        db.exe(db.PLATAFORMA, 'DELETE FROM propostas WHERE id=%s', (pid,))
        log(g, f"Proposta comercial apagada: {p['titulo'] if p else pid}")
        return ir('/propostas', 'Proposta apagada.', request)
    if acao == 'enviar' and pid:
        p = PR.uma(pid)
        try:
            PR.enviar(p, g['nome'])
        except Exception as e:
            return ir(f'{volta}#envio', f'E-mail não enviado: {e}', request)
        log(g, f"Proposta comercial enviada por e-mail: {p['titulo']} ({p['cliente']})")
        return ir(f'{volta}#acompanhamento', f"Proposta enviada para {p['contato_email']}.", request)
    if acao == 'copia' and pid:
        PR.evento(pid, 'copia', detalhe=f"por {g['nome']}")
        return ir(f'{volta}#envio', 'Registrado: link copiado para envio por outro meio.', request)
    try:
        d = _dados(f, _demos())
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}', request)
    novo = not pid
    pid = PR.salvar(d, pid, g['nome'])
    log(g, f"Proposta comercial {'criada' if novo else 'alterada'}: {d['titulo']} ({d['cliente']})")
    return ir(f'/propostas/{pid}', 'Proposta criada. O link já funciona: envie por e-mail ou copie.' if novo else 'Proposta salva.', request)
