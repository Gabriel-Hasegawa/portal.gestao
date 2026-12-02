# Conheça (02/12/2026): envio de várias fotos de uma vez (arrastar e soltar) e nova página do perfil.
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_conheca_lote.py
import io, os, re, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
def png(cor=(14, 77, 100)):
    from PIL import Image
    b = io.BytesIO(); Image.new('RGB', (64, 36), cor).save(b, 'PNG'); return b.getvalue()
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
checa(entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123').status_code == 200, 'login do administrador')

r = pm.post('/admin/conheca', data={'csrf': tok(pm, '/admin/conheca'), 'acao': 'perfil', 'titulo': 'Praça do lote', 'categoria': 'Lugares', 'classe': 'util', 'publicado': '1',
                                    'descricao': 'Primeiro parágrafo da praça.\nSegundo parágrafo.'}, follow_redirects=True)
pid = int(re.search(r'/admin/conheca\?id=(\d+)', str(r.url)).group(1))
slug = db.um(B, 'SELECT slug FROM perfis WHERE id=%s', (pid,))['slug']
fotos = lambda: db.todos(B, 'SELECT * FROM perfil_fotos WHERE perfil_id=%s ORDER BY id', (pid,))

# formulário novo: área de arrastar e campo múltiplo
t = pm.get(f'/admin/conheca?id={pid}').text
checa('data-lote-fotos' in t and 'data-soltar' in t and re.search(r'<input[^>]*type="file"[^>]*name="arquivo"[^>]*multiple', t), 'formulário com área de arrastar e seleção múltipla')

# sem JavaScript: 12 fotos no mesmo envio (+1 inválida), legenda e crédito valem para todas, a primeira vira capa
arqs = [('arquivo', (f'f{i}.png', png((i * 20, 77, 100)), 'image/png')) for i in range(12)] + [('arquivo', ('ruim.png', b'nao e imagem', 'image/png'))]
r = pm.post('/admin/conheca', data={'csrf': tok(pm, f'/admin/conheca?id={pid}'), 'acao': 'foto', 'id': pid, 'legenda': 'Vista da praça', 'credito': 'Prefeitura', 'alt': 'ignorado no lote'},
            files=arqs, follow_redirects=True)
fs = fotos()
checa(len(fs) == 12, f'12 fotos gravadas de uma vez (gravou {len(fs)})')
checa(all(f['legenda'] == 'Vista da praça' and f['credito'] == 'Prefeitura' and f['alt'] == '' for f in fs), 'legenda/crédito em todas; texto alternativo fica para cada foto')
checa([f['capa'] for f in fs].count(True) == 1 and fs[0]['capa'], 'só a primeira vira capa')
checa('12 foto(s) enviada(s)' in r.text and 'ruim.png' in r.text, 'mensagem conta as enviadas e cita a recusada')

# com JavaScript: uma por requisição, resposta JSON; "capa" na primeira troca a capa
r = pm.post('/admin/conheca', data={'csrf': tok(pm, f'/admin/conheca?id={pid}'), 'acao': 'foto', 'id': pid, 'js': '1', 'capa': '1'}, files={'arquivo': ('nova.png', png((200, 10, 10)), 'image/png')})
j = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
checa(r.status_code == 200 and j.get('ok') == 1 and not j.get('erros'), f'envio JSON de uma foto ({r.status_code} {r.text[:120]})')
fs = fotos()
checa(len(fs) == 13 and fs[-1]['capa'] and sum(f['capa'] for f in fs) == 1, 'nova capa marcada e a antiga desmarcada')
r = pm.post('/admin/conheca', data={'csrf': tok(pm, f'/admin/conheca?id={pid}'), 'acao': 'foto', 'id': pid, 'js': '1'}, files={'arquivo': ('x.png', b'xx', 'image/png')})
checa(r.status_code == 400 and r.json().get('ok') == 0 and r.json().get('erros'), 'arquivo inválido: JSON com erro')
r = pm.post('/admin/conheca', data={'csrf': 'errado', 'acao': 'foto', 'id': pid, 'js': '1'}, files={'arquivo': ('y.png', png(), 'image/png')})
checa(r.status_code == 400 and len(fotos()) == 13, 'CSRF continua exigido no envio por JavaScript')
r = pm.post('/admin/conheca', data={'csrf': tok(pm, f'/admin/conheca?id={pid}'), 'acao': 'foto', 'id': pid}, follow_redirects=True)
checa('Escolha ao menos uma foto' in r.text, 'sem arquivo: pede ao menos uma foto')

# uma foto só, sem JS: texto alternativo é mantido (comportamento antigo)
pm.post('/admin/conheca', data={'csrf': tok(pm, f'/admin/conheca?id={pid}'), 'acao': 'foto', 'id': pid, 'alt': 'Coreto'}, files={'arquivo': ('c.png', png(), 'image/png')})
checa(fotos()[-1]['alt'] == 'Coreto', 'envio de uma foto guarda o texto alternativo')

# painel: fotos em grade
t = pm.get(f'/admin/conheca?id={pid}').text
checa('class="fotos-adm"' in t and t.count('acao" value="foto_editar"') == 14, 'painel lista as 14 fotos em grade')

# página pública nova
p = pm.get(f'/conheca/{slug}').text
checa('perfil9-capa' in p and '<h1>Praça do lote</h1>' in p, 'capa com título sobreposto')
checa('mosaico9' in p and p.count('data-galeria=') == 14, 'galeria em mosaico com todas as fotos')
checa('14 fotos' in p, 'contagem de fotos')
checa('Foto: Prefeitura' in p and 'Vista da pra' in p, 'legenda e crédito vão para a ampliação')
checa('Primeiro parágrafo da praça.' in p, 'texto do perfil')
# perfil sem fotos continua com cabeçalho simples
pm.post('/admin/conheca', data={'csrf': tok(pm, '/admin/conheca'), 'acao': 'perfil', 'titulo': 'Festa sem foto', 'categoria': 'Festas e eventos', 'classe': 'util', 'publicado': '1'})
s2 = db.um(B, "SELECT slug FROM perfis WHERE titulo='Festa sem foto'")['slug']
p2 = pm.get(f'/conheca/{s2}')
checa(p2.status_code == 200 and 'perfil9-sem' in p2.text, 'perfil sem fotos: cabeçalho simples')
checa('Conheça também' in p2.text, 'bloco "Conheça também" com outros perfis')

# ficha lateral e texto em cartão
checa('perfil9-ficha' in p and 'Sobre este perfil' in p and 'perfil9-corpo' in p, 'ficha "Sobre este perfil" ao lado do texto')

# destaques sem limite; a página inicial mostra até 5, sorteados a cada visita quando há mais
db.exe(B, 'UPDATE perfis SET destaque=FALSE')
for k in range(8):
    r = pm.post('/admin/conheca', data={'csrf': tok(pm, '/admin/conheca'), 'acao': 'perfil', 'titulo': f'Destaque lote {k}', 'categoria': 'Lugares', 'classe': 'util', 'publicado': '1', 'destaque': '1'}, follow_redirects=True)
checa(db.um(B, "SELECT count(*) n FROM perfis WHERE destaque")['n'] == 8, '8 perfis em destaque aceitos (sem o limite antigo de 3)')
db.exe(B, "UPDATE blocos SET visivel=TRUE WHERE pagina='home' AND chave='conheca'")
ident = db.cfg(B, 'identidade', {}) or {}
db.set_cfg(B, 'identidade', dict(ident, conheca=dict(ident.get('conheca') or {}, titulo='Conheça a cidade')))
vistos = set()
for _ in range(12):
    h = pm.get('/').text
    m = re.search(r'<ul class="c-mosaico n(\d)">(.*?)</ul>', h, re.S)
    if not m:
        checa(False, 'mosaico do Conheça na página inicial'); break
    checa(m.group(1) == '5', f'mosaico com 5 perfis (veio {m.group(1)})')
    vistos.add(tuple(sorted(re.findall(r'href="/conheca/([^"]+)"', m.group(2)))))
checa(len(vistos) > 1, f'perfis da página inicial mudam entre visitas ({len(vistos)} combinações em 12 visitas)')
db.exe(B, "UPDATE perfis SET destaque=FALSE WHERE titulo NOT IN ('Destaque lote 0','Destaque lote 1','Destaque lote 2','Destaque lote 3')")
m = re.search(r'<ul class="c-mosaico n(\d)">', pm.get('/').text)
checa(m and m.group(1) == '4', 'com 4 destaques, mostra os 4')

if erros:
    print('ERROS:', len(erros)); [print(e) for e in erros]; sys.exit(1)
print('Conheça em lote + perfil novo: tudo ok')
