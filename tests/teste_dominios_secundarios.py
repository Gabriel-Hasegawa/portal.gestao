# Domínios secundários (18/12/2026): cadastro no console, validação, licença, certificado/nginx/Traefik e redirecionamento (301)
# para o domínio principal, inclusive a troca do principal com o antigo virando secundário (no papel "tudo" e no nó, simulado).
# DNS simulado (nenhuma consulta real). Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_dominios_secundarios.py
import os, re, sys, io, json, contextlib
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, ativacao as AT, licenca as L, web, provision
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
VPS = '203.0.113.10'  # IP de documentação (RFC 5737)
DNS = {}
AT.vps_ip = lambda: VPS
AT.resolver = lambda d: DNS.get(d, [])
def roda(*args):
    b = io.StringIO()
    with contextlib.redirect_stdout(b), contextlib.redirect_stderr(io.StringIO()):
        cod = AT.main(list(args))
    return cod, b.getvalue()

con = TestClient(app, base_url='http://gestao.localhost')
entrar(con, 'gestor@gestao.localhost', 'gestor123', 'gestorforte1234', prefixo='')
con.post('/orgaos/novo', data={'csrf': tok(con, '/orgaos/novo'), 'tipo': 'legislativo', 'ibge': '3599923', 'municipio': 'Município dos Secundários', 'uf': 'SP',
                               'dominio': 'cmsec.exemplo.com', 'email_admin': 'admin@cmsec.exemplo.com', 'sistema': 'nenhum'})
o = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE dominio='cmsec.exemplo.com'")
checa(o and o['dominios_secundarios'] == [], 'órgão novo sem secundários')
U = f"/orgao/{o['id']}"
def salvar(dominio, secs, manter=True):
    d = {'csrf': tok(con, U), 'dominio': dominio, 'secundarios': secs}
    if manter:
        d['manter_antigo'] = '1'
    return con.post(f'{U}/dominios', data=d, follow_redirects=True).text
def atual():
    return db.um(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE id=%s', (o['id'],))

# ---------- cadastro e validação ----------
t = con.get(U).text
checa('Domínio principal e secundários' in t and f'action="{U}/dominios"' in t and 'name="secundarios"' in t, 'console mostra o formulário de domínios')
r = salvar('cmsec.exemplo.com', 'https://Antigo.Exemplo.com/x\nwww.outro.exemplo.com, antigo.exemplo.com\n\nwww.antigo.exemplo.com')
checa(atual()['dominios_secundarios'] == ['antigo.exemplo.com', 'www.outro.exemplo.com'] and 'Domínios salvos.' in r,
      'secundários limpos (minúsculas, sem esquema e caminho), sem repetição e sem o www do que já está na lista')
checa(not AT.ultima(o['id']), 'órgão não publicado: salvar não pede publicação')
checa(db.um(db.PLATAFORMA, "SELECT 1 FROM log_console WHERE acao LIKE %s", ('%secundários: antigo.exemplo.com, www.outro.exemplo.com%',)), 'mudança no registro do console')
checa('Nada mudou' in salvar('cmsec.exemplo.com', 'antigo.exemplo.com\nwww.outro.exemplo.com'), 'sem mudança: nada gravado')
antes = atual()['dominios_secundarios']
for secs, msg, nome in (('x;y', 'Domínio secundário inválido', 'formato inválido'),
                        ('www.cmsec.exemplo.com', 'o www do domínio principal já redireciona sozinho', 'www do principal'),
                        ('pmbora.localhost', 'já é domínio de outro órgão', 'principal de outro órgão'),
                        ('www.pmbora.localhost', 'já é domínio de outro órgão', 'www do principal de outro órgão'),
                        ('gestao.localhost', 'console da gestão', 'domínio da gestão'),
                        ('\n'.join(f's{i}.exemplo.com' for i in range(11)), 'No máximo 10', 'mais de 10')):
    r = salvar('cmsec.exemplo.com', secs)
    checa(msg in r and atual()['dominios_secundarios'] == antes, f'recusa: {nome}')
checa('Domínio principal inválido' in salvar('x', '') and atual()['dominio'] == 'cmsec.exemplo.com', 'recusa principal inválido')
# secundário de um órgão não pode ser usado por outro
pm = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
_, _, e = AT.conferir_dominios(pm, pm['dominio'], 'antigo.exemplo.com')
checa(any('já é domínio de outro órgão' in x for x in e), 'secundário de um órgão não serve para outro')
_, _, e = AT.conferir_dominios(pm, 'antigo.exemplo.com', '', manter_antigo=False)
checa(any('já é domínio de outro órgão' in x for x in e), 'secundário de um órgão não vira principal de outro')

# ---------- licença ----------
doc = L.documento(atual())
checa(doc['orgao']['secundarios'] == ['antigo.exemplo.com', 'www.outro.exemplo.com'] and doc['orgao']['dominio'] == 'cmsec.exemplo.com', 'licença leva os secundários')
checa('secundarios' not in L.documento(pm)['orgao'], 'órgão sem secundários: licença como antes')

# ---------- nomes para o certificado ----------
db.exe(db.PLATAFORMA, 'UPDATE orgaos SET vhost_ativo=true WHERE id=%s', (o['id'],))
DNS.update({'cmsec.exemplo.com': [VPS], 'www.cmsec.exemplo.com': [VPS], 'antigo.exemplo.com': ['104.21.1.1', '172.67.1.1'], 'www.antigo.exemplo.com': [VPS],
            'www.outro.exemplo.com': [VPS]})
cod, out = roda('nomes', 'cmsec.exemplo.com')
checa(cod == 0 and out.splitlines() == ['ok www.cmsec.exemplo.com', 'fora antigo.exemplo.com', 'ok www.antigo.exemplo.com', 'ok www.outro.exemplo.com'],
      f'nomes: www, secundários e www deles com o DNS conferido ({out!r})')
checa(roda('nomes', 'x;y') == (0, ''), 'nomes: domínio inválido não lista nada')

# ---------- nginx ----------
def blocos(v):
    return re.findall(r'server \{.*?\n\}', v, re.S)
def bloco_de(v, nome, porta):
    return next((b for b in blocos(v) if f'listen {porta}' in b and re.search(rf'server_name [^;]*(?<![\w.-]){re.escape(nome)}[ ;]', b)), '')
certs = {'cmsec.exemplo.com': {'cmsec.exemplo.com', 'www.cmsec.exemplo.com', 'www.antigo.exemplo.com'}, 'antigo.exemplo.com': {'antigo.exemplo.com', 'www.antigo.exemplo.com'}}
v = AT.vhost(certs=certs)
b443 = bloco_de(v, 'cmsec.exemplo.com', 443)
checa(b443 and 'include ' in b443 and 'return 301' not in b443, 'principal: bloco 443 serve o portal')
r1 = bloco_de(v, 'www.antigo.exemplo.com', 443)
checa(r1 and 'live/cmsec.exemplo.com/fullchain.pem' in r1 and 'return 301 https://cmsec.exemplo.com$request_uri;' in r1 and 'server_name www.cmsec.exemplo.com www.antigo.exemplo.com;' in r1,
      'www e secundário do certificado do principal: 443 com o certificado do principal, 301 para o principal')
r2 = bloco_de(v, 'antigo.exemplo.com', 443)
checa(r2 and 'live/antigo.exemplo.com/fullchain.pem' in r2 and 'return 301 https://cmsec.exemplo.com$request_uri;' in r2,
      'secundário fora do certificado novo segue com o certificado antigo dele (ex.: atrás do proxy)')
r3 = bloco_de(v, 'www.outro.exemplo.com', 80)
checa(r3 and 'acme-challenge' in r3 and 'return 301 https://cmsec.exemplo.com$request_uri;' in r3 and not bloco_de(v, 'www.outro.exemplo.com', 443),
      'secundário sem certificado: só a porta 80 (desafio do Let’s Encrypt e 301 para o principal)')
checa('www.www.' not in v and v.count('{') == v.count('}'), 'sem www duplo; chaves equilibradas')
checa('pmbora.localhost' not in v, 'com --certs, domínio sem certificado guardado fica fora (o nginx -t recusaria)')
checa('www.antigo.exemplo.com' not in AT.vhost(certs=certs, ocupados=['www.antigo.exemplo.com']), 'nome de outro site da VPS fica fora')
checa('cmsec.exemplo.com' not in AT.vhost(certs={}), 'principal sem certificado: fora')
legado = AT.vhost(www=['cmsec.exemplo.com'])
checa(bloco_de(legado, 'www.cmsec.exemplo.com', 443) and bloco_de(legado, 'antigo.exemplo.com', 80) and not bloco_de(legado, 'antigo.exemplo.com', 443),
      'sem --certs (ativador antigo): www como antes e secundários só na porta 80')
cod, v2 = roda('vhost', '--certs', 'cmsec.exemplo.com=cmsec.exemplo.com+www.antigo.exemplo.com,antigo.exemplo.com=antigo.exemplo.com', '--ocupados', 'x_y,www.outro.exemplo.com')
checa(cod == 0 and bloco_de(v2, 'www.antigo.exemplo.com', 443) and bloco_de(v2, 'antigo.exemplo.com', 443) and 'www.outro.exemplo.com' not in v2,
      'comando vhost com --certs e --ocupados (nome inválido em --ocupados é ignorado)')
for ruim in ('x;y=a.com', 'a.com=b.com+c;d', 'a.com=b.com\ninclude /etc/passwd'):
    checa(roda('vhost', '--certs', ruim)[0] == 2, f'--certs inválido recusado: {ruim!r}')
try:
    AT.bloco('a.exemplo.com', extras=[('b.exemplo.com;x', None)]); erros.append('bloco aceitou nome extra inválido')
except ValueError:
    pass

# ---------- Traefik ----------
DNS['antigo.exemplo.com'] = [VPS]
h = json.loads(''.join(l for l in AT.rotas_traefik().splitlines(True) if not l.startswith('#')))['http']
rs = h['routers'].get('portal-orgaos-cmsec-exemplo-com-sec', {})
checa('Host(`antigo.exemplo.com`)' in rs.get('rule', '') and 'Host(`www.outro.exemplo.com`)' in rs.get('rule', '') and rs.get('tls'), 'traefik: rota dos secundários com DNS')
mw = h['middlewares'].get('portal-orgaos-cmsec-exemplo-com-para-principal', {}).get('redirectRegex', {})
m = re.match(mw.get('regex', '^$'), 'https://antigo.exemplo.com/noticias?x=1')
checa(m and mw['replacement'].replace('${1}', m.group(1)) == 'https://cmsec.exemplo.com/noticias?x=1' and mw.get('permanent'), 'traefik: secundário → principal mantendo caminho e consulta')
checa(all(k.startswith('portal-orgaos-') for sec in h.values() for k in sec), 'traefik: tudo com prefixo portal-orgaos-')

# ---------- troca do principal (o antigo vira secundário) ----------
DNS['camara-nova.exemplo.com'] = ['198.51.100.7']
r = salvar('camara-nova.exemplo.com', 'antigo.exemplo.com\nwww.outro.exemplo.com')
checa('ainda não aponta' in r and atual()['dominio'] == 'cmsec.exemplo.com', 'publicado: troca recusada enquanto o DNS do novo principal não aponta')
DNS['camara-nova.exemplo.com'] = [VPS]
r = salvar('camara-nova.exemplo.com', 'antigo.exemplo.com\nwww.outro.exemplo.com')
x = atual()
checa(x['dominio'] == 'camara-nova.exemplo.com' and x['dominios_secundarios'] == ['cmsec.exemplo.com', 'antigo.exemplo.com', 'www.outro.exemplo.com'],
      f"troca: novo principal e o antigo como secundário ({x['dominio']}, {x['dominios_secundarios']})")
a = AT.ultima(o['id'])
checa(a and a['acao'] == 'ativar' and a['dominio'] == 'camara-nova.exemplo.com' and a['situacao'] == 'pendente' and 'Publicação pedida na hora' in r,
      'troca com o órgão publicado: publicação do novo principal pedida na hora')
checa('pedido de publicação em andamento' in salvar('outro-nome.exemplo.com', ''), 'com pedido em andamento, não muda de novo')
checa(roda('validar', str(a['id'])) == (0, 'ok\n'), 'ativador aceita o pedido do novo principal')
t = con.get(U).text
checa('<code>cmsec.exemplo.com</code> → redireciona para <code>camara-nova.exemplo.com</code>' in t, 'console lista os secundários com o destino')

# ---------- redirecionamento no app (garantia além do nginx) ----------
web.limpar_cache()
antigo = TestClient(app, base_url='http://cmsec.exemplo.com')
r = antigo.get('/noticias?x=1', follow_redirects=False)
checa(r.status_code != 301, 'antes de o novo principal estar no ar, o antigo segue atendendo')
AT.concluir(a['id'], 'no_ar', 'No ar')
web.limpar_cache()
r = antigo.get('/noticias?x=1&y=%C3%A1', follow_redirects=False)
checa(r.status_code == 301 and r.headers.get('location') == 'https://camara-nova.exemplo.com/noticias?x=1&y=%C3%A1', f'secundário → 301 para o principal, mesmo caminho e consulta ({r.status_code} {r.headers.get("location")})')
r = antigo.post('/e-sic', data={'a': '1'}, follow_redirects=False)
checa(r.status_code == 308 and r.headers.get('location') == 'https://camara-nova.exemplo.com/e-sic', 'POST no secundário → 308 (mantém o método)')
r = TestClient(app, base_url='http://www.cmsec.exemplo.com').get('/admin/login', follow_redirects=False)
checa(r.status_code == 301 and r.headers.get('location') == 'https://camara-nova.exemplo.com/admin/login', 'www do secundário também redireciona')
r = TestClient(app, base_url='http://camara-nova.exemplo.com').get('/admin/login', follow_redirects=False)
checa(r.status_code != 301, 'principal atende normalmente')
checa(web.orgao_por_dominio('antigo.exemplo.com')['id'] == o['id'], 'secundário leva ao mesmo órgão')

# ---------- endereços gerados: domínio principal ----------
from app import convites
checa(convites.link_painel(atual(), 'abc') == 'https://camara-nova.exemplo.com/admin/primeiro-acesso?t=abc', 'convite: link do painel no principal')
from app import acesso
from types import SimpleNamespace as NS
checa(acesso.retorno(NS(headers={'host': 'camara-nova.exemplo.com'}), NS(pre='/admin')) == 'https://camara-nova.exemplo.com/admin/govbr/retorno',
      'gov.br: retorno no domínio em que o painel abre (o principal, já que o secundário redireciona antes)')

# ---------- nó (simulado): troca do principal na lista de publicados ----------
LOCAL = 'dom_sec_local'
provision.criar_banco(LOCAL)
provision.aplicar(LOCAL, provision.MIG_LOCAL)
pub = L.chave_publica()
pacote = L.emitir(atual())
velho = (db.LOCAL, config.PAPEL, config.LICENCA_CHAVE_PUBLICA)
try:
    db.LOCAL, config.PAPEL, config.LICENCA_CHAVE_PUBLICA = LOCAL, 'no', pub
    L.guardar([pacote], pub)
    db.exe(LOCAL, 'INSERT INTO dominios_publicados (dominio, orgao_id) VALUES (%s,%s), (%s,%s)', ('cmsec.exemplo.com', o['id'], 'vizinho.exemplo.com', 99999))
    db.exe(LOCAL, "INSERT INTO ativacoes (id, orgao_id, dominio, acao) VALUES (90001, %s, 'camara-nova.exemplo.com', 'ativar')", (o['id'],))
    checa(AT.secundarios_de('camara-nova.exemplo.com') == ['cmsec.exemplo.com', 'antigo.exemplo.com', 'www.outro.exemplo.com'], 'nó: secundários vêm da licença')
    checa(AT.dominios(incluir=90001) == ['vizinho.exemplo.com', 'camara-nova.exemplo.com'], f'nó: ao publicar o novo principal, o antigo deixa de ser principal ({AT.dominios(incluir=90001)})')
    vn = AT.vhost(incluir=90001, certs={'camara-nova.exemplo.com': {'camara-nova.exemplo.com', 'www.camara-nova.exemplo.com'},
                                        'cmsec.exemplo.com': {'cmsec.exemplo.com', 'www.cmsec.exemplo.com'}, 'vizinho.exemplo.com': {'vizinho.exemplo.com'}})
    rb = bloco_de(vn, 'cmsec.exemplo.com', 443)
    checa(rb and 'live/cmsec.exemplo.com/' in rb and 'return 301 https://camara-nova.exemplo.com$request_uri;' in rb and 'include' not in rb,
          'nó: domínio antigo redireciona com o certificado que já tinha')
    checa(bloco_de(vn, 'vizinho.exemplo.com', 443) and 'include' in bloco_de(vn, 'vizinho.exemplo.com', 443), 'nó: outro órgão do nó intacto')
    checa('cmsec.exemplo.com' in AT.dominios(), 'nó: antes de concluir, o antigo segue publicado (se o HTTPS falhar, volta como estava)')
    AT.concluir(90001, 'no_ar', 'No ar')
    checa(sorted(r_['dominio'] for r_ in db.todos(LOCAL, 'SELECT dominio FROM dominios_publicados')) == ['camara-nova.exemplo.com', 'vizinho.exemplo.com'],
          'nó: concluído, um principal por órgão na lista de publicados')
finally:
    db.LOCAL, config.PAPEL, config.LICENCA_CHAVE_PUBLICA = velho
    web.limpar_cache()

if erros:
    print('ERROS:', len(erros)); [print(e) for e in erros]; sys.exit(1)
print('domínios secundários: tudo ok')
