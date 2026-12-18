"""Ativação de domínio pelo console (etapa 2 do modelo multi-órgão, 10/11/2026).

O app web NUNCA executa comandos na VPS: o console só grava o pedido (tabela `ativacoes`). O ativador da VPS
(deploy/ativador.sh, como root, a cada minuto) chama os comandos abaixo para ler e atualizar a fila e gerar o vhost:

  python -m app.ativacao pendentes              # um pedido por linha: ID<TAB>ACAO<TAB>DOMINIO
  python -m app.ativacao validar ID             # revalida o pedido (domínio cadastrado, formato, DNS na VPS); sai 0 se ok
  python -m app.ativacao vhost [--incluir ID] [--teste DOMINIO] [--www D1,D2]   # imprime o portal-orgaos.conf inteiro (nginx)
  python -m app.ativacao vhost --formato traefik [--entrada-http web] [--entrada-https websecure] [--resolvedor letsencrypt] [--www-dns 1] ...
                                                # imprime o portal-orgaos.yml (rotas do Traefik, ex.: VPS com Dokploy)
  python -m app.ativacao www DOMINIO            # o DNS de www.DOMINIO aponta só para a VPS? sai 0 se sim

www (03/12/2026): o endereço www.DOMINIO redireciona (301) para DOMINIO. No nginx, só entra para os domínios passados em
--www: o ativador passa os que têm certificado que cobre o www (ele pede o www junto quando o DNS do www aponta para a VPS).
No Traefik (--www-dns 1), entra quando o DNS do www aponta para a VPS; o Traefik tira o certificado do www sozinho.
Domínios secundários (18/12/2026): o órgão tem um domínio principal e pode ter secundários (ex.: o antigo, depois da troca).
Cada secundário (e o www dele) redireciona (301, mantendo caminho e consulta) para o principal. O ativador pede o certificado
do principal com o www e os secundários cujo DNS aponta só para a VPS; o que fica de fora não impede a publicação.
  python -m app.ativacao nomes DOMINIO          # "ok NOME" / "fora NOME": www e secundários (com os www) e se o DNS aponta para a VPS
  python -m app.ativacao vhost --certs "L1=n1+n2,L2=n3" [--ocupados n4,n5] ...
                                                # --certs: nomes cobertos por cada certificado guardado (pasta live/L); com ele, cada
                                                # nome extra usa o certificado que o cobre (o do principal ou um antigo, ex.: o do
                                                # domínio que virou secundário). --ocupados: nomes de outros sites da VPS (ficam de fora)
  python -m app.ativacao passo ID "texto"       # registra um passo (aparece no console)
  python -m app.ativacao concluir ID SITUACAO "mensagem"   # no_ar | desativado | erro

Separação gestão × portais (etapa A4): no papel "no" o mesmo ativador roda no NÓ. A fila (`ativacoes`) e os domínios publicados
(`dominios_publicados`) ficam no banco local; o pedido chega da gestão pela ordem "dominio" e os passos voltam pelo relatório do nó.
Na VPS da gestão (papel "tudo"), o vhost gerado aqui só leva os órgãos hospedados nesta VPS.
"""
import json, re, socket, sys
from . import config, db

DOMINIO = re.compile(r'^(?=.{4,253}\Z)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}\Z')
INC = f'/etc/nginx/conf.d/portal-comum{config.SUFIXO}.inc'   # um por instância: aponta para o app da instância (config.APP_ALIAS)
PREFIXO = f'portal-orgaos{config.SUFIXO}'                      # nomes das rotas/middlewares/serviço no Traefik, sem colidir entre instâncias

def vps_ip():
    """IP público da VPS: VPS_IP no .env ou o IP para onde aponta o domínio do console."""
    if config.env('VPS_IP'):
        return config.env('VPS_IP')
    try:
        return socket.gethostbyname(config.DOMINIO_GESTAO)
    except OSError:
        return ''

def resolver(dominio):
    """IPs (v4) que o DNS devolve agora para o domínio (lista vazia se não resolve)."""
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(dominio, 443, socket.AF_INET)})
    except OSError:
        return []

def dns(dominio, alvo=None):
    """O DNS aponta só para a VPS que hospeda o órgão? (alvo = IP do nó; sem alvo, o IP desta VPS)"""
    ips, alvo = resolver(dominio), alvo or vps_ip()
    return {'ips': ips, 'vps': alvo, 'ok': bool(ips) and bool(alvo) and ips == [alvo]}

def republicar_ok(dominio, alvo=None, publicado=False):
    """Publicar de novo com o domínio atrás de um proxy (ex.: Cloudflare com a nuvem laranja), 05/12/2026: vale quando o
    domínio JÁ está publicado e o DNS do www aponta só para a VPS (o caso de incluir o www). O certificado do domínio é
    renovado pelo desafio HTTP do Let's Encrypt, que passa pelo proxy (os blocos 80 e 443 respondem ao desafio)."""
    return bool(publicado) and bool(DOMINIO.match(dominio or '')) and dns('www.' + dominio, alvo)['ok']

def ip_do_no(no_id):
    """IP público informado pelo nó no último relatório."""
    n = db.um(db.PLATAFORMA, 'SELECT relatorio FROM nos WHERE id=%s', (no_id,))
    return ((n or {}).get('relatorio') or {}).get('ip', '')

def ultima(oid):
    return db.um(db.LOCAL, 'SELECT * FROM ativacoes WHERE orgao_id=%s ORDER BY id DESC LIMIT 1', (oid,))

def pedir(o, acao, quem):
    """Grava o pedido na fila. Devolve (ok, mensagem)."""
    if acao not in ('ativar', 'desativar'):
        return False, 'Ação inválida.'
    if not DOMINIO.match(o['dominio'] or ''):
        return False, 'Domínio do órgão em formato inválido.'
    u = ultima(o['id'])
    if u and u['situacao'] in ('pendente', 'processando'):
        return False, 'Já existe um pedido em andamento para este órgão.'
    no_id = o.get('no_id')
    alvo = ip_do_no(no_id) if no_id else None
    if no_id and not alvo:
        return False, 'O nó ainda não informou o IP público dele (relatório do nó). Confira em Nós e licenças.'
    if acao == 'ativar':
        d = dns(o['dominio'], alvo)
        if not d['ok'] and not republicar_ok(o['dominio'], alvo, o.get('vhost_ativo')):
            return False, f"O DNS de {o['dominio']} ainda não aponta só para {'o nó' if no_id else 'a VPS'} ({d['vps'] or '?'}): hoje devolve {', '.join(d['ips']) or 'nada'}."
    elif not o['vhost_ativo']:
        return False, 'O domínio não está publicado pelo console.'
    a = db.um(db.PLATAFORMA, 'INSERT INTO ativacoes (orgao_id, dominio, acao, pedido_por) VALUES (%s,%s,%s,%s) RETURNING id', (o['id'], o['dominio'], acao, quem))
    if no_id:  # o pedido vai para o ativador do nó; os passos voltam pelo relatório do nó
        from . import ordens
        ordens.enviar('dominio', {'ativacao_id': a['id'], 'orgao_id': o['id'], 'dominio': o['dominio'], 'acao': acao, 'pedido_por': quem},
                      orgao=o, no_id=no_id, quem=quem, resumo=f"{'publicar' if acao == 'ativar' else 'tirar do ar'} {o['dominio']}")
        return True, ('Pedido enviado ao nó: o ativador do nó emite o certificado, publica o domínio e os passos aparecem aqui em até 5 minutos.' if acao == 'ativar'
                      else 'Pedido para tirar do ar enviado ao nó: os passos aparecem aqui em até 5 minutos (o certificado fica guardado no nó).')
    return True, ('Pedido de ativação registrado: o ativador da VPS emite o certificado, publica o domínio e informa aqui em 1 a 3 minutos.' if acao == 'ativar'
                  else 'Pedido para tirar do ar registrado: o ativador da VPS remove o domínio do nginx em 1 a 3 minutos (o certificado fica guardado).')

def secundarios(o):
    """Domínios secundários do órgão (lista; na gestão vêm da tabela, no nó vêm da licença)."""
    v = (o or {}).get('dominios_secundarios')
    if v is None:
        v = (o or {}).get('secundarios')
    return [s for s in (v or []) if isinstance(s, str) and DOMINIO.match(s)]

def variantes(s):
    """O secundário e o www dele (o que já começa com www. fica só ele)."""
    return [s] if s.startswith('www.') else [s, f'www.{s}']

def principal_no_ar(o):
    """O domínio principal do órgão já está publicado? (o último pedido concluído do órgão deixou ESTE domínio no ar).
    Enquanto não estiver (logo depois da troca do principal), o portal segue atendendo também pelo domínio antigo."""
    try:
        u = db.um(db.LOCAL, "SELECT dominio, situacao FROM ativacoes WHERE orgao_id=%s AND situacao IN ('no_ar','desativado') ORDER BY id DESC LIMIT 1", (o['id'],))
    except Exception:
        return False
    return bool(u) and u['situacao'] == 'no_ar' and u['dominio'] == o['dominio']

def limpo(v):
    """'https://Cm.Exemplo.com/x' → 'cm.exemplo.com' (o que a pessoa colou no formulário)."""
    return re.sub(r'^[a-z]+://', '', str(v or '').strip().lower()).split('/')[0].split(':')[0].strip().rstrip('.')

MAX_SECUNDARIOS = 10

def conferir_dominios(o, principal, texto_secundarios, manter_antigo=True):
    """Confere o que o console vai gravar (18/12/2026). Devolve (principal, secundarios, erros).
    O www de cada domínio é automático; um domínio não pode ser de dois órgãos (principal ou secundário)."""
    erros, p = [], limpo(principal)
    if not DOMINIO.match(p):
        erros.append('Domínio principal inválido (ex.: portal.municipio.sp.gov.br).')
    lista = [limpo(x) for x in re.split(r'[\s,;]+', texto_secundarios or '') if x.strip()]
    if manter_antigo and p != o['dominio'] and o['dominio'] not in lista:
        lista.insert(0, o['dominio'])
    secs = []
    for s in lista:
        if not DOMINIO.match(s):
            erros.append(f'Domínio secundário inválido: {s[:80]}.')
        elif s == f'www.{p}':
            erros.append(f'{s} não precisa ser cadastrado: o www do domínio principal já redireciona sozinho.')
        elif s != p and s not in secs and not (s.startswith('www.') and s[4:] in lista):
            secs.append(s)
    if len(secs) > MAX_SECUNDARIOS:
        erros.append(f'No máximo {MAX_SECUNDARIOS} domínios secundários.')
    gestao = (config.DOMINIO_GESTAO or '').lower()
    if gestao and gestao in [p] + secs:
        erros.append('O domínio do console da gestão não pode ser domínio de órgão.')
    for x in db.todos(db.PLATAFORMA, 'SELECT id, nome, dominio, dominios_secundarios FROM orgaos WHERE id<>%s', (o['id'],)):
        deles = {x['dominio']} | set(x['dominios_secundarios'] or [])
        for n in [p] + secs:
            if n in deles or (n.startswith('www.') and n[4:] in deles) or f'www.{n}' in deles:
                erros.append(f"{n} já é domínio de outro órgão ({x['nome']}).")
    return p, secs, erros

def orgao_do_dominio(d):
    """Órgão cujo domínio PRINCIPAL é d (no nó, pela licença; na gestão, pelo cadastro)."""
    if config.PAPEL == 'no':
        from . import orgaos
        return next((o for o in orgaos.todos(ativos=False) if o['dominio'] == d), None)
    return db.um(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE dominio=%s', (d,))

def secundarios_de(d):
    return secundarios(orgao_do_dominio(d))

def nomes(d):
    """Nomes que podem entrar no certificado de d, cada um com o DNS conferido: [(nome, aponta_para_a_vps)].
    O www de d e, para cada secundário do órgão, o secundário e o www dele. Nome que é domínio principal de outro órgão publicado fica fora."""
    if not DOMINIO.match(d or ''):
        return []
    outros = set(dominios()) - {d}
    out, vistos = [], {d}
    for n in ['www.' + d] + [x for s in secundarios_de(d) for x in variantes(s)]:
        if n in vistos or n in outros or not DOMINIO.match(n):
            continue
        vistos.add(n)
        out.append((n, dns(n)['ok']))
    return out

def bloco(dominio, www=False, extras=()):
    """Dois blocos do nginx (porta 80 com o desafio do Let's Encrypt e porta 443 com o certificado) para um domínio já validado.
    Com www: a porta 80 atende também www.DOMINIO e um terceiro bloco (443) manda www.DOMINIO para DOMINIO (o certificado cobre os dois).
    extras (18/12/2026): [(nome, certificado)] de outros nomes que redirecionam (301) para DOMINIO — os secundários e os www deles.
    Com certificado (pasta live/ que cobre o nome), o nome ganha o bloco 443; sem, só a porta 80 (o desafio do Let's Encrypt e o 301)."""
    if not DOMINIO.match(dominio):
        raise ValueError(f'domínio inválido: {dominio!r}')
    for n, lin in extras:
        if not DOMINIO.match(n or '') or (lin and not DOMINIO.match(lin)):
            raise ValueError(f'nome inválido: {n!r}')
    grupos = {}  # certificado → nomes que redirecionam com ele
    if www:
        grupos[dominio] = [f'www.{dominio}']
    for n, lin in extras:
        if lin:
            grupos.setdefault(lin, []).append(n)
    extra = ''.join(f"""server {{
    listen 443 ssl http2;
    server_name {' '.join(ns)};
    ssl_certificate     /etc/letsencrypt/live/{lin}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/{lin}/privkey.pem;
    return 301 https://{dominio}$request_uri;
}}
""" for lin, ns in grupos.items())
    if extras:
        extra = f"""server {{
    listen 80;
    server_name {' '.join(n for n, _ in extras)};
    location /.well-known/acme-challenge/ {{ root /var/www/certbot; }}
    location / {{ return 301 https://{dominio}$request_uri; }}
}}
""" + extra
    return f"""server {{
    listen 80;
    server_name {dominio}{f' www.{dominio}' if www else ''};
    location /.well-known/acme-challenge/ {{ root /var/www/certbot; }}
    location / {{ return 301 https://$host$request_uri; }}
}}
server {{
    listen 443 ssl http2;
    server_name {dominio};
    ssl_certificate     /etc/letsencrypt/live/{dominio}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/{dominio}/privkey.pem;
    location /.well-known/acme-challenge/ {{ root /var/www/certbot; }}
    include {INC};
}}
""" + extra

def www_ok(dominio):
    """O DNS de www.DOMINIO aponta só para esta VPS?"""
    return bool(DOMINIO.match(dominio)) and dns('www.' + dominio)['ok']

def dominios(incluir=None, teste=None, excluir=None):
    """Domínios a publicar: órgãos com vhost_ativo, mais o do pedido em processamento (incluir), menos o retirado (excluir)
    e, no modo de teste do ativador, um domínio de teste (sem órgão)."""
    if config.PAPEL == 'no':
        linhas = db.todos(db.LOCAL, 'SELECT dominio, orgao_id FROM dominios_publicados ORDER BY orgao_id, dominio')
    else:  # só os órgãos hospedados nesta VPS (os dos nós são publicados pelo ativador de cada nó)
        linhas = db.todos(db.PLATAFORMA, 'SELECT dominio, id orgao_id FROM orgaos WHERE vhost_ativo AND no_id IS NULL ORDER BY id')
    doms = [r['dominio'] for r in linhas]
    if incluir:
        a = db.um(db.LOCAL, 'SELECT dominio, orgao_id FROM ativacoes WHERE id=%s', (incluir,))
        if a and a['orgao_id'] is not None:  # 18/12/2026: troca do principal — o domínio antigo do mesmo órgão deixa de ser principal
            doms = [r['dominio'] for r in linhas if r['orgao_id'] != a['orgao_id'] or r['dominio'] == a['dominio']]
        if a and a['dominio'] not in doms:
            doms.append(a['dominio'])
    if excluir:
        a = db.um(db.LOCAL, 'SELECT dominio FROM ativacoes WHERE id=%s', (excluir,))
        doms = [d for d in doms if not a or d != a['dominio']]
    if teste and teste not in doms:
        doms.append(teste)
    return doms

def ler_certs(txt):
    """'L1=n1+n2,L2=n3' (saída do ativador: nomes cobertos por cada certificado guardado) → {L1: {n1, n2}, L2: {n3}}."""
    out = {}
    for parte in (txt or '').split(','):
        if not parte.strip():
            continue
        lin, _, ns = parte.partition('=')
        nomes_ = [n for n in ns.split('+') if n]
        if not DOMINIO.match(lin) or any(not DOMINIO.match(n) for n in nomes_):
            raise ValueError(f'lista --certs inválida: {parte[:80]!r}')
        out[lin] = set(nomes_)
    return out

def _linhagem(n, d, certs):
    """Certificado guardado que cobre o nome n: o do principal d; senão um com o nome dele (ou do domínio sem o www)."""
    if n in certs.get(d, ()):
        return d
    for lin in (n, n[4:] if n.startswith('www.') else None):
        if lin and n in certs.get(lin, ()):
            return lin
    return None

def vhost(incluir=None, teste=None, excluir=None, www=(), certs=None, ocupados=()):
    """Conteúdo inteiro do portal-orgaos.conf (nginx). www = domínios cujo certificado cobre também o www.
    certs (18/12/2026) = {certificado: nomes cobertos}, lido pelo ativador nas pastas live/: com ele, o www e os secundários usam o
    certificado que os cobre, e domínio sem certificado guardado fica fora (o nginx -t recusaria). ocupados = nomes de outros sites."""
    doms = dominios(incluir, teste, excluir)
    if certs is None:
        certs = {d: {d, f'www.{d}'} if d in www else {d} for d in doms}
    else:
        doms = [d for d in doms if d in certs.get(d, ())]
    usados = set(doms) | set(ocupados)
    blocos = []
    for d in doms:
        w = f'www.{d}' in certs.get(d, ()) and f'www.{d}' not in usados
        if w:
            usados.add(f'www.{d}')
        ex = []
        for s in secundarios_de(d):
            for n in variantes(s):
                if n in usados or not DOMINIO.match(n):
                    continue
                usados.add(n)
                ex.append((n, _linhagem(n, d, certs)))
        blocos.append(bloco(d, w, ex))
    cab = ('# GERADO pelo ativador dos Portais (/opt/portal_web/deploy/ativador.sh) a partir do banco de controle. NÃO EDITE À MÃO.\n'
           '# Um par de blocos por órgão publicado pelo console (mais um para o www, quando o certificado cobre o www).\n'
           '# Domínios secundários (e os www deles) redirecionam para o principal.\n'
           '# O piloto fica em portal-bora.conf, salvo com PILOTO_PELO_ATIVADOR=1.\n\n')
    return cab + '\n'.join(blocos)

NOME_TRAEFIK = re.compile(r'^[A-Za-z0-9_-]{1,40}$')

def rotas_traefik(incluir=None, teste=None, excluir=None, entrada_http='web', entrada_https='websecure', resolvedor='letsencrypt', www_dns=False):
    """Conteúdo inteiro do portal-orgaos.yml para o provedor de arquivos do Traefik (VPS em que o Traefik, ex.: do Dokploy,
    ocupa as portas 80/443). O corpo é JSON — que também é YAML válido —, então nunca sai um arquivo malformado.
    Tudo leva o prefixo "portal-orgaos-" para não colidir com rotas de outros sistemas. O Traefik emite e renova o
    certificado sozinho (resolvedor ACME já configurado nele) e recarrega o arquivo ao ser trocado.
    Equivale ao portal-comum.inc do nginx: cabeçalhos de segurança, envio até 25 MB, compressão e http → https."""
    for n in (entrada_http, entrada_https, resolvedor):
        if not NOME_TRAEFIK.match(n or ''):
            raise ValueError(f'nome inválido para o Traefik: {n!r}')
    routers, middlewares = {}, {}
    for d in dominios(incluir, teste, excluir):
        if not DOMINIO.match(d):
            raise ValueError(f'domínio inválido: {d!r}')
        nome = f'{PREFIXO}-' + d.replace('.', '-')
        regra = f'Host(`{d}`)'
        routers[nome + '-http'] = {'rule': regra, 'entryPoints': [entrada_http], 'middlewares': [f'{PREFIXO}-https'],
                                   'service': f'{PREFIXO}-app'}
        routers[nome] = {'rule': regra, 'entryPoints': [entrada_https], 'service': f'{PREFIXO}-app', 'tls': {'certResolver': resolvedor},
                         'middlewares': [f'{PREFIXO}-cabecalhos', f'{PREFIXO}-limite', f'{PREFIXO}-gzip']}
        if www_dns and www_ok(d):  # www.DOMINIO → https://DOMINIO (o Traefik tira o certificado do www sozinho)
            rw = f'Host(`www.{d}`)'
            routers[nome + '-www-http'] = {'rule': rw, 'entryPoints': [entrada_http], 'middlewares': [f'{PREFIXO}-sem-www'], 'service': f'{PREFIXO}-app'}
            routers[nome + '-www'] = {'rule': rw, 'entryPoints': [entrada_https], 'service': f'{PREFIXO}-app', 'tls': {'certResolver': resolvedor},
                                      'middlewares': [f'{PREFIXO}-sem-www']}
        # secundários (18/12/2026): cada um (e o www dele) com o DNS na VPS redireciona para o principal
        sec = [n for s in secundarios_de(d) for n in variantes(s) if DOMINIO.match(n) and dns(n)['ok']]
        if sec:
            mw = f'{nome}-para-principal'
            middlewares[mw] = {'redirectRegex': {'regex': r'^https?://[^/]+(.*)$', 'replacement': f'https://{d}' + '${1}', 'permanent': True}}
            rs = ' || '.join(f'Host(`{n}`)' for n in sec)
            routers[nome + '-sec-http'] = {'rule': rs, 'entryPoints': [entrada_http], 'middlewares': [mw], 'service': f'{PREFIXO}-app'}
            routers[nome + '-sec'] = {'rule': rs, 'entryPoints': [entrada_https], 'service': f'{PREFIXO}-app', 'tls': {'certResolver': resolvedor},
                                      'middlewares': [mw]}
    conf = {'http': {
        'routers': routers,
        'middlewares': {
            **middlewares,
            f'{PREFIXO}-https': {'redirectScheme': {'scheme': 'https', 'permanent': True}},
            f'{PREFIXO}-sem-www': {'redirectRegex': {'regex': r'^https?://www\.([^/:]+)(?::\d+)?(.*)$', 'replacement': 'https://${1}${2}', 'permanent': True}},
            f'{PREFIXO}-cabecalhos': {'headers': {'contentTypeNosniff': True, 'referrerPolicy': 'strict-origin-when-cross-origin',
                                                     'stsSeconds': 31536000}},
            f'{PREFIXO}-limite': {'buffering': {'maxRequestBodyBytes': 25 * 1024 * 1024}},
            f'{PREFIXO}-gzip': {'compress': {}},
        },
        'services': {f'{PREFIXO}-app': {'loadBalancer': {'passHostHeader': True, 'servers': [{'url': f'http://{config.APP_ALIAS}:8000'}]}}},
    }}
    cab = ('# GERADO pelo ativador dos Portais (/opt/portal_web/deploy/ativador.sh) a partir do banco. NÃO EDITE À MÃO.\n'
           '# Rotas do Traefik para os órgãos publicados pelo console (formato JSON, que o Traefik lê como YAML).\n')
    return cab + json.dumps(conf, indent=2, ensure_ascii=False) + '\n'

def validar(aid):
    if config.PAPEL == 'no':
        from . import orgaos
        a = db.um(db.LOCAL, 'SELECT * FROM ativacoes WHERE id=%s', (aid,))
        o = orgaos.por_id(a['orgao_id']) if a else None
        if a:
            a = dict(a, dom_orgao=(o or {}).get('dominio'))
    else:
        a = db.um(db.PLATAFORMA, 'SELECT a.*, o.dominio dom_orgao, o.vhost_ativo FROM ativacoes a JOIN orgaos o ON o.id=a.orgao_id WHERE a.id=%s AND o.no_id IS NULL', (aid,))
    if not a:
        return 'pedido inexistente'
    if a['situacao'] not in ('pendente', 'processando'):
        return f"pedido já concluído ({a['situacao']})"
    if a['dominio'] != a['dom_orgao'] or not DOMINIO.match(a['dominio']):
        return 'domínio do pedido não confere com o cadastro do órgão'
    if a['acao'] == 'ativar' and not dns(a['dominio'])['ok']:
        publicado = (bool(db.um(db.LOCAL, 'SELECT 1 x FROM dominios_publicados WHERE dominio=%s', (a['dominio'],))) if config.PAPEL == 'no'
                     else bool(a.get('vhost_ativo')))
        if not republicar_ok(a['dominio'], None, publicado):
            return 'o DNS não aponta para a VPS'
    return ''

def passo(aid, txt):
    db.exe(db.LOCAL, "UPDATE ativacoes SET situacao=CASE WHEN situacao='pendente' THEN 'processando' ELSE situacao END, passos = passos || %s::jsonb WHERE id=%s",
           (json.dumps([{'em': config.agora().strftime('%d/%m %H:%M:%S'), 'txt': txt[:300]}]), aid))

def concluir(aid, situacao, msg):
    if situacao not in ('no_ar', 'desativado', 'erro'):
        raise ValueError(situacao)
    a = db.um(db.LOCAL, 'SELECT * FROM ativacoes WHERE id=%s', (aid,))
    db.exe(db.LOCAL, 'UPDATE ativacoes SET situacao=%s, mensagem=%s, concluido_em=now() WHERE id=%s', (situacao, msg[:500], aid))
    if config.PAPEL == 'no':  # nó: domínios publicados ficam no banco local; o console recebe pelo relatório do nó
        if situacao == 'no_ar':
            # 18/12/2026: um principal por órgão — o anterior (troca do principal) sai da lista; se for secundário, redireciona
            if a['orgao_id'] is not None:
                db.exe(db.LOCAL, 'DELETE FROM dominios_publicados WHERE orgao_id=%s AND dominio<>%s', (a['orgao_id'], a['dominio']))
            db.exe(db.LOCAL, 'INSERT INTO dominios_publicados (dominio, orgao_id) VALUES (%s,%s) ON CONFLICT (dominio) DO UPDATE SET orgao_id=EXCLUDED.orgao_id', (a['dominio'], a['orgao_id']))
        elif situacao == 'desativado':
            db.exe(db.LOCAL, 'DELETE FROM dominios_publicados WHERE dominio=%s', (a['dominio'],))
        return
    if situacao in ('no_ar', 'desativado'):
        db.exe(db.PLATAFORMA, 'UPDATE orgaos SET vhost_ativo=%s WHERE id=%s', (situacao == 'no_ar', a['orgao_id']))
    db.exe(db.PLATAFORMA, 'INSERT INTO log_console (quem, acao) VALUES (%s,%s)', ('ativador da VPS', f"Domínio {a['dominio']}: {a['acao']} → {situacao}. {msg[:300]}"))

def main(args):
    cmd = args[0] if args else ''
    if cmd == 'pendentes':
        sql = ("SELECT id, acao, dominio FROM ativacoes WHERE situacao='pendente' ORDER BY id" if config.PAPEL == 'no' else  # pedidos de órgão de nó são do ativador do nó
               "SELECT a.id, a.acao, a.dominio FROM ativacoes a JOIN orgaos o ON o.id=a.orgao_id WHERE a.situacao='pendente' AND o.no_id IS NULL ORDER BY a.id")
        for a in db.todos(db.LOCAL, sql):
            print(f"{a['id']}\t{a['acao']}\t{a['dominio']}")
    elif cmd == 'validar':
        erro = validar(int(args[1]))
        print(erro or 'ok')
        return 1 if erro else 0
    elif cmd == 'vhost':
        op = dict(zip(args[1::2], args[2::2]))
        if '--teste' in op and not DOMINIO.match(op['--teste']):
            print('domínio de teste inválido', file=sys.stderr); return 2
        alvo = (int(op['--incluir']) if '--incluir' in op else None, op.get('--teste'), int(op['--excluir']) if '--excluir' in op else None)
        www = [w for w in op.get('--www', '').split(',') if w]
        if any(not DOMINIO.match(w) for w in www):
            print('lista --www inválida', file=sys.stderr); return 2
        try:
            certs = ler_certs(op['--certs']) if '--certs' in op else None
        except ValueError as e:
            print(e, file=sys.stderr); return 2
        ocupados = [n for n in op.get('--ocupados', '').split(',') if DOMINIO.match(n)]  # server_name de outros sites (regex, "_" etc. não contam)
        if op.get('--formato') == 'traefik':
            try:
                sys.stdout.write(rotas_traefik(*alvo, entrada_http=op.get('--entrada-http', 'web'),
                                               entrada_https=op.get('--entrada-https', 'websecure'), resolvedor=op.get('--resolvedor', 'letsencrypt'),
                                               www_dns=op.get('--www-dns') == '1'))
            except ValueError as e:
                print(e, file=sys.stderr); return 2
        else:
            try:
                sys.stdout.write(vhost(*alvo, www=www, certs=certs, ocupados=ocupados))
            except ValueError as e:
                print(e, file=sys.stderr); return 2
    elif cmd == 'nomes':
        for n, ok in nomes(args[1] if len(args) > 1 else ''):
            print(('ok ' if ok else 'fora ') + n)
    elif cmd == 'www':
        ok = len(args) > 1 and www_ok(args[1])
        print('ok' if ok else 'não')
        return 0 if ok else 1
    elif cmd == 'passo':
        passo(int(args[1]), args[2])
    elif cmd == 'concluir':
        concluir(int(args[1]), args[2], args[3] if len(args) > 3 else '')
    elif cmd == 'vps-ip':
        print(vps_ip())
    else:
        print(__doc__, file=sys.stderr); return 2
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    finally:
        db.fechar()
