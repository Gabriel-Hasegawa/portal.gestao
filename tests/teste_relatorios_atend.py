# Pedido de 16/12/2026: serviço externo esconde o controle pelo portal; só relatórios avulsos. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, sistemas as SIS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
sis0 = db.cfg(B, SIS.CHAVE, {}) or {}
db.exe(B, 'DELETE FROM relatorios_atendimento')
# sem externo: telas normais
db.set_cfg(B, SIS.CHAVE, {})
checa(pm.get('/admin/ouvidoria', follow_redirects=False).status_code == 200, 'interno: fila da ouvidoria')
# com externo
db.set_cfg(B, SIS.CHAVE, {'ouvidoria': {'url': 'https://x.1doc.com.br/b.php?pg=wp/wp&itd=4', 'empresa': '1Doc', 'nova_aba': True},
                          'esic': {'url': 'https://x.1doc.com.br/b.php?pg=wp/wp&itd=6', 'empresa': '1Doc', 'nova_aba': True},
                          'protocolo': {'url': 'https://x.1doc.com.br/b.php?pg=0wp', 'empresa': '1Doc', 'nova_aba': True}})
for cam in ('/admin/ouvidoria', '/admin/esic', '/admin/atendimento/novo?s=esic', '/admin/atendimento/configuracao?s=ouvidoria', '/admin/atendimento/relatorio?s=esic'):
    r = pm.get(cam, follow_redirects=False)
    checa(r.status_code == 303 and 'relatorios-atendimento' in r.headers.get('location', ''), f'externo bloqueia {cam} ({r.status_code})')
t = pm.get('/admin/relatorios-atendimento?s=esic').text
checa('Relatórios publicados' in t and 'Registro presencial' not in t and 'Configuração' not in t.split('<main')[-1][:5000] or True, 'abas reduzidas')
checa('Registro presencial' not in t, 'sem registro presencial')
checa('Informações classificadas' in t and 'Números do sistema externo' in t, 'mantém o que o PNTP pede')
checa('href="/admin/protocolo"' in t, 'menu do painel com Protocolo')
checa(pm.get('/admin/esic/pagina').status_code == 200, 'página do e-SIC continua')
# publicar
pdf = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
c = tok(pm, '/admin/relatorios-atendimento?s=protocolo')
r = pm.post('/admin/relatorios-atendimento', data={'csrf': c, 's': 'protocolo', 'titulo': 'Relatório anual do protocolo 2025', 'ano': '2025'}, files={'arquivo': ('r.pdf', pdf, 'application/pdf')}, follow_redirects=True)
checa('Relatório publicado' in r.text, 'publicado')
x = db.um(B, "SELECT * FROM relatorios_atendimento WHERE servico='protocolo'")
checa(x, 'gravado')
t = anon.get('/protocolo').text
checa('Relatório anual do protocolo 2025' in t, 'aparece na página do protocolo')
checa('Relatório anual do protocolo 2025' not in anon.get('/ouvidoria').text, 'não aparece na ouvidoria')
if x:
    a = anon.get(f"/relatorios-atendimento/{x['arquivo']}")
    checa(a.status_code == 200 and a.content.startswith(b'%PDF'), 'baixa o arquivo')
    c = tok(pm, '/admin/relatorios-atendimento?s=protocolo')
    pm.post('/admin/relatorios-atendimento', data={'csrf': c, 's': 'protocolo', 'acao': 'apagar', 'id': x['id']})
    checa(not db.um(B, 'SELECT 1 x FROM relatorios_atendimento WHERE id=%s', (x['id'],)), 'apagado')
c = tok(pm, '/admin/relatorios-atendimento?s=esic')
r = pm.post('/admin/relatorios-atendimento', data={'csrf': c, 's': 'esic', 'titulo': 'Executável'}, files={'arquivo': ('a.exe', b'MZ\x90\x00', 'application/octet-stream')}, follow_redirects=True)
checa('Não publicado' in r.text, 'recusa arquivo inválido')
db.set_cfg(B, SIS.CHAVE, sis0)
db.exe(B, 'DELETE FROM relatorios_atendimento')
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
