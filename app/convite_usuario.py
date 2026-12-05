"""Convite por e-mail para os usuários do painel do órgão (05/12/2026), no mesmo modelo do convite do console.

Quem cadastra o usuário não define nem vê senha: o painel manda ao e-mail cadastrado um link de uso único
(vale convites.CONVITE_DIAS dias). Pelo link, a pessoa cria a própria senha e cadastra o segundo fator
(rota /admin/primeiro-acesso, a mesma do convite do console).
  - O banco guarda só o HASH do link (usuarios.convite_hash); o link em si só existe no e-mail.
  - O e-mail sai pelo SMTP do portal (Administração → E-mail do portal) ou, na instalação principal, pelo e-mail
    da plataforma (app/email_orgao.py). Sem nenhum dos dois, o usuário fica cadastrado e o convite pode ser
    reenviado depois em "Gerenciar".
  - Reenviar gera um link novo: o anterior deixa de valer."""
import secrets
from datetime import datetime, timedelta, timezone
from . import db, convites as CV, email_orgao as EO
from .catalogo import PERFIS
from .security import hash_senha


def link(o, token):
    d = o.get('dominio') or ''
    return f"{'http' if d.split(':')[0].endswith('.localhost') else 'https'}://{d}/admin/primeiro-acesso?t={token}"


def texto(o, x, url, expira):
    quando = expira.astimezone().strftime('%d/%m/%Y às %H:%M')
    return (f"Olá, {x['nome']}.\n\n"
            f"Você recebeu acesso ao painel administrativo do portal {o['nome']}, com o perfil {PERFIS.get(x['perfil'], x['perfil'])}.\n\n"
            f"Para criar a sua senha, abra o link abaixo. Em seguida, cadastre o segundo fator (aplicativo autenticador no celular):\n\n{url}\n\n"
            f"O link vale uma vez só, até {quando}. Se ele vencer, peça um novo convite a quem administra o painel.\n"
            f"Ninguém da equipe vai pedir a sua senha.\n\nSe você não esperava este e-mail, pode ignorá-lo.\n\n— {o['nome']}")


def enviar(o, usuario_id):
    """Gera um link novo e manda por e-mail. Devolve (True, caminho do envio) ou (False, motivo).
    Só grava o link depois que o e-mail sai: se o envio falha, nada muda na conta."""
    b = o['banco']
    x = db.um(b, 'SELECT id, nome, email, perfil, situacao FROM usuarios WHERE id=%s', (usuario_id,))
    if not x:
        return False, 'usuário não encontrado'
    if x['situacao'] != 'ativo':
        return False, 'o usuário está suspenso; reative antes de enviar o convite'
    envia, caminho = EO.via(b, o['nome'])
    if not envia:
        return False, caminho
    token = secrets.token_urlsafe(32)
    expira = datetime.now(timezone.utc) + timedelta(days=CV.CONVITE_DIAS)
    try:
        envia(x['email'], f"Acesso ao painel — {o['nome']}", texto(o, x, link(o, token), expira))
    except Exception as e:  # sem segredos: email_orgao já devolve só o tipo do erro
        return False, f'falha no envio: {str(e)[:160]}'
    db.exe(b, 'UPDATE usuarios SET convite_hash=%s, convite_expira=%s, senha_hash=%s, trocar_senha=FALSE, falhas=0, bloqueado_ate=NULL WHERE id=%s',
           (CV.hash_token(token), expira, hash_senha(secrets.token_urlsafe(32)), x['id']))
    return True, caminho
