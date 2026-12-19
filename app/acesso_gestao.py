"""Acesso da Gestão ao painel dos órgãos (19/12/2026, uni194).

A equipe da plataforma, já autenticada no console (senha + segundo fator), abre o painel de qualquer órgão pelo botão
"Entrar no painel": sem cadastro próprio no órgão, sem digitar senha e sem passar pelo endereço de entrada (porta_admin).

Como funciona
- O console assina um PASSE com a mesma chave Ed25519 das licenças. Quem hospeda o órgão (esta VPS ou um nó) confere com a chave
  pública que já tem: nenhum segredo novo é distribuído, e um nó não consegue gerar passe para outro.
- O passe vale VALIDADE segundos, uma vez só, e só no órgão para o qual foi emitido.
- Vai no fragmento do endereço (depois do #), que o navegador não manda ao servidor: não aparece em log nem em Referer. A página
  do órgão lê o fragmento, apaga da barra e envia por POST.
- A sessão é do usuário técnico "Gestão" do órgão (coluna usuarios.gestao), que não tem senha e não entra pelo login. O Registro
  de ações do órgão leva o nome de quem entrou: "Gestão FGG · Fulano".
- Não libera o endereço de entrada no navegador: ao sair, o painel volta a ficar escondido."""
import base64, json, secrets, time
from fastapi import APIRouter, HTTPException, Request
from . import config, db

r = APIRouter(prefix='/_a')

ESPECIE = 'acesso_gestao'
RECURSO = 'acesso_gestao'      # o nó informa no relatório que já sabe receber o passe
VALIDADE = 90                  # segundos
FOLGA = 60                     # diferença tolerada entre os relógios das VPS (só para passe "do futuro")
SESSAO_MAX = 4 * 3600          # a sessão da Gestão dura no máximo isto, mesmo em uso
NOME = 'Gestão FGG'
EMAIL = 'usuario-gestao@plataforma.invalid'   # .invalid: nunca existe na internet (RFC 2606), nenhum convite chega a lugar algum


def garantir(banco):
    """Usuário técnico do órgão (cria se faltar). Chamado na implantação, em toda atualização e no próprio acesso."""
    u = db.um(banco, 'SELECT * FROM usuarios WHERE gestao')
    if u and u['situacao'] == 'ativo' and u['perfil'] == 'admin' and not u['senha_hash']:
        return u
    if u:
        db.exe(banco, "UPDATE usuarios SET situacao='ativo', perfil='admin', senha_hash=NULL WHERE id=%s", (u['id'],))
    else:   # e-mail já usado por alguém: a conta passa a ser a técnica, sem senha, convite nem segundo fator
        db.exe(banco, """INSERT INTO usuarios (nome, email, setor, perfil, escopo, senha_hash, trocar_senha, gestao) VALUES (%s,%s,'Equipe da plataforma','admin','Órgão inteiro',NULL,FALSE,TRUE)
                         ON CONFLICT (email) DO UPDATE SET nome=EXCLUDED.nome, setor=EXCLUDED.setor, perfil='admin', situacao='ativo', senha_hash=NULL, trocar_senha=FALSE, gestao=TRUE,
                         convite_hash=NULL, convite_expira=NULL, totp_ativo=FALSE, totp_segredo='', cpf_hash=NULL, validade=NULL""", (NOME, EMAIL))
    return db.um(banco, 'SELECT * FROM usuarios WHERE gestao')


# ---------- gestão ----------
def impedimento(o):
    """Por que ainda não dá para entrar no painel deste órgão ('' = dá)."""
    if not o.get('no_id'):
        return ''
    n = db.um(db.PLATAFORMA, 'SELECT nome, relatorio FROM nos WHERE id=%s', (o['no_id'],)) or {}
    if RECURSO not in ((n.get('relatorio') or {}).get('recursos') or []):
        return f"Atualize o nó {n.get('nome', '')} para usar: a versão instalada ainda não tem este acesso."
    return ''


def emitir(o, g):
    from . import licenca
    agora = int(time.time())
    doc = {'especie': ESPECIE, 'orgao_id': o['id'], 'slug': o['slug'], 'gestor': g['nome'], 'gestor_id': g['id'],
           'nonce': secrets.token_urlsafe(24), 'emitido': agora, 'expira': agora + VALIDADE}
    return base64.urlsafe_b64encode(json.dumps(licenca.assinar(doc), ensure_ascii=False).encode()).decode().rstrip('=')


def endereco(o, passe):
    return f"https://{o['dominio']}/admin/acesso-gestao#{passe}"


# ---------- quem hospeda o órgão ----------
def conferir(o, passe, agora=None):
    """(documento, '') se o passe vale para este órgão agora, ou (None, motivo). Consome o passe."""
    from . import licenca
    agora = agora or time.time()
    if not passe or len(passe) > 4000:
        return None, 'passe ausente ou em formato errado'
    try:
        pacote = json.loads(base64.urlsafe_b64decode(passe + '=' * (-len(passe) % 4)))
    except ValueError:
        return None, 'passe em formato errado'
    doc = licenca.verificar(pacote, licenca.chave_publica())
    if not isinstance(doc, dict) or doc.get('especie') != ESPECIE:
        return None, 'assinatura não confere'
    if doc.get('orgao_id') != o['id'] or doc.get('slug') != o['slug']:
        return None, 'passe de outro órgão'
    if not (doc['emitido'] - FOLGA <= agora < doc['expira']):
        return None, 'passe vencido'
    db.exe(o['banco'], "DELETE FROM acessos_gestao WHERE usado_em < now() - interval '2 days'")
    if not db.exe(o['banco'], 'INSERT INTO acessos_gestao (nonce, quem) VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING nonce', (doc['nonce'], doc['gestor'])):
        return None, 'passe já usado'
    return doc, ''


@r.get('/acesso-gestao')
def pagina(request: Request, erro: str = ''):
    from .web import templates, ctx_orgao, tela_acesso
    tela = tela_acesso(request); tela['titulo'] = 'Acesso da Gestão'
    return templates.TemplateResponse(request, 'acesso/gestao.html', ctx_orgao(request, tela=tela, erro=erro == '1'),
                                      headers={'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer'})


@r.post('/acesso-gestao')
async def entrar(request: Request):
    from . import acesso as AC
    from .web import ler_form, ir, auditar
    f = await ler_form(request)
    if not f.get('csrf'):
        raise HTTPException(400, 'Formulário expirado. Volte ao console e tente de novo.')
    o = request.state.orgao; c = AC.Conta(request, 'usuario')
    if AC.origem_bloqueada(request, c):
        return ir('/admin/acesso-gestao?erro=1', 'Muitas tentativas a partir desta conexão. Aguarde alguns minutos.', request)
    doc, motivo = conferir(o, f.get('p', ''))
    if not doc:
        AC.registrar_tentativa(request, c, None, False)
        auditar(request, f'Acesso da Gestão recusado: {motivo}', 'anônimo')
        return ir('/admin/acesso-gestao?erro=1', f'Acesso recusado: {motivo}. Volte ao console e clique de novo em “Entrar no painel”.', request)
    conta = garantir(o['banco'])
    request.session.clear()
    request.session['u'] = {'id': conta['id'], 'nome': f"{NOME} · {doc['gestor']}"[:120], 'perfil': conta['perfil'], 'orgao': o['slug'], 'trocar': False,
                            'gestao': True, 'ate': time.time() + SESSAO_MAX}
    request.session['ultimo'] = time.time()
    db.exe(o['banco'], 'UPDATE usuarios SET ultimo_acesso=now() WHERE id=%s', (conta['id'],))
    auditar(request, 'Entrou no painel pelo console da Gestão')
    return ir('/admin/', '', request)
