"""Credenciais de fontes de dados.

- Da PLATAFORMA (console do gestor, banco local do nó): IEG-M do TCESP.
- De cada ÓRGÃO (admin do portal, banco do órgão, 25/11/2026): YouTube Data API e Meta Graph API — cada órgão usa só a sua.

- Gravadas CIFRADAS (Fernet) no banco de controle com a chave CHAVE_CREDENCIAIS do .env; perder a chave obriga a
  recadastrar. Sem a chave, o cadastro fica desligado.
- Só gravação: nenhuma função pública devolve os valores para tela, log ou mensagem. `obter()` é usada apenas pelos
  coletores, dentro do processo.
- Mensagens de erro e de teste levam só o tipo do erro, o código HTTP e se veio JSON válido."""
import json
from . import config, db

FONTES = {
    'iegm': {'nome': 'IEG-M do TCESP (painel público, Pentaho CDA)',
             'explica': 'Acesso anônimo publicado pelo próprio TCESP no redirecionamento de iegm.tce.sp.gov.br (uso autorizado pelo órgão em 07/11/2026). '
                        'Consulta sem documentação oficial: pode mudar sem aviso.'},
}

# Credenciais de cada ÓRGÃO (25/11/2026): cadastradas no admin do portal, gravadas no banco do órgão (credenciais_orgao).
FONTES_ORGAO = {
    'youtube': {'nome': 'YouTube Data API v3 (transmissões)', 'so_chave': True,
                'explica': 'Chave de API do Google Cloud do próprio órgão, com a YouTube Data API v3 ativada. Usada só para detectar a transmissão ao vivo e listar as gravações '
                           'do canal oficial (informado nesta tela). Os últimos vídeos no bloco “Nas redes” NÃO precisam dela (vêm do feed público do canal). '
                           'Restrinja a chave à YouTube Data API.'},
    'meta': {'nome': 'Meta Graph API (Instagram e Facebook)', 'so_chave': True,
             'explica': 'Cole o token gerado no Explorador da Graph API (botão “Generate Access Token”) junto com o ID e a chave secreta do app: o portal o torna '
                        'permanente, lista as páginas que você administra para escolher a do órgão e descobre sozinho o Instagram vinculado. Também aceita o token '
                        'da página já pronto. Usado só para mostrar no portal as últimas publicações; as miniaturas ficam no próprio portal.'},
    'cgu': {'nome': 'Portal da Transparência da CGU (API de dados)', 'so_chave': True,
            'explica': 'Chave gratuita da API do Portal da Transparência (portaldatransparencia.gov.br/api-de-dados/cadastrar-email). Usada só para ler os '
                       'convênios federais do município (Convênios e parcerias → Recebidos).'},
}

class SemChave(Exception):
    """CHAVE_CREDENCIAIS ausente ou inválida no .env."""

def _fernet():
    from cryptography.fernet import Fernet
    if not config.CHAVE_CREDENCIAIS:
        raise SemChave('CHAVE_CREDENCIAIS não configurada no .env')
    try:
        return Fernet(config.CHAVE_CREDENCIAIS.encode())
    except Exception:
        raise SemChave('CHAVE_CREDENCIAIS inválida no .env') from None

def chave_ok():
    try:
        _fernet()
        return True
    except SemChave:
        return False

def cifrar(usuario, senha):
    return _fernet().encrypt(json.dumps({'usuario': usuario, 'senha': senha}).encode()).decode()

def decifrar(token):
    """(usuario, senha) ou None se não decifrar (chave trocada/perdida). Nunca levanta exceção com o conteúdo."""
    from cryptography.fernet import InvalidToken
    try:
        d = json.loads(_fernet().decrypt(token.encode()).decode())
        return d['usuario'], d['senha']
    except (InvalidToken, SemChave, ValueError, KeyError):
        return None

def situacao(fonte):
    """Só metadados: quando, por quem e o último teste. Nunca os valores."""
    r = db.um(db.LOCAL, 'SELECT fonte, configurada_em, configurada_por, testada_em, testada_por, teste_resultado, dados FROM credenciais_fontes WHERE fonte=%s', (fonte,))
    if not r:
        return None
    legivel = decifrar(r['dados']) is not None
    return {k: r[k] for k in ('fonte', 'configurada_em', 'configurada_por', 'testada_em', 'testada_por', 'teste_resultado')} | {'legivel': legivel}

def salvar(fonte, usuario, senha, quem):
    if fonte not in FONTES:
        raise ValueError('fonte sem credencial prevista')
    if FONTES[fonte].get('so_chave'):
        usuario = 'chave'
    if not usuario or not senha:
        raise ValueError('preencha usuário e senha' if not FONTES[fonte].get('so_chave') else 'preencha a chave')
    token = cifrar(usuario, senha)
    existia = bool(db.um(db.LOCAL, 'SELECT 1 FROM credenciais_fontes WHERE fonte=%s', (fonte,)))
    db.exe(db.LOCAL, """INSERT INTO credenciais_fontes (fonte, dados, configurada_em, configurada_por) VALUES (%s,%s,now(),%s)
                             ON CONFLICT (fonte) DO UPDATE SET dados=EXCLUDED.dados, configurada_em=now(), configurada_por=EXCLUDED.configurada_por,
                             testada_em=NULL, testada_por='', teste_resultado=''""", (fonte, token, quem))
    return 'trocada' if existia else 'cadastrada'

def apagar(fonte):
    return bool(db.exe(db.LOCAL, 'DELETE FROM credenciais_fontes WHERE fonte=%s RETURNING 1', (fonte,)))

def obter(fonte):
    """Uso interno dos coletores: (usuario, senha) da plataforma ou None."""
    r = db.um(db.LOCAL, 'SELECT dados FROM credenciais_fontes WHERE fonte=%s', (fonte,))
    return decifrar(r['dados']) if r else None

def _http_teste(fonte, auth):
    """Chamada mínima à fonte. Devolve (código HTTP, corpo é JSON válido?). Substituível nos testes."""
    import httpx
    if fonte == 'iegm':
        from .coletores.inep_iegm import IEGM_URL, IEGM_CONSULTA
        with httpx.Client(timeout=60, auth=auth, headers={'User-Agent': config.USER_AGENT, 'Accept': 'application/json'}) as c:
            r = c.get(IEGM_URL, params={**IEGM_CONSULTA, 'parampExercicio_mapa': config.hoje().year - 1})
        try:
            d = r.json()
            valido = isinstance(d, dict) and 'resultset' in d
        except ValueError:
            valido = False
        return r.status_code, valido
    if fonte == 'youtube':  # consulta mínima (lista de regiões): só confere se a chave é aceita pela API
        from .coletores.youtube import _get
        try:
            d = _get('i18nRegions', {'part': 'snippet', 'hl': 'pt_BR'}, auth[1])
            return 200, isinstance(d, dict) and 'items' in d
        except RuntimeError as e:
            st = str(e)
            return (int(st[5:]) if st.startswith('HTTP ') else 0), False
    if fonte == 'meta':  # consulta mínima: dados do próprio token
        import httpx
        with httpx.Client(timeout=30, headers={'User-Agent': config.USER_AGENT}) as c:
            r = c.get('https://graph.facebook.com/v21.0/me', params={'fields': 'id', 'access_token': auth[1]})
        try:
            return r.status_code, 'id' in r.json()
        except ValueError:
            return r.status_code, False
    if fonte == 'cgu':  # consulta mínima: uma página de convênios do município de teste
        from .coletores.convenios import pagina_cgu
        try:
            st, d = pagina_cgu(auth[1], '3550308', 1)
            return st, isinstance(d, list)
        except Exception:
            return 0, False
    raise ValueError('fonte sem teste previsto')

def testar(fonte, quem):
    """Testa a conexão com a credencial cadastrada. Resultado só com código HTTP e validade do JSON."""
    cred = obter(fonte)
    if not cred:
        res = 'sem credencial legível cadastrada'
    else:
        try:
            st, valido = _http_teste(fonte, cred)
            res = f"HTTP {st} · {'JSON válido' if valido else 'resposta não é o JSON esperado'}"
        except Exception as e:  # só o tipo do erro: a mensagem poderia conter dados da requisição
            res = f'falha de conexão ({type(e).__name__})'
    db.exe(db.LOCAL, 'UPDATE credenciais_fontes SET testada_em=now(), testada_por=%s, teste_resultado=%s WHERE fonte=%s', (quem, res, fonte))
    return res


# ---------- credenciais do ÓRGÃO (banco do órgão) ----------
def _fonte_orgao(fonte):
    if fonte not in FONTES_ORGAO:
        raise ValueError('fonte sem credencial prevista')

def situacao_orgao(banco, fonte):
    """Só metadados da credencial do órgão. Nunca o valor."""
    try:
        r = db.um(banco, 'SELECT * FROM credenciais_orgao WHERE fonte=%s', (fonte,))
    except Exception:  # banco ainda sem a migração
        return None
    if not r:
        return None
    return {k: r[k] for k in ('fonte', 'configurada_em', 'configurada_por', 'testada_em', 'testada_por', 'teste_resultado')} | {'legivel': decifrar(r['dados']) is not None}

def salvar_orgao(banco, fonte, chave, quem):
    _fonte_orgao(fonte)
    chave = (chave or '').strip()
    if not chave:
        raise ValueError('preencha a chave')
    if len(chave) > 1000 or any(c.isspace() for c in chave):
        raise ValueError('chave inválida (sem espaços, até 1000 caracteres)')
    token = cifrar('chave', chave)
    existia = bool(db.um(banco, 'SELECT 1 FROM credenciais_orgao WHERE fonte=%s', (fonte,)))
    db.exe(banco, """INSERT INTO credenciais_orgao (fonte, dados, configurada_em, configurada_por) VALUES (%s,%s,now(),%s)
                     ON CONFLICT (fonte) DO UPDATE SET dados=EXCLUDED.dados, configurada_em=now(), configurada_por=EXCLUDED.configurada_por,
                     testada_em=NULL, testada_por='', teste_resultado=''""", (fonte, token, quem))
    return 'trocada' if existia else 'cadastrada'

def apagar_orgao(banco, fonte):
    _fonte_orgao(fonte)
    return bool(db.exe(banco, 'DELETE FROM credenciais_orgao WHERE fonte=%s RETURNING 1', (fonte,)))

def obter_orgao(banco, fonte):
    """Uso interno dos coletores: (usuario, chave) do órgão ou None. Sem reserva da plataforma."""
    try:
        r = db.um(banco, 'SELECT dados FROM credenciais_orgao WHERE fonte=%s', (fonte,))
    except Exception:
        return None
    return decifrar(r['dados']) if r else None

GRAPH = 'https://graph.facebook.com/v21.0'

def meta_conta(token):
    """De quem é o token da Meta (04/12/2026): página, Instagram vinculado e validade. Só metadados públicos da página,
    nunca o token. Levanta ValueError com a explicação (token de usuário, inválido, recusado). Substituível nos testes."""
    import httpx
    with httpx.Client(timeout=20, headers={'User-Agent': config.USER_AGENT, 'Accept': 'application/json'}) as c:
        r = c.get(f'{GRAPH}/me', params={'fields': 'id,name,category', 'access_token': token})
        try:
            d = r.json()
        except ValueError:
            d = {}
        if r.status_code != 200 or 'id' not in d:
            e = d.get('error') or {}
            if e.get('code') == 100:  # "category" não existe em usuário: é token de usuário, não de página
                u = c.get(f'{GRAPH}/me', params={'fields': 'name', 'access_token': token})
                nome = (u.json() if u.status_code == 200 else {}).get('name', '')
                raise ValueError(f'este é um token de USUÁRIO{" (" + nome + ")" if nome else ""}, não de página. No Explorador da Graph API, consulte '
                                 'me/accounts com ele e copie o access_token do bloco da página do órgão')
            if e.get('code') == 190:
                raise ValueError('a Meta diz que o token é inválido ou expirou: gere outro')
            raise ValueError(f'a Meta recusou o token (HTTP {r.status_code}{", código " + str(e.get("code")) if e.get("code") else ""})')
        out = {'pagina_id': str(d['id']), 'pagina_nome': (d.get('name') or '')[:120], 'instagram_id': '', 'instagram_usuario': '',
               'expira': None, 'dados_expiram': None, 'escopos': []}
        try:  # Instagram vinculado (pede a permissão instagram_basic; sem ela, fica vazio)
            ig = c.get(f'{GRAPH}/me', params={'fields': 'instagram_business_account{id,username}', 'access_token': token})
            a = (ig.json() if ig.status_code == 200 else {}).get('instagram_business_account') or {}
            out['instagram_id'], out['instagram_usuario'] = str(a.get('id') or ''), (a.get('username') or '')[:60]
        except Exception:
            pass
        try:  # validade: o próprio token pode consultar os dados dele
            dbg = c.get(f'{GRAPH}/debug_token', params={'input_token': token, 'access_token': token})
            x = (dbg.json() if dbg.status_code == 200 else {}).get('data') or {}
            out['expira'] = x.get('expires_at')            # 0 = nunca
            out['dados_expiram'] = x.get('data_access_expires_at')
            out['escopos'] = [s for s in (x.get('scopes') or []) if isinstance(s, str)][:20]
        except Exception:
            pass
    return out

def _json(r):
    try:
        d = r.json()
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}

def meta_preparar(token, app_id='', app_secret=''):
    """Aceita o token como vier do Explorador da Graph API (04/12/2026). Devolve ('pagina', None) se já for token de página,
    ou ('paginas', [{id, nome, token, instagram}]) com os tokens das páginas que o usuário administra. Token de usuário curto
    (1 h) precisa do ID e da chave secreta do app, usados uma vez para trocá-lo por um de longa duração (os tokens de página
    tirados dele não expiram) e descartados. Levanta ValueError com a explicação. Substituível nos testes."""
    import re, time, httpx
    if app_id and not re.fullmatch(r'\d{5,20}', app_id):
        raise ValueError('o ID do app tem só números (no painel do app: Configurações → Básico)')
    if app_secret and not re.fullmatch(r'[0-9a-fA-F]{32}', app_secret):
        raise ValueError('a chave secreta do app tem 32 letras e números (no painel do app: Configurações → Básico → Chave secreta do app → Mostrar)')
    if bool(app_id) != bool(app_secret):
        raise ValueError('informe o ID e a chave secreta do app juntos (ou nenhum dos dois)')
    with httpx.Client(timeout=20, headers={'User-Agent': config.USER_AGENT, 'Accept': 'application/json'}) as c:
        r = c.get(f'{GRAPH}/me', params={'fields': 'id,name,category', 'access_token': token})
        d = _json(r)
        if r.status_code == 200 and 'id' in d:
            return 'pagina', None
        e = d.get('error') or {}
        if e.get('code') == 190:
            raise ValueError('a Meta diz que o token é inválido ou expirou: gere outro no Explorador da Graph API')
        if e.get('code') != 100:
            raise ValueError(f'a Meta recusou o token (HTTP {r.status_code}{", código " + str(e.get("code")) if e.get("code") else ""})')
        if app_id:  # token de usuário → longa duração
            x = c.get(f'{GRAPH}/oauth/access_token', params={'grant_type': 'fb_exchange_token', 'client_id': app_id, 'client_secret': app_secret, 'fb_exchange_token': token})
            xd = _json(x)
            if x.status_code != 200 or not xd.get('access_token'):
                raise ValueError('a Meta recusou o ID ou a chave secreta do app: confira se são do mesmo app escolhido no Explorador quando o token foi gerado')
            token = xd['access_token']
        else:
            dbg = _json(c.get(f'{GRAPH}/debug_token', params={'input_token': token, 'access_token': token})).get('data') or {}
            exp = dbg.get('expires_at') or 0
            if exp and exp - time.time() < 3 * 86400:
                raise ValueError('este token do Explorador dura só cerca de 1 hora. Informe também o ID e a chave secreta do app (developers.facebook.com → '
                                 'seu app → Configurações → Básico): o portal o transforma em permanente')
        a = c.get(f'{GRAPH}/me/accounts', params={'fields': 'id,name,access_token,instagram_business_account{id,username}', 'limit': 100, 'access_token': token})
        if a.status_code != 200:  # sem a permissão do Instagram, o campo derruba a consulta: tenta sem ele
            a = c.get(f'{GRAPH}/me/accounts', params={'fields': 'id,name,access_token', 'limit': 100, 'access_token': token})
        if a.status_code != 200:
            raise ValueError(f'não consegui listar as suas páginas (HTTP {a.status_code}): gere o token com as permissões pages_show_list e pages_read_engagement')
        pags = [{'id': str(p['id']), 'nome': (p.get('name') or '')[:120], 'token': p['access_token'],
                 'instagram': ((p.get('instagram_business_account') or {}).get('username') or '')[:60]}
                for p in _json(a).get('data', []) if isinstance(p, dict) and p.get('id') and p.get('access_token')]
    if not pags:
        raise ValueError('nenhuma página liberada para esse token. Ao gerar o token, clique em “Editar acesso” e marque a página do órgão '
                         '(e confira se o seu perfil administra a página)')
    return 'paginas', pags

ESCOLHA_MIN = 15

def guardar_escolha(banco, pags):
    """Páginas encontradas no token, para o administrador escolher (cifradas, valem 15 min)."""
    from datetime import datetime, timedelta, timezone
    db.set_cfg(banco, 'meta_escolha', {'dados': cifrar('paginas', json.dumps(pags)), 'ate': (datetime.now(timezone.utc) + timedelta(minutes=ESCOLHA_MIN)).isoformat()})

def _escolha(banco):
    from datetime import datetime, timezone
    e = db.cfg(banco, 'meta_escolha', {}) or {}
    if not e.get('dados') or datetime.fromisoformat(e['ate']) < datetime.now(timezone.utc):
        return None
    d = decifrar(e['dados'])
    try:
        return json.loads(d[1]) if d else None
    except ValueError:
        return None

def escolha_pendente(banco):
    """Páginas para a tela (sem os tokens) ou None."""
    p = _escolha(banco)
    return [{k: x[k] for k in ('id', 'nome', 'instagram')} for x in p] if p else None

def tirar_escolha(banco, pagina_id):
    """Token da página escolhida (e apaga a lista) ou None."""
    p = _escolha(banco) or []
    x = next((x for x in p if x['id'] == str(pagina_id)), None)
    if x:
        db.set_cfg(banco, 'meta_escolha', {})
    return x['token'] if x else None

def gravar_meta_conta(banco, token):
    """Confere o token e guarda os metadados (cfg meta_conta). Devolve (info, aviso). Falha de conexão não impede o cadastro."""
    try:
        info = meta_conta(token)
    except ValueError:
        raise
    except Exception as e:
        return None, f'não consegui falar com a Meta para conferir a página ({type(e).__name__})'
    from datetime import datetime, timezone
    db.set_cfg(banco, 'meta_conta', dict(info, conferido_em=datetime.now(timezone.utc).isoformat()))
    return info, ''

def testar_orgao(banco, fonte, quem):
    _fonte_orgao(fonte)
    cred = obter_orgao(banco, fonte)
    if not cred:
        res = 'sem credencial legível cadastrada'
    else:
        try:
            st, valido = _http_teste(fonte, cred)
            res = f"HTTP {st} · {'JSON válido' if valido else 'resposta não é o JSON esperado'}"
        except Exception as e:
            res = f'falha de conexão ({type(e).__name__})'
    db.exe(banco, 'UPDATE credenciais_orgao SET testada_em=now(), testada_por=%s, teste_resultado=%s WHERE fonte=%s', (quem, res, fonte))
    return res
