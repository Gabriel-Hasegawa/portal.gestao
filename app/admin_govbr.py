"""Painel — Dados do órgão → Login gov.br (05/12/2026). O login gov.br do painel nasce DESLIGADO em cada órgão.
Ligado aqui, a tela mostra como pedir a integração ao Login Único do governo federal e o que já está pronto no servidor.
O botão "Entrar com gov.br" só aparece quando a opção está ligada E as credenciais estão no servidor (.env do nó);
o vínculo do CPF em Usuários só aparece com a opção ligada. As credenciais nunca passam por esta tela."""
from datetime import datetime
from fastapi import APIRouter, Request
from . import config, db, acesso as AC
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')


@r.get('/acesso-govbr')
def tela(request: Request):
    u = exige(request, 'config'); o = request.state.orgao
    d = (o.get('dominio') or '').strip()
    base = f"{'http' if d.split(':')[0].endswith('.localhost') else 'https'}://{d}"
    return T('acesso_govbr', request, u, usar=AC.govbr_usar(o['banco']), cfg=db.cfg(o['banco'], AC.CHAVE_GOVBR, {}) or {},
             base=base, retorno=f'{base}/admin/govbr/retorno', credenciais=bool(config.GOVBR_CLIENT_ID and config.GOVBR_CLIENT_SECRET),
             chave_cpf=bool(config.CPF_HMAC_CHAVE), producao=config.GOVBR_AMBIENTE == 'producao', nivel=config.GOVBR_NIVEL_MINIMO,
             botao=AC.govbr_ativo() and AC.govbr_usar(o['banco']),
             vinculados=db.um(o['banco'], 'SELECT count(*) n FROM usuarios WHERE cpf_hash IS NOT NULL')['n'])


@r.post('/acesso-govbr')
async def salvar(request: Request):
    u = exige(request, 'config'); b = request.state.orgao['banco']
    f = await ler_form(request)
    usar = f.get('usar') == '1'
    db.set_cfg(b, AC.CHAVE_GOVBR, {'usar': usar, 'por': u['nome'], 'em': datetime.now().strftime('%d/%m/%Y %H:%M')})
    auditar(request, f"Login gov.br do painel {'ligado' if usar else 'desligado'}")
    return ir('/admin/acesso-govbr', 'Login gov.br ligado: siga os passos abaixo para pedir a integração.' if usar
              else 'Login gov.br desligado: o acesso ao painel fica só com e-mail, senha e segundo fator.', request)
