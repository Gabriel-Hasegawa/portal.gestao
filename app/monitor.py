"""Monitoramento dos portais e das VPS (19/12/2026, uni195). Só na gestão; roda num serviço próprio (docker compose: "monitor"),
separado do worker, para uma coleta demorada nunca atrasar o aviso de queda.

A cada minuto:
  1. testa a página inicial de cada portal publicado pelo endereço público e, quando há Cloudflare na frente (ou quando o
     endereço público falha), também direto na VPS: assim o aviso diz onde está o problema;
  2. lê a medida de cada VPS (deploy/medidor.sh: memória, disco, carga, containers, backup, reinício);
  3. compara com os limites, abre e fecha incidentes e manda e-mail a todos os usuários ativos do console;
  4. avisa o vigia externo (Healthchecks.io) que a gestão está viva: se o sinal parar, é ele quem avisa.

Contra aviso falso e repetido: só depois de falhas seguidas; um aviso por problema, lembrete espaçado e aviso de volta; VPS fora
do ar vira UM aviso com os portais afetados; problema que vai e volta para de gerar e-mail por algumas horas; teto diário.
Sem dados pessoais; a URL do vigia é segredo (cifrada, nunca em log)."""
import json, re, socket, ssl, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from psycopg.types.json import Jsonb
from . import config, db

PASSO = 60                      # segundos entre os ciclos
FALHAS = 3                      # falhas seguidas até "fora do ar"
VOLTAS = 3                      # ciclos bons até fechar o incidente
ESPERA_HTTP = 15                # segundos
LENTO_MS, LENTAS = 8000, 5
CERT_AVISO, CERT_CRITICO = 14, 3   # dias
VPS_SEM_SINAL = 240             # segundos sem medida (com os portais dela também sem resposta) = VPS fora do ar
MEDIDOR_PARADO = 900
NO_CALADO = 45 * 60             # o worker do nó pode passar vários minutos numa coleta
MEM_AVISO, DISCO_AVISO, DISCO_CRITICO, INODES_AVISO, CARGA_AVISO = 90, 85, 95, 90, 3   # %; carga = vezes o número de núcleos
CONT_MEM = 92                   # % do limite de memória do container
BACKUP_H = 30                   # horas sem backup concluído
VEZES = {'mem': 5, 'disco': 3, 'inodes': 3, 'carga': 10, 'docker': 3, 'parado': 3, 'saude': 3, 'cmem': 5}   # medidas seguidas
LEMBRETE = {'critico': 6 * 3600, 'aviso': 24 * 3600}
REPETE_H, REPETE_MAX = 6, 3     # o mesmo problema avisado 3 vezes em 6 h: para de mandar e-mail (segue no histórico)
TETO_DIA = 40                   # e-mails por pessoa por dia (o Gmail limita o total da conta)
ARQ_HOST = Path(config.env('MEDIDAS_DIR', '/srv/medidas')) / 'host.json'
AGENTE = 'PortaisMunicipais-monitor/1.0 (bot)'   # "monitor"/"bot": não conta como visita nas métricas do portal
CFG = 'monitor'
RX_VIGIA = re.compile(r'https://hc-ping\.com/[A-Za-z0-9_-]{8,80}(/[a-z0-9_-]{1,100})?')


def agora():
    return datetime.now(timezone.utc)


# ---------- configuração (console) ----------
def conf():
    v = (db.um(db.PLATAFORMA, 'SELECT valor FROM config_console WHERE chave=%s', (CFG,)) or {}).get('valor') or {}
    return {'avisos': v.get('avisos', True), 'vigia': v.get('vigia', ''), 'vigia_em': v.get('vigia_em', ''), 'vigia_por': v.get('vigia_por', '')}


def gravar_conf(**mud):
    v = dict(conf(), **mud)
    db.exe(db.PLATAFORMA, 'INSERT INTO config_console (chave, valor) VALUES (%s,%s) ON CONFLICT (chave) DO UPDATE SET valor=EXCLUDED.valor', (CFG, Jsonb(v)))


def salvar_vigia(url, quem):
    """Grava (cifrada) ou apaga a URL de sinal. Devolve a mensagem de erro ou ''."""
    from . import credenciais
    url = (url or '').strip()
    if url and not RX_VIGIA.fullmatch(url):
        return 'Cole a URL de ping do Healthchecks.io (começa com https://hc-ping.com/).'
    if url and not credenciais.chave_ok():
        return 'Falta a CHAVE_CREDENCIAIS no .env: sem ela a URL não pode ser guardada cifrada.'
    gravar_conf(vigia=credenciais._fernet().encrypt(url.encode()).decode() if url else '', vigia_em=datetime.now().strftime('%d/%m/%Y %H:%M') if url else '', vigia_por=quem if url else '')
    if not url:
        estado_set('vigia', {})
    return ''


def _url_vigia():
    from . import credenciais
    v = conf()['vigia']
    return credenciais._fernet().decrypt(v.encode()).decode() if v else ''


def estado(chave):
    return (db.um(db.PLATAFORMA, 'SELECT valor FROM monitor_estado WHERE chave=%s', (chave,)) or {}).get('valor') or {}


def estado_set(chave, valor):
    db.exe(db.PLATAFORMA, 'INSERT INTO monitor_estado (chave, valor) VALUES (%s,%s) ON CONFLICT (chave) DO UPDATE SET valor=EXCLUDED.valor', (chave, Jsonb(valor)))


def destinatarios():
    return [g['email'] for g in db.todos(db.PLATAFORMA, 'SELECT email FROM gestores WHERE ativo ORDER BY id') if g['email']]


# ---------- teste dos portais ----------
def _falha(e):
    """(tipo, motivo) de uma exceção de rede, em português."""
    import httpx
    t, c = str(e).lower(), e
    while c is not None:
        if isinstance(c, socket.gaierror):
            return 'dns', 'o DNS não encontra o endereço'
        if isinstance(c, ssl.SSLCertVerificationError):
            return 'cert', 'certificado HTTPS vencido ou inválido'
        c = c.__cause__ or c.__context__
    if 'name or service not known' in t or 'name resolution' in t or 'no address' in t:
        return 'dns', 'o DNS não encontra o endereço'
    if 'certificate' in t:
        return 'cert', 'certificado HTTPS vencido ou inválido'
    if isinstance(e, httpx.ConnectTimeout):
        return 'conexao', 'a VPS não respondeu (tempo esgotado)'
    if isinstance(e, httpx.TimeoutException):
        return 'demora', f'o portal não respondeu em {ESPERA_HTTP} segundos'
    if isinstance(e, httpx.ConnectError):
        return 'conexao', 'sem conexão com a VPS'
    if isinstance(e, httpx.TooManyRedirects):
        return 'http', 'o portal entrou em redirecionamento sem fim'
    return 'conexao', f'a conexão caiu no meio da resposta ({type(e).__name__})'


def buscar(dominio, ip='', caminho='/'):
    """Uma visita. ip: fala direto com a VPS (o nome vai no TLS e no cabeçalho), sem passar pelo DNS nem pela Cloudflare."""
    import httpx
    ini = time.monotonic()
    h, ext = {'User-Agent': AGENTE}, {}
    if ip:
        h['Host'], ext = dominio, {'sni_hostname': dominio}
    r = {'ok': False, 'tipo': '', 'motivo': '', 'http': None, 'ms': None}
    try:
        with httpx.Client(timeout=ESPERA_HTTP, follow_redirects=not ip, headers=h) as c:
            x = c.get(f'https://{ip or dominio}{caminho}', extensions=ext)
        r.update(http=x.status_code, ms=int((time.monotonic() - ini) * 1000))
        fim = (x.url.host or '').lower()
        if not ip and fim.removeprefix('www.') != dominio.removeprefix('www.'):
            r.update(tipo='desvio', motivo=f'o endereço está abrindo outro site ({fim[:80]})')
        elif x.status_code < 400 or x.headers.get('cf-mitigated') or (x.status_code == 503 and 'noindex' in x.headers.get('x-robots-tag', '')):
            r['ok'] = True   # 503 + noindex = "Portal em preparação", ligado pelo próprio órgão; cf-mitigated = a Cloudflare desafiou o teste
        elif 520 <= x.status_code <= 526:
            r.update(tipo='http', motivo=f'a Cloudflare não conseguiu falar com a VPS (erro {x.status_code})')
        else:
            r.update(tipo='http', motivo=f'o portal respondeu com erro {x.status_code}')
    except Exception as e:
        r['tipo'], r['motivo'] = _falha(e)
    return r


def ips(dominio):
    try:
        return {x[4][0] for x in socket.getaddrinfo(dominio, 443, socket.AF_INET)}
    except OSError:
        return set()


def validade_cert(dominio, ip=''):
    try:
        with socket.create_connection((ip or dominio, 443), timeout=10) as s, ssl.create_default_context().wrap_socket(s, server_hostname=dominio) as t:
            return datetime.fromtimestamp(ssl.cert_time_to_seconds(t.getpeercert()['notAfter']), timezone.utc)
    except Exception:
        return None


def internet_ok():
    """A própria gestão tem internet? (senão a falha é daqui, e não dos portais)"""
    for ip in ('1.1.1.1', '8.8.8.8', '9.9.9.9'):
        try:
            socket.create_connection((ip, 443), timeout=5).close()
            return True
        except OSError:
            pass
    return False


def alvos():
    """Portais publicados (fora os que estão em publicação ou retirada agora) e o próprio console."""
    from . import ativacao as AT
    l = []
    for o in db.todos(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE ativo AND vhost_ativo ORDER BY id'):
        u = AT.ultima(o['id'])
        if u and u['situacao'] in ('pendente', 'processando'):
            continue
        l.append({'alvo': f"orgao:{o['id']}", 'nome': o['nome'], 'dominio': o['dominio'], 'no_id': o['no_id'], 'ip': AT.ip_do_no(o['no_id']) if o['no_id'] else AT.vps_ip(), 'caminho': '/'})
    l.append({'alvo': 'console', 'nome': 'Console da Gestão', 'dominio': config.DOMINIO_GESTAO, 'no_id': None, 'ip': '', 'caminho': '/saude'})
    return l


def testar(a, cert=False):
    """Teste completo de um alvo: público, direto na VPS quando faz diferença, e validade do certificado."""
    pub = buscar(a['dominio'], caminho=a['caminho'])
    direto, proxy = None, bool(a['ip']) and a['ip'] not in ips(a['dominio'])
    if a['ip'] and (proxy or not pub['ok']):
        direto = buscar(a['dominio'], a['ip'], a['caminho'])
    motivo = pub['motivo']
    if not pub['ok'] and direto:
        motivo += ('. Direto na VPS o portal responde: o problema está no DNS ou na Cloudflare' if proxy else '. Um segundo teste, logo em seguida, respondeu: a falha é intermitente') if direto['ok'] else f". Direto na VPS: {direto['motivo']}"
    val = [v for v in ((validade_cert(a['dominio']), validade_cert(a['dominio'], a['ip']) if proxy else None) if cert else ()) if v]
    return dict(pub, motivo=motivo, direto=dict(direto, proxy=proxy) if direto else None, sem_conexao=not pub['ok'] and (direto or pub)['tipo'] == 'conexao', cert_ate=min(val) if val else None)


def registrar_teste(a, r, t=None):
    t = t or agora()
    p = db.um(db.PLATAFORMA, 'SELECT * FROM monitor_portais WHERE alvo=%s', (a['alvo'],)) or {}
    if p and p['dominio'] != a['dominio']:   # trocou o domínio principal: começa do zero
        p = {}
    falhas = 0 if r['ok'] else p.get('falhas', 0) + 1
    lentas = p.get('lentas', 0) + 1 if r['ok'] and (r['ms'] or 0) > LENTO_MS else 0
    desde = (p.get('ok_desde') or t) if r['ok'] else None
    cert = r.get('cert_ate')
    db.exe(db.PLATAFORMA, """INSERT INTO monitor_portais (alvo, nome, dominio, no_id, ok, falhas, lentas, tipo, motivo, sem_conexao, ms, http, direto, cert_ate, cert_visto, ok_desde, verificado_em)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (alvo) DO UPDATE SET nome=EXCLUDED.nome, dominio=EXCLUDED.dominio, no_id=EXCLUDED.no_id, ok=EXCLUDED.ok,
                             falhas=EXCLUDED.falhas, lentas=EXCLUDED.lentas, tipo=EXCLUDED.tipo, motivo=EXCLUDED.motivo, sem_conexao=EXCLUDED.sem_conexao, ms=EXCLUDED.ms, http=EXCLUDED.http, direto=EXCLUDED.direto,
                             cert_ate=EXCLUDED.cert_ate, cert_visto=EXCLUDED.cert_visto, ok_desde=EXCLUDED.ok_desde, verificado_em=EXCLUDED.verificado_em""",
           (a['alvo'], a['nome'], a['dominio'], a['no_id'], r['ok'], falhas, lentas, r['tipo'], r['motivo'][:400], r['sem_conexao'], r['ms'], r['http'], Jsonb(r['direto']) if r['direto'] else None,
            cert or p.get('cert_ate'), t if cert else p.get('cert_visto'), desde, t))
    db.exe(db.PLATAFORMA, """INSERT INTO monitor_dias (alvo, dia, total, falhas, soma_ms) VALUES (%s,%s,1,%s,%s)
                             ON CONFLICT (alvo, dia) DO UPDATE SET total=monitor_dias.total+1, falhas=monitor_dias.falhas+EXCLUDED.falhas, soma_ms=monitor_dias.soma_ms+EXCLUDED.soma_ms""",
           (a['alvo'], config.hoje(), int(not r['ok']), r['ms'] or 0 if r['ok'] else 0))


def testar_todos(t=None):
    """Devolve False se a gestão está sem internet (nada é registrado: não dá para culpar os portais)."""
    l = alvos()
    vistos = {p['alvo']: p for p in db.todos(db.PLATAFORMA, 'SELECT alvo, dominio, cert_visto FROM monitor_portais')}
    velho = agora() - timedelta(hours=6)
    quer = lambda a: not (vistos.get(a['alvo']) and vistos[a['alvo']]['dominio'] == a['dominio'] and vistos[a['alvo']]['cert_visto'] and vistos[a['alvo']]['cert_visto'] > velho)
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda a: testar(a, quer(a)), l))
    if any(not r['ok'] for r in res) and not internet_ok():
        return False
    for a, r in zip(l, res):
        registrar_teste(a, r, t)
    db.exe(db.PLATAFORMA, 'DELETE FROM monitor_portais WHERE NOT alvo = ANY(%s)', ([a['alvo'] for a in l],))
    return True


# ---------- medidas das VPS ----------
def limpar_medida(d):
    """Só os campos conhecidos, nos tipos certos (o que chega do nó é dado, nunca instrução). ValueError se não serve."""
    if not isinstance(d, dict) or not re.fullmatch(r'[0-9a-f]{16}', str(d.get('vps', ''))) or not re.fullmatch(r'portal_web(-[a-z0-9]{1,20})?', str(d.get('pasta', ''))):
        raise ValueError('medida inválida')
    def n(k, o=d, teto=1e12):
        v = o.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= teto:
            raise ValueError(f'medida inválida: {k}')
        return v
    def s(v, mx=80):
        return re.sub(r'[^A-Za-z0-9_.:+-]', '', str(v or ''))[:mx]
    m = {k: n(k) for k in ('em', 'boot', 'nucleos', 'cpu_pct', 'mem_total_mb', 'mem_livre_mb', 'swap_total_mb', 'swap_livre_mb', 'disco_total_mb', 'disco_usado_mb', 'disco_livre_mb', 'inodes_pct')}
    cg, cs = d.get('carga'), d.get('containers')
    if not isinstance(cg, list) or len(cg) != 3 or not isinstance(cs, list) or len(cs) > 80 or not m['mem_total_mb'] or not m['disco_total_mb'] or not m['nucleos']:
        raise ValueError('medida inválida')
    m.update(vps=d['vps'], pasta=d['pasta'], host=s(d.get('host')), ip=s(d.get('ip'), 45), backup_em=s(d.get('backup_em'), 40), docker=d.get('docker') is True,
             carga=[n('x', {'x': x}, 1e5) for x in cg],
             containers=[{'nome': s(c.get('nome')), 'estado': s(c.get('estado'), 20), 'saude': s(c.get('saude'), 20), **{k: n(k, c) for k in ('reinicios', 'limite_mb', 'mem_pct', 'cpu_pct')}} for c in cs if isinstance(c, dict)])
    m['mem_pct'] = round(100 * (1 - m['mem_livre_mb'] / m['mem_total_mb']), 1)
    m['disco_pct'] = round(100 * m['disco_usado_mb'] / max(1, m['disco_usado_mb'] + m['disco_livre_mb']), 1)   # como o df: sem a reserva do sistema
    return m


def condicoes(m):
    """Regras desta medida que estão fora do limite: chave → True."""
    r = {'mem': m['mem_pct'] >= MEM_AVISO, 'disco': m['disco_pct'] >= DISCO_AVISO, 'inodes': m['inodes_pct'] >= INODES_AVISO,
         'carga': m['carga'][1] >= CARGA_AVISO * m['nucleos'], 'docker': not m['docker']}
    for c in m['containers']:
        r[f"parado:{c['nome']}"] = c['estado'] != 'running'
        r[f"saude:{c['nome']}"] = c['estado'] == 'running' and c['saude'] == 'unhealthy'
        r[f"cmem:{c['nome']}"] = c['limite_mb'] > 0 and c['mem_pct'] >= CONT_MEM
    return {k for k, v in r.items() if v}


def registrar_medida(d, no_id=None, t=None):
    """Guarda a medida. Duas instâncias do portal na mesma VPS mandam a mesma chave: contam como uma."""
    t = t or agora(); m = limpar_medida(d)
    p = db.um(db.PLATAFORMA, 'SELECT * FROM monitor_vps WHERE chave=%s', (m['vps'],))
    ins = dict(p['instancias']) if p else {}
    ins[m['pasta']] = {'no_id': no_id, 'backup': m['backup_em'], 'visto': t.isoformat()}
    cont, contado = (p['contagem'], p['contado_em']) if p else ({}, None)
    if not contado or (t - contado).total_seconds() >= 45:
        fora = condicoes(m)
        cont, contado = {k: cont.get(k, 0) + 1 for k in fora}, t
        if p:
            eventos(m, p['ultima'], t)
        h = db.um(db.PLATAFORMA, 'SELECT max(em) em FROM monitor_medidas WHERE vps=%s', (m['vps'],))['em']
        if not h or (t - h).total_seconds() >= 600:
            db.exe(db.PLATAFORMA, 'INSERT INTO monitor_medidas (vps, em, mem_pct, disco_pct, carga) VALUES (%s,%s,%s,%s,%s)', (m['vps'], t, m['mem_pct'], m['disco_pct'], m['carga'][1]))
    if not m['ip'] and p:
        m['ip'] = p['ultima'].get('ip', '')
    db.exe(db.PLATAFORMA, """INSERT INTO monitor_vps (chave, ultima, em, contado_em, contagem, instancias) VALUES (%s,%s,%s,%s,%s,%s)
                             ON CONFLICT (chave) DO UPDATE SET ultima=EXCLUDED.ultima, em=EXCLUDED.em, contado_em=EXCLUDED.contado_em, contagem=EXCLUDED.contagem, instancias=EXCLUDED.instancias""",
           (m['vps'], Jsonb(m), t, contado, Jsonb(cont), Jsonb(ins)))
    return m


def eventos(m, antes, t):
    """Acontecimentos sem duração: VPS reiniciada e container que caiu e voltou sozinho. Entram já fechados, com aviso."""
    nome = nome_vps(m)
    if m['boot'] - antes.get('boot', m['boot']) > 60:   # o btime oscila alguns segundos
        quando = datetime.fromtimestamp(m['boot'], timezone.utc).astimezone().strftime('%d/%m às %H:%M')
        _evento(f"vps:{m['vps']}:reinicio", 'aviso', f'{nome} foi reiniciada', f'A VPS ligou de novo em {quando}. Se não foi manutenção programada, confira com a empresa que hospeda.', t)
    velhos = {c['nome']: c['reinicios'] for c in antes.get('containers', [])}
    for c in m['containers']:
        n = c['reinicios'] - velhos.get(c['nome'], c['reinicios'])
        if n > 0:
            _evento(f"vps:{m['vps']}:caiu:{c['nome']}", 'aviso', f"{servico(c['nome'])} caiu e voltou sozinho", f"{nome}: o serviço {c['nome']} reiniciou {'uma vez' if n == 1 else f'{int(n)} vezes'}. Pode ser falta de memória ou erro no programa.", t)


def _evento(chave, nivel, titulo, detalhe, t):
    db.exe(db.PLATAFORMA, 'INSERT INTO monitor_incidentes (chave, nivel, titulo, detalhe, inicio, fim) VALUES (%s,%s,%s,%s,%s,%s)', (chave, nivel, titulo, detalhe, t, t))


def nome_vps(m):
    return f"VPS {m.get('ip') or m.get('host') or m['vps']}"


SERVICOS = {'app': 'O site', 'worker': 'O serviço de tarefas', 'db': 'O banco de dados', 'cameras': 'O conversor de câmeras', 'monitor': 'O monitoramento', 'nginx': 'O servidor web (nginx)', 'certbot': 'O renovador de certificados'}
def servico(container):
    p = re.sub(r'-\d+$', '', container).split('-')[-1]
    return SERVICOS.get(p, f'O serviço {container}')


def ler_host():
    """Medida desta VPS (a da gestão), gravada pelo medidor. Só vale se for nova."""
    try:
        d = json.loads(ARQ_HOST.read_text(encoding='utf-8'))
        if time.time() - d['em'] > 180 or d['em'] == ler_host.ultima:
            return False
        from . import ativacao as AT
        registrar_medida(dict(d, ip=d.get('ip') or AT.vps_ip()))
        ler_host.ultima = d['em']
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False
ler_host.ultima = None


def vps_todas():
    """VPS em uso, com os portais e nós de cada uma (some quando o último nó dela é excluído)."""
    nos = {n['id']: n for n in db.todos(db.PLATAFORMA, 'SELECT id, nome, ultimo_contato FROM nos WHERE ativo')}
    l = []
    for v in db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_vps ORDER BY chave'):
        v['instancias'] = {k: i for k, i in v['instancias'].items() if i['no_id'] is None or i['no_id'] in nos}
        if v['instancias']:
            v['nos'] = {i['no_id'] for i in v['instancias'].values()}
            v['nome'] = nome_vps(v['ultima']); v['gestao'] = None in v['nos']
            l.append(v)
    return sorted(l, key=lambda v: not v['gestao'])


# ---------- avaliação ----------
def avaliar(t, inicio=None):
    """(problemas, congelados). problemas: chave → dict(nivel, titulo, detalhe). congelados: prefixos sem informação nova
    (nem abrem nem fecham)."""
    P, gelo = {}, []
    def põe(chave, nivel, titulo, detalhe=''):
        P[chave] = {'nivel': nivel, 'titulo': titulo, 'detalhe': detalhe}
    portais = db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_portais ORDER BY alvo')
    con = next((p for p in portais if p['alvo'] == 'console'), None)
    # com o console fora do ar (ou recém-voltado) as medidas dos nós não chegam: a ausência delas não prova nada
    confia = bool(con and con['ok'] and con['ok_desde'] and (t - con['ok_desde']).total_seconds() >= 300) and (not inicio or (t - inicio).total_seconds() >= 300)
    fora_vps, segura = set(), set()
    for v in vps_todas():
        k, m, idade = f"vps:{v['chave']}", v['ultima'], (t - v['em']).total_seconds()
        dela = [p for p in portais if p['alvo'] != 'console' and p['no_id'] in v['nos']]
        mudos = bool(dela) and all(p['falhas'] >= 2 and p['sem_conexao'] for p in dela)
        if idade > VPS_SEM_SINAL:
            gelo.append(k + ':')
            if confia and mudos:
                fora_vps |= {p['alvo'] for p in dela}
                põe(f'{k}:fora', 'critico', f"{v['nome']} fora do ar", f"Sem sinal da VPS desde {hora(v['em'])} e nenhum portal dela responde. Portais afetados: " + '; '.join(f"{p['nome']} ({p['dominio']})" for p in dela) + '.')
            elif (confia or v['gestao']) and idade > MEDIDOR_PARADO:
                põe(f'{k}:medidor', 'aviso', f"{v['nome']} parou de mandar medidas", f"Última medida em {hora(v['em'])}. " + ('Os portais dela respondem, mas' if dela and not mudos else 'Enquanto isso,') + ' não é possível vigiar memória e disco.')
            continue
        if mudos and idade > 100:   # pode ser a VPS inteira: espera mais um pouco para mandar um aviso só
            segura |= {p['alvo'] for p in dela}
        c = v['contagem']; on = lambda r: c.get(r, 0) >= VEZES[r.split(':')[0]]
        gb = lambda mb: f'{mb / 1024:.1f}'.replace('.', ',') + ' GB'
        if on('mem'): põe(f'{k}:mem', 'critico', f"{v['nome']} com pouca memória", f"{m['mem_pct']:.0f}% em uso; restam {gb(m['mem_livre_mb'])} de {gb(m['mem_total_mb'])}.")
        if on('disco'): põe(f'{k}:disco', 'critico' if m['disco_pct'] >= DISCO_CRITICO else 'aviso', f"{v['nome']} com pouco espaço em disco", f"{m['disco_pct']:.0f}% em uso; restam {gb(m['disco_livre_mb'])}. Com o disco cheio, o banco de dados e os portais param.")
        if on('inodes'): põe(f'{k}:inodes', 'aviso', f"{v['nome']} perto do limite de arquivos", f"{m['inodes_pct']:.0f}% do número máximo de arquivos do disco.")
        if on('carga'): põe(f'{k}:carga', 'aviso', f"{v['nome']} sobrecarregada", f"Carga {m['carga'][1]:.1f} para {int(m['nucleos'])} núcleo(s) de processador há mais de 10 minutos.".replace('.', ',', 1))
        if on('docker'): põe(f'{k}:docker', 'critico', f"{v['nome']}: o Docker não responde", 'O Docker é o programa que mantém os portais no ar.')
        for x in m['containers']:
            n = x['nome']
            if on(f'parado:{n}'): põe(f'{k}:parado:{n}', 'critico', f'{servico(n)} está parado', f"{v['nome']}: serviço {n} ({x['estado']}).")
            if on(f'saude:{n}'): põe(f'{k}:saude:{n}', 'critico', f'{servico(n)} não está respondendo', f"{v['nome']}: serviço {n} ligado, mas reprovado na verificação interna.")
            if on(f'cmem:{n}'): põe(f'{k}:cmem:{n}', 'aviso', f'{servico(n)} está no limite de memória', f"{v['nome']}: serviço {n} usa {x['mem_pct']:.0f}% dos {int(x['limite_mb'])} MB reservados. Se passar, ele reinicia.")
        for pasta, i in v['instancias'].items():
            try:
                b = datetime.fromisoformat(i['backup']); visto = datetime.fromisoformat(i['visto'])
            except ValueError:
                continue
            if (t - visto).total_seconds() < 3600 and (t - b).total_seconds() > BACKUP_H * 3600:
                põe(f'{k}:backup:{pasta}', 'aviso', f"Backup atrasado na {v['nome']}", f'Último backup concluído de {pasta}: {hora(b)}.')
    for p in portais:
        a = p['alvo']
        if (t - p['verificado_em']).total_seconds() > 600:
            gelo.append(f'{a}:'); continue
        if a in fora_vps: gelo.append(f'{a}:'); continue   # faz parte do aviso da VPS; se já estava aberto, não vira "resolvido"
        if p['falhas'] >= FALHAS:
            if a in segura: gelo.append(f'{a}:')
            else: põe(f'{a}:fora', 'critico', f"{p['nome']} fora do ar", f"{p['dominio']}: {p['motivo']}.")
        elif p['falhas']: gelo.append(f'{a}:fora')
        if p['lentas'] >= LENTAS: põe(f'{a}:lento', 'aviso', f"{p['nome']} está lento", f"{p['dominio']} levou {p['ms'] / 1000:.0f} segundos para abrir, em {p['lentas']} testes seguidos.")
        if p['cert_ate'] and (p['cert_ate'] - t).days < CERT_AVISO:
            põe(f'{a}:cert', 'critico' if (p['cert_ate'] - t).days < CERT_CRITICO else 'aviso', f"Certificado de {p['dominio']} perto de vencer", f"Vale até {hora(p['cert_ate'])}. A renovação automática deveria ter acontecido.")
    if confia:
        fora_nos = {n for v in vps_todas() if f"vps:{v['chave']}:fora" in P for n in v['nos']}
        for n in db.todos(db.PLATAFORMA, 'SELECT id, nome, ultimo_contato FROM nos WHERE ativo AND ultimo_contato IS NOT NULL'):
            if n['id'] in fora_nos: gelo.append(f"no:{n['id']}:"); continue
            if (t - n['ultimo_contato']).total_seconds() > NO_CALADO:
                põe(f"no:{n['id']}:calado", 'aviso', f"Nó {n['nome']} sem contato", f"Última comunicação com a Gestão em {hora(n['ultimo_contato'])}. O serviço de tarefas dele pode ter parado.")
    else:
        gelo.append('no:')
    return P, gelo


def hora(d):
    return d.astimezone().strftime('%d/%m/%Y às %H:%M')


# ---------- incidentes ----------
_BONS = {}   # chave → ciclos seguidos sem o problema

def sincronizar(P, gelo, t):
    """Abre os problemas novos, atualiza os abertos e fecha os que passaram VOLTAS ciclos sem aparecer."""
    abertos = {i['chave']: i for i in db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_incidentes WHERE fim IS NULL')}
    for k, p in P.items():
        _BONS.pop(k, None)
        i = abertos.get(k)
        if not i:
            db.exe(db.PLATAFORMA, 'INSERT INTO monitor_incidentes (chave, nivel, titulo, detalhe, inicio) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING', (k, p['nivel'], p['titulo'], p['detalhe'], t))
        elif (i['nivel'], i['titulo'], i['detalhe']) != (p['nivel'], p['titulo'], p['detalhe']):
            piorou = i['nivel'] == 'aviso' and p['nivel'] == 'critico'   # passou de aviso a crítico: avisa de novo
            db.exe(db.PLATAFORMA, 'UPDATE monitor_incidentes SET nivel=%s, titulo=%s, detalhe=%s' + (", avisado_em=NULL, sem_aviso=''" if piorou else '') + ' WHERE id=%s', (p['nivel'], p['titulo'], p['detalhe'], i['id']))
    for k, i in abertos.items():
        if k in P or any(k.startswith(g) for g in gelo):
            _BONS.pop(k, None)
            continue
        n, desde = _BONS.get(k, (0, t)); _BONS[k] = (n + 1, desde)
        if n + 1 >= VOLTAS:
            db.exe(db.PLATAFORMA, 'UPDATE monitor_incidentes SET fim=%s WHERE id=%s', (desde, i['id'])); _BONS.pop(k, None)


def duracao(seg):
    m = max(1, round(seg / 60)); h, m = divmod(m, 60); d, h = divmod(h, 24)
    return ' e '.join(x for x in (f'{d} dia{"s" if d > 1 else ""}' if d else '', f'{h} h' if h else '', f'{m} min' if m and not d else '') if x)


def avisar(t):
    """Um e-mail por ciclo, juntando o que é novo, o que voltou e os lembretes. Devolve o que aconteceu (para o log)."""
    if not conf()['avisos']:
        db.exe(db.PLATAFORMA, "UPDATE monitor_incidentes SET sem_aviso='avisos desligados' WHERE avisado_em IS NULL AND sem_aviso=''")
        return ''
    env = estado('envios')
    if env.get('tentar_depois', 0) > t.timestamp():
        return ''
    novos = db.todos(db.PLATAFORMA, "SELECT * FROM monitor_incidentes WHERE avisado_em IS NULL AND sem_aviso='' ORDER BY nivel DESC, id")
    for i in list(novos):
        n = db.um(db.PLATAFORMA, 'SELECT count(*) n FROM monitor_incidentes WHERE chave=%s AND avisado_em > %s', (i['chave'], t - timedelta(hours=REPETE_H)))['n']
        if n >= REPETE_MAX:
            db.exe(db.PLATAFORMA, "UPDATE monitor_incidentes SET sem_aviso='instável: já avisado várias vezes' WHERE id=%s", (i['id'],)); novos.remove(i)
        elif n == REPETE_MAX - 1:
            i['detalhe'] += f' Este problema está indo e voltando: os próximos avisos dele ficam suspensos por algumas horas (acompanhe em Monitoramento).'
    voltas = db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_incidentes WHERE fim IS NOT NULL AND fim > inicio AND avisado_em IS NOT NULL AND volta_em IS NULL ORDER BY id')
    lemb = [i for i in db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_incidentes WHERE fim IS NULL AND avisado_em IS NOT NULL ORDER BY id')
            if (t - (i['lembrado_em'] or i['avisado_em'])).total_seconds() >= LEMBRETE[i['nivel']]]
    if not (novos or voltas or lemb):
        return ''
    dia = str(config.hoje()); qtd = env.get('qtd', 0) if env.get('dia') == dia else 0
    if qtd >= TETO_DIA:
        return 'teto diário de e-mails atingido'
    assunto, texto, html = montar_email(novos, voltas, lemb, t)
    ok, erro = mandar(assunto, texto, html)
    if not ok:   # SMTP fora: tenta de novo em 5 minutos; nada é dado como avisado
        estado_set('envios', dict(env, dia=dia, qtd=qtd, tentar_depois=t.timestamp() + 300, erro=erro[:200], erro_em=hora(t)))
        return f'e-mail não enviado: {erro}'
    for i in novos: db.exe(db.PLATAFORMA, 'UPDATE monitor_incidentes SET avisado_em=%s WHERE id=%s', (t, i['id']))
    for i in voltas: db.exe(db.PLATAFORMA, 'UPDATE monitor_incidentes SET volta_em=%s WHERE id=%s', (t, i['id']))
    for i in lemb: db.exe(db.PLATAFORMA, 'UPDATE monitor_incidentes SET lembrado_em=%s WHERE id=%s', (t, i['id']))
    estado_set('envios', {'dia': dia, 'qtd': qtd + 1, 'ultimo': hora(t), 'para': ok, 'erro': erro[:200], 'erro_em': hora(t) if erro else ''})
    return f'e-mail para {ok} pessoa(s): {len(novos)} novo(s), {len(voltas)} volta(s), {len(lemb)} lembrete(s)'


def mandar(assunto, texto, html=None):
    """Um e-mail separado para cada usuário ativo. Devolve (quantos saíram, último erro)."""
    from . import email_saida as EM
    ok, erro = 0, ''
    for para in destinatarios():
        try:
            EM.enviar(para, assunto, texto, html); ok += 1
        except Exception as e:   # EM já devolve mensagens sem segredo
            erro = str(e) if isinstance(e, (RuntimeError, EM.NaoConfigurado)) else type(e).__name__
    return ok, erro or ('' if ok else 'nenhum usuário ativo com e-mail')


def montar_email(novos, voltas, lemb, t):
    from html import escape as E
    url = f'https://{config.DOMINIO_GESTAO}/monitoramento'
    def linha_volta(i): return f"Durou {duracao((i['fim'] - i['inicio']).total_seconds())}: de {hora(i['inicio'])} a {hora(i['fim'])}."
    blocos = [('Problema novo' if len(novos) == 1 else 'Problemas novos', '#B3261E', [(i['titulo'], f"{i['detalhe']} {'Em' if i['fim'] else 'Desde'} {hora(i['inicio'])}.") for i in novos]),
              ('Resolvido', '#0F5132', [(i['titulo'], linha_volta(i)) for i in voltas]),
              ('Continua com problema', '#7A4B00', [(i['titulo'], f"{i['detalhe']} Há {duracao((t - i['inicio']).total_seconds())}.") for i in lemb])]
    l, rot = (novos, '') if novos else (voltas, 'Resolvido: ') if voltas else (lemb, 'Lembrete: ')
    assunto = f"[Portais] {rot}{l[0]['titulo']}" + (f' e mais {len(l) - 1}' if len(l) > 1 else '')
    texto = '\n\n'.join(f'{n.upper()}\n' + '\n'.join(f'- {a}. {b}' for a, b in it) for n, _, it in blocos if it) + f'\n\nSituação atual e histórico: {url}\n\nVocê recebe este aviso porque é usuário do console da Gestão.'
    html = '<div style="font-family:Arial,sans-serif;max-width:620px;color:#1B1E30">' + ''.join(
        f'<h2 style="font-size:17px;color:{cor};margin:22px 0 8px">{n}</h2>' + ''.join(f'<p style="margin:0 0 12px;font-size:15px;line-height:1.45"><strong>{E(a)}</strong><br>{E(b)}</p>' for a, b in it) for n, cor, it in blocos if it) + \
        f'<p style="margin:24px 0"><a href="{url}" style="background:#1B1E30;color:#fff;padding:11px 18px;border-radius:8px;text-decoration:none">Abrir o Monitoramento</a></p><p style="font-size:12px;color:#5A5F73">Você recebe este aviso porque é usuário do console da Gestão.</p></div>'
    return assunto[:180].replace('\n', ' '), texto, html


# ---------- vigia externo ----------
def sinal():
    """Avisa o Healthchecks.io que a gestão está viva. A URL nunca vai para log nem mensagem."""
    import httpx
    try:
        url = _url_vigia()
        if not url:
            return
        r = httpx.get(url, timeout=10, headers={'User-Agent': AGENTE})
        txt = 'ok' if r.status_code == 200 and 'not found' not in r.text.lower() else 'a URL não foi reconhecida pelo Healthchecks.io'
    except Exception as e:
        txt = f'sem resposta ({type(e).__name__})'
    v = estado('vigia')
    estado_set('vigia', {'resultado': txt, 'em': hora(agora()), 'ok_em': hora(agora()) if txt == 'ok' else v.get('ok_em', '')})


# ---------- ciclo ----------
def ciclo(inicio=None):
    t = agora()
    com_net = testar_todos(t)
    ler_host()
    P, gelo = avaliar(t, inicio)
    if not com_net:
        gelo += ['orgao:', 'console:', 'no:'] + [f"vps:{v['chave']}:" for v in vps_todas() if not v['gestao']]
        P = {k: p for k, p in P.items() if not any(k.startswith(g) for g in gelo)}
    sincronizar(P, gelo, t)
    r = avisar(t)
    estado_set('ciclo', {'em': t.isoformat(), 'internet': com_net, 'segundos': round((agora() - t).total_seconds(), 1)})
    return r


def faxina():
    db.exe(db.PLATAFORMA, "DELETE FROM monitor_medidas WHERE em < now() - interval '30 days'")
    db.exe(db.PLATAFORMA, "DELETE FROM monitor_dias WHERE dia < current_date - 400")
    db.exe(db.PLATAFORMA, "DELETE FROM monitor_incidentes WHERE fim < now() - interval '400 days'")


def main():
    if config.PAPEL == 'no':
        print('o monitoramento roda só na gestão', flush=True); return
    inicio, dia = agora(), None
    print('monitor iniciado', flush=True)
    while True:
        t0 = time.monotonic()
        try:
            r = ciclo(inicio)
            if r:
                print(f'{datetime.now():%Y-%m-%d %H:%M:%S} {r}', flush=True)
            if dia != config.hoje():
                faxina(); dia = config.hoje()
            sinal()   # só depois de um ciclo inteiro: monitor travado ou banco fora do ar também disparam o vigia
        except Exception:
            traceback.print_exc()
        time.sleep(max(5, PASSO - (time.monotonic() - t0)))


# ---------- tela ----------
def painel():
    """Tudo o que a página Monitoramento mostra."""
    t = agora(); portais = db.todos(db.PLATAFORMA, "SELECT * FROM monitor_portais ORDER BY alvo='console', nome")
    h = config.hoje()
    dias = {}
    for d in db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_dias WHERE dia > %s', (h - timedelta(days=30),)):
        dias.setdefault(d['alvo'], {})[d['dia']] = d
    def disp(a, n):
        l = [d for k, d in dias.get(a, {}).items() if k > h - timedelta(days=n)]; tot = sum(d['total'] for d in l)
        return f"{100 * (1 - sum(d['falhas'] for d in l) / tot):.2f}%".replace('.', ',') if tot else '—'
    for p in portais:
        p.update(hoje=disp(p['alvo'], 1), d7=disp(p['alvo'], 7), d30=disp(p['alvo'], 30), sit='fora' if p['falhas'] >= FALHAS else 'conferindo' if p['falhas'] else 'ok')
    vps = vps_todas()
    for v in vps:
        v['idade'] = (t - v['em']).total_seconds(); v['mudo'] = v['idade'] > VPS_SEM_SINAL
        v['portais'] = [p['dominio'] for p in portais if p['alvo'] != 'console' and p['no_id'] in v['nos']]
        v['max'] = db.um(db.PLATAFORMA, "SELECT max(mem_pct) mem, max(disco_pct) disco FROM monitor_medidas WHERE vps=%s AND em > now() - interval '7 days'", (v['chave'],))
        v['boot'] = datetime.fromtimestamp(v['ultima']['boot'], timezone.utc)
    com = {n for v in vps for n in v['nos']}
    sem_medidor = [n['nome'] for n in db.todos(db.PLATAFORMA, 'SELECT id, nome FROM nos WHERE ativo AND ultimo_contato IS NOT NULL ORDER BY nome') if n['id'] not in com]
    c = estado('ciclo'); em = datetime.fromisoformat(c['em']) if c.get('em') else None
    hist = db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_incidentes WHERE fim IS NOT NULL ORDER BY inicio DESC LIMIT 30')
    for i in hist:
        i['dur'] = duracao((i['fim'] - i['inicio']).total_seconds()) if i['fim'] > i['inicio'] else '—'
    return dict(portais=portais, vps=vps, sem_medidor=sem_medidor, abertos=db.todos(db.PLATAFORMA, 'SELECT * FROM monitor_incidentes WHERE fim IS NULL ORDER BY nivel DESC, inicio'), hist=hist,
                ciclo_em=em, parado=not em or (t - em).total_seconds() > 300, sem_net=c.get('internet') is False, cf=conf(), vigia=estado('vigia'), envios=estado('envios'), para=destinatarios(), FALHAS=FALHAS)


if __name__ == '__main__':   # python -m app.monitor [uma-vez]
    if sys.argv[1:2] == ['uma-vez']:
        print(ciclo() or 'ciclo concluído, nada a avisar'); db.fechar()
    else:
        main()
