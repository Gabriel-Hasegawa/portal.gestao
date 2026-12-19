# 19/12/2026: monitoramento dos portais e das VPS. Só contra banco de TESTE; nenhum acesso à internet nem e-mail de verdade.
import os, sys, re, json, ssl, socket, time
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from cryptography.fernet import Fernet
os.environ.setdefault('CHAVE_CREDENCIAIS', Fernet.generate_key().decode())
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, monitor as M, licenca, config, email_saida as EM, ativacao as AT
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []; feitos = 0
def checa(c, n):
    global feitos; feitos += 1
    if not c: erros.append(n)
P = db.PLATAFORMA
CAIXA = []; SMTP = {'cai': False}
def enviar(para, assunto, texto, html=None, nome=None):
    if SMTP['cai']: raise RuntimeError('sem conexão com o servidor SMTP (OSError)')
    CAIXA.append((para, assunto, texto, html))
EM.enviar = enviar
db.exe(P, "INSERT INTO gestores (nome, email, senha_hash, ativo) VALUES ('Dois','dois@x.example','x',TRUE),('Inativo','fora@x.example','x',FALSE)")
licenca.criar_no('NoA'); licenca.criar_no('NoB')
A, B = (db.um(P, 'SELECT * FROM nos WHERE nome=%s', (n,)) for n in ('NoA', 'NoB'))
os_ = db.todos(P, 'SELECT * FROM orgaos ORDER BY id'); o1, o2 = os_[0], os_[1]
db.exe(P, 'UPDATE orgaos SET vhost_ativo=TRUE, no_id=NULL'); db.exe(P, 'UPDATE orgaos SET no_id=%s WHERE id=%s', (A['id'], o1['id'])); db.exe(P, 'UPDATE orgaos SET no_id=%s WHERE id=%s', (B['id'], o2['id']))
db.exe(P, 'DELETE FROM ativacoes')
db.exe(P, 'UPDATE nos SET ultimo_contato=now()')
a1, a2 = f"orgao:{o1['id']}", f"orgao:{o2['id']}"
def medida(vps='a' * 16, pasta='portal_web-noa', mem=50, disco=40, boot=1000, conts=None, carga=0.1, **k):
    return dict({'v': 1, 'vps': vps, 'host': 'srv', 'ip': '10.0.0.9', 'pasta': pasta, 'em': int(time.time()), 'boot': boot, 'nucleos': 1, 'cpu_pct': 3.5, 'carga': [0.1, carga, 0.1], 'mem_total_mb': 4000, 'mem_livre_mb': 4000 * (100 - mem) / 100,
                 'swap_total_mb': 0, 'swap_livre_mb': 0, 'disco_total_mb': 1000, 'disco_usado_mb': disco * 10, 'disco_livre_mb': 1000 - disco * 10, 'inodes_pct': 3, 'backup_em': datetime.now(timezone.utc).isoformat(), 'docker': True,
                 'containers': conts or [cont()]}, **k)
def cont(nome='portal_web-noa-app-1', estado='running', saude='healthy', rein=0, mem=40): return {'nome': nome, 'estado': estado, 'saude': saude, 'reinicios': rein, 'limite_mb': 384, 'mem_pct': mem, 'cpu_pct': 1}
NET = {}   # domínio → resultado do endereço público; ('ip', dominio) → direto
OKR = {'ok': True, 'tipo': '', 'motivo': '', 'http': 200, 'ms': 200}
CON = {'ok': False, 'tipo': 'conexao', 'motivo': 'sem conexão com a VPS', 'http': None, 'ms': None}
E500 = {'ok': False, 'tipo': 'http', 'motivo': 'o portal respondeu com erro 500', 'http': 500, 'ms': 90}
_buscar = M.buscar
M.buscar = lambda d, ip='', caminho='/': dict(NET.get(('ip', d) if ip else d, OKR))
M.validade_cert = lambda d, ip='': T['t'] + timedelta(days=CERT.get(d, 60)); CERT = {}
M.ips = lambda d: {'104.16.0.1'} if d == o1['dominio'] else {'10.0.0.9'}; AT.ip_do_no = lambda i: '10.0.0.9'
REDE = {'ok': True}; M.internet_ok = lambda: REDE['ok']
T = {'t': datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)}; M.agora = lambda: T['t']
def passo(med=True, n=1, **k):
    """n ciclos de 1 minuto; med: os nós seguem mandando medida."""
    r = ''
    for _ in range(n):
        T['t'] += timedelta(minutes=1); db.exe(P, 'UPDATE nos SET ultimo_contato=%s', (T['t'],))
        if med:
            kw = dict(dict(backup_em=T['t'].isoformat()), **k)
            M.registrar_medida(medida(**kw), A['id'], T['t'])
            M.registrar_medida(medida(**dict(kw, pasta='portal_web-nob')), B['id'], T['t'] + timedelta(seconds=10))
        r = M.ciclo() or r
    return r
def abertos(): return {i['chave'] for i in db.todos(P, 'SELECT chave FROM monitor_incidentes WHERE fim IS NULL')}
def zera(): CAIXA.clear()
V = 'vps:' + 'a' * 16
# ---- calmaria
passo(n=8); checa(not abertos() and not CAIXA, f'tudo certo: nenhum aviso {abertos()}')
checa(len(M.vps_todas()) == 1 and M.vps_todas()[0]['nos'] == {A['id'], B['id']}, 'dois nós na mesma VPS contam como uma')
checa(db.um(P, 'SELECT count(*) n FROM monitor_portais')['n'] == len(os_) + 1, 'todos os portais publicados e o console testados')
# ---- portal cai (só um): 3 falhas seguidas
NET[o1['dominio']] = E500; passo(n=2); checa(not CAIXA, 'duas falhas ainda não avisam')
passo(); checa(abertos() == {f'{a1}:fora'} and len(CAIXA) == 2, f'terceira falha avisa os {len(CAIXA)} usuários ativos {abertos()}')
checa(CAIXA and 'fora do ar' in CAIXA[0][1] and 'erro 500' in CAIXA[0][2] and 'Direto na VPS o portal responde' in CAIXA[0][2], f'aviso explica onde está o problema {CAIXA[:1]}')
checa({c[0] for c in CAIXA} == {db.um(P, 'SELECT email FROM gestores ORDER BY id LIMIT 1')['email'], 'dois@x.example'}, 'usuário inativo não recebe')
zera(); passo(n=30); checa(not CAIXA, 'não repete enquanto continua fora')
T['t'] += timedelta(minutes=325)
passo(n=10); checa(len(CAIXA) == 2 and 'Lembrete' in CAIXA[0][1], f'um lembrete em 6 horas ({len(CAIXA)})')
zera(); NET.clear(); passo(n=2); checa(not CAIXA, 'espera confirmar a volta'); passo(); checa(len(CAIXA) == 2 and 'Resolvido' in CAIXA[0][1] and 'Durou' in CAIXA[0][2], f'aviso de volta {CAIXA[:1]}')
checa(not abertos(), 'incidente fechado')
# ---- falha isolada não fecha nem abre nada
zera(); NET[o1['dominio']] = CON; passo(); NET.clear(); passo(n=5); checa(not CAIXA, 'falha isolada não gera e-mail')
# ---- vai e volta: para de mandar
zera()
for _ in range(5):
    NET[o1['dominio']] = E500; passo(n=3); NET.clear(); passo(n=3)
ini = [c for c in CAIXA if 'Resolvido' not in c[1]]
checa(len(ini) == 6 and 'indo e voltando' in ini[-1][2], f'instável: 3 avisos e silêncio ({len(ini)})')
T['t'] += timedelta(minutes=365); passo(n=5); zera()
# ---- VPS inteira cai: um aviso só, com os dois portais
for d in (o1['dominio'], o2['dominio']): NET[d] = CON; NET[('ip', d)] = CON
passo(med=False, n=8)
checa(abertos() == {f'{V}:fora'}, f'VPS fora: um incidente {abertos()}')
checa(len(CAIXA) == 2 and o1['dominio'] in CAIXA[0][2] and o2['dominio'] in CAIXA[0][2] and '10.0.0.9' in CAIXA[0][1], f'um e-mail por pessoa com os dois portais {[c[1] for c in CAIXA]}')
zera(); NET.clear(); passo(n=4); checa(not abertos() and len(CAIXA) == 2, f'VPS voltou: um aviso {abertos()} {[c[1] for c in CAIXA]}')
# ---- portais mudos, mas a VPS segue medindo (nginx parado): avisa por portal, num e-mail só
zera()
for d in (o1['dominio'], o2['dominio']): NET[d] = CON; NET[('ip', d)] = CON
passo(n=4); checa(abertos() == {f'{a1}:fora', f'{a2}:fora'} and len(CAIXA) == 2 and 'e mais 1' in CAIXA[0][1], f'portais fora com VPS viva {abertos()}')
# ... e aí a VPS cai de vez: os incidentes dos portais não viram "resolvido"
zera(); passo(med=False, n=9); checa(f'{V}:fora' in abertos() and f'{a1}:fora' in abertos() and not any('Resolvido' in c[1] for c in CAIXA), f'sem falso resolvido {abertos()}')
NET.clear(); passo(n=5); zera()
# ---- medidor parado com portais no ar
passo(med=False, n=10); checa(not abertos(), 'medidor parado há 10 min: espera'); passo(med=False, n=8); checa(abertos() == {f'{V}:medidor'}, f'medidor parado avisa {abertos()}')
passo(n=4); checa(not abertos(), 'medidor voltou'); zera()
# ---- console fora do ar: a falta de medida dos nós não vira "VPS fora"
NET[config.DOMINIO_GESTAO] = E500
for d in (o1['dominio'], o2['dominio']): NET[d] = CON; NET[('ip', d)] = CON
passo(med=False, n=12); checa('console:fora' in abertos() and f'{V}:fora' not in abertos(), f'console fora {abertos()}')
NET.clear(); passo(n=8); checa(not abertos(), f'volta geral {abertos()}'); zera()
# ---- gestão sem internet: não culpa ninguém
REDE['ok'] = False
for d in (o1['dominio'], config.DOMINIO_GESTAO): NET[d] = CON
passo(n=6); checa(not abertos() and not CAIXA, 'gestão sem internet: nenhum portal acusado'); REDE['ok'] = True; NET.clear(); passo(n=6)
# ---- limites da VPS
passo(n=4, mem=95); checa(not abertos(), 'pico curto de memória não avisa'); passo(n=1, mem=95); checa(abertos() == {f'{V}:mem'}, 'memória 5 minutos'); passo(n=4); checa(not abertos(), 'memória normalizou')
zera(); passo(n=3, disco=87); checa(f'{V}:disco' in abertos() and len(CAIXA) == 2, 'disco 87%: aviso'); passo(n=3, disco=96)
checa(len(CAIXA) == 4 and db.um(P, "SELECT nivel FROM monitor_incidentes WHERE chave=%s AND fim IS NULL", (f'{V}:disco',))['nivel'] == 'critico', f'disco piorou: avisa de novo ({len(CAIXA)})'); passo(n=4)
passo(n=10, carga=3.5); checa(f'{V}:carga' in abertos(), 'carga alta por 10 minutos'); passo(n=4)
n1 = 'portal_web-noa-app-1'
passo(n=5, conts=[cont(mem=95)]); checa(f'{V}:cmem:{n1}' in abertos(), 'container no limite'); passo(n=4)
passo(n=3, conts=[cont(estado='exited', saude='')]); checa(f'{V}:parado:{n1}' in abertos(), 'container parado'); passo(n=4)
passo(n=3, conts=[cont(saude='unhealthy')]); checa(f'{V}:saude:{n1}' in abertos(), 'container sem resposta'); passo(n=4); checa(not abertos(), 'containers normalizados')
zera(); passo(conts=[cont(rein=2)]); checa(any('caiu e voltou' in c[1] for c in CAIXA), f'reinício do container {[c[1] for c in CAIXA]}'); zera(); passo(n=3, conts=[cont(rein=2)]); checa(not CAIXA, 'reinício avisado uma vez só e sem "resolvido"')
passo(boot=9000, conts=[cont(rein=2)]); checa(len(CAIXA) == 2 and 'foi reiniciada' in CAIXA[0][1], 'VPS reiniciada'); passo(n=2, boot=9003); checa(len(CAIXA) == 2, 'oscilação do horário de início ignorada')
velho = (T['t'] - timedelta(hours=40)).isoformat(); passo(boot=9003, backup_em=velho); checa(f'{V}:backup:portal_web-noa' in abertos(), 'backup atrasado'); passo(n=4, boot=9003)
# ---- lento e certificado
NET[o1['dominio']] = dict(OKR, ms=9000); passo(n=5, boot=9003); checa(f'{a1}:lento' in abertos(), 'portal lento'); NET.clear(); passo(n=4, boot=9003)
CERT[o1['dominio']] = 10; db.exe(P, 'UPDATE monitor_portais SET cert_visto=NULL'); M.testar_todos(T['t']); passo(boot=9003); checa(f'{a1}:cert' in abertos(), 'certificado a vencer')
CERT.clear(); db.exe(P, 'UPDATE monitor_portais SET cert_visto=NULL'); passo(n=4, boot=9003); checa(not abertos(), f'certificado renovado {abertos()}')
# ---- e-mail fora: não perde o aviso
M.estado_set('envios', {}); zera(); SMTP['cai'] = True; NET[o2['dominio']] = E500; passo(n=4, boot=9003); checa(M.estado('envios').get('erro'), 'falha do SMTP registrada'); SMTP['cai'] = False; passo(n=6, boot=9003); checa(len(CAIXA) == 2, f'aviso sai quando o e-mail volta ({len(CAIXA)})')
NET.clear(); passo(n=4, boot=9003)
# ---- teto diário
T['t'] += timedelta(hours=7); passo(n=4, boot=9003); e = M.estado('envios'); M.estado_set('envios', dict(e, dia=str(config.hoje()), qtd=M.TETO_DIA)); zera(); NET[o2['dominio']] = E500; r = passo(n=3, boot=9003); checa(not CAIXA and 'teto' in r, 'teto diário de e-mails'); NET.clear(); M.estado_set('envios', {}); passo(n=4, boot=9003); zera()
# ---- domínio em publicação fica fora do teste
db.exe(P, "INSERT INTO ativacoes (orgao_id, dominio, acao, situacao, pedido_por) VALUES (%s,%s,'ativar','processando','t')", (o1['id'], o1['dominio'])); passo(boot=9003)
checa(not db.um(P, 'SELECT 1 x FROM monitor_portais WHERE alvo=%s', (a1,)), 'em publicação: não testa'); db.exe(P, 'DELETE FROM ativacoes'); passo(boot=9003)
# ---- medidas: só aceita o que conhece
for ruim in ({}, [], medida(vps='x'), medida(mem_total_mb='1'), medida(boot=-1), medida(pasta='../etc'), medida(carga=[1]), dict(medida(), nucleos=True), medida(mem_total_mb=0)):
    try: M.limpar_medida(ruim); checa(False, f'medida ruim aceita {str(ruim)[:60]}')
    except ValueError: checa(True, '')
checa('<' not in json.dumps(M.limpar_medida(medida(host='<script>', conts=[cont(nome='a"<b>')]))), 'texto da medida é limpo')
# ---- API do nó
M.agora = lambda: datetime.now(timezone.utc)
api = TestClient(app, base_url=f'http://{config.DOMINIO_GESTAO}')
tk = licenca.novo_token(A['id']); tk = tk[1] if isinstance(tk, tuple) else tk
h = {'Authorization': f'Bearer {tk}'}
checa(api.post('/api/no/metricas', json=medida()).status_code == 401, 'API sem token recusada')
checa(api.post('/api/no/metricas', json=medida(vps='b' * 16), headers=h).status_code == 200, 'API com token aceita'); checa(db.um(P, 'SELECT instancias FROM monitor_vps WHERE chave=%s', ('b' * 16,))['instancias']['portal_web-noa']['no_id'] == A['id'], 'medida ligada ao nó do token')
checa(api.post('/api/no/metricas', content=b'[]', headers=h).status_code == 400 and api.post('/api/no/metricas', content=b'x' * 70000, headers=h).status_code == 413, 'API recusa lixo e tamanho')
# ---- console
checa(api.get('/monitoramento', follow_redirects=False).status_code in (303, 307), 'página exige login')
g = db.um(P, 'SELECT * FROM gestores ORDER BY id LIMIT 1'); entrar(api, g['email'], 'gestor123', 'senhaforte12345', '')
M.ciclo(); t = api.get('/monitoramento'); checa(t.status_code == 200 and 'tudo funcionando' in t.text and o1['dominio'] in t.text and 'VPS 10.0.0.9' in t.text and 'Não configurado' in t.text, f'página {t.status_code}')
def post(**d): return api.post('/monitoramento', data=dict(d, csrf=tok(api, '/monitoramento')), follow_redirects=True).text
zera(); checa('Teste enviado a 2' in post(acao='teste') and len(CAIXA) == 2, 'e-mail de teste')
checa('Não gravado' in post(acao='vigia', url='https://exemplo.com/x') and 'Não gravado' in post(acao='vigia', url='http://169.254.169.254/'), 'vigia: só hc-ping.com')
SINAIS = []
class R: status_code = 200; text = 'OK'
_get = httpx.get; httpx.get = lambda u, **k: (SINAIS.append(u), R)[1]
URL = 'https://hc-ping.com/12345678-aaaa-bbbb-cccc-1234567890ab'
t = post(acao='vigia', url=URL); checa('recebendo o sinal' in t and SINAIS == [URL], f'vigia salvo e testado {SINAIS}')
tudo = str(db.todos(P, 'SELECT * FROM config_console')) + str(db.todos(P, 'SELECT * FROM log_console')) + str(db.todos(P, 'SELECT * FROM monitor_estado')) + t
checa('12345678-aaaa' not in tudo, 'URL do vigia nunca em claro')
def cai(u, **k): raise httpx.ConnectError('x ' + u)
httpx.get = cai; M.sinal(); checa('12345678' not in str(M.estado('vigia')) and 'sem resposta' in M.estado('vigia')['resultado'], 'falha do sinal sem expor a URL')
post(acao='vigia_tirar'); SINAIS.clear(); httpx.get = lambda u, **k: (SINAIS.append(u), R)[1]; M.sinal(); checa(not SINAIS, 'sem URL, sem sinal'); httpx.get = _get
post(acao='desligar'); zera(); NET[o1['dominio']] = E500
for _ in range(4): M.ciclo()
checa(not CAIXA and f'{a1}:fora' in abertos() and 'Sem e-mail (avisos desligados)' in api.get('/monitoramento').text, 'avisos desligados: só na página'); post(acao='ligar'); M.ciclo(); checa(not CAIXA, 'religar não dispara aviso velho'); NET.clear()
# ---- visita de verdade, contra um servidor HTTPS local (certificado próprio = recusado)
tipo, mot = _buscar('nao-existe.invalid')['tipo'], ''
checa(tipo == 'dns', f'DNS inexistente ({tipo})')
x = M._falha(httpx.ConnectTimeout('')); checa(x[0] == 'conexao', 'tempo esgotado'); checa(M._falha(httpx.ReadTimeout(''))[0] == 'demora', 'demora'); checa(M._falha(httpx.ConnectError('[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed'))[0] == 'cert', 'certificado')
_C = httpx.Client
def simula(st, hd=None, host=None):
    def resp(req): return httpx.Response(st, headers=hd or {}) if not host or req.url.host == host else httpx.Response(301, headers={'location': f'https://{host}/'})
    httpx.Client = lambda **k: _C(transport=httpx.MockTransport(resp), **k)
    try: return _buscar('portal.exemplo.gov.br')
    finally: httpx.Client = _C
checa(simula(200)['ok'] and not simula(500)['ok'] and not simula(404)['ok'], 'status'); checa(simula(503, {'x-robots-tag': 'noindex, nofollow'})['ok'] and not simula(503)['ok'], 'portal em preparação não é queda')
checa('Cloudflare' in simula(522)['motivo'] and simula(403, {'cf-mitigated': 'challenge'})['ok'], 'Cloudflare'); checa(simula(200, host='bariri.sp.gov.br')['tipo'] == 'desvio' and simula(200, host='www.portal.exemplo.gov.br')['ok'], 'endereço levando a outro site')
M.faxina(); checa(M.duracao(59) == '1 min' and M.duracao(3700) == '1 h e 2 min' and M.duracao(90000) == '1 dia e 1 h', 'duração')
print(feitos, 'verificações · ERROS', erros)
