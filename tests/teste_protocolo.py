# Pedido de 16/12/2026: Ouvidoria, Acesso à Informação (e-SIC) e Protocolo digital (PNTP 15.3). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, menus, pntp_auto, config, sistemas as SIS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
ident0 = db.cfg(B, 'identidade', {}) or {}; sis0 = db.cfg(B, SIS.CHAVE, {}) or {}
db.exe(B, "DELETE FROM menus WHERE destino='/protocolo'")
db.exe(B, "UPDATE menus SET rotulo='e-SIC' WHERE destino='/e-sic'")
db.set_cfg(B, 'menu_esic_nome', False)
db.exe(B, "UPDATE atalhos SET titulo='Ouvidoria e e-SIC', descricao='Reclame, sugira ou peça informação' WHERE destino='/fale-conosco'")
db.set_cfg(B, 'atalho_protocolo', False)
db.set_cfg(B, SIS.CHAVE, {})
# migração do link que ficou em Dados do órgão
db.set_cfg(B, 'identidade', dict(ident0, protocolo_url='https://bora.1doc.com.br/b.php?pg=0wp'))
menus.semear(B, 'executivo')
checa(SIS.conf(B).get('protocolo', {}).get('url') == 'https://bora.1doc.com.br/b.php?pg=0wp', 'link migrado para Sistemas de terceiros')
checa('protocolo_url' not in (db.cfg(B, 'identidade') or {}), 'campo antigo removido')
checa(db.um(B, "SELECT 1 x FROM atalhos WHERE titulo='Ouvidoria, e-SIC e Protocolo'"), 'card renomeado')
checa(db.um(B, "SELECT 1 x FROM menus WHERE destino='/e-sic' AND rotulo='Acesso à Informação (e-SIC)'"), 'menu e-SIC renomeado')
checa(db.um(B, "SELECT 1 x FROM menus WHERE destino='/protocolo' AND rotulo='Protocolo'"), 'item Protocolo no menu')
t = anon.get('/protocolo').text
checa('<h1>Protocolo digital</h1>' in t and 'href="https://bora.1doc.com.br/b.php?pg=0wp"' in t, 'página /protocolo')
checa('href="/ouvidoria"' in t and 'Acesso à Informação (e-SIC)' in t, 'outros canais no protocolo')
t = anon.get('/fale-conosco').text
checa('href="/protocolo">Protocolo digital' in t and 'Acesso à Informação (e-SIC)' in t, 'fale conosco')
h = anon.get('/').text
checa('Ouvidoria, e-SIC e Protocolo' in h and 'https://bora.1doc.com.br/b.php?pg=0wp' in h, 'card e menu na home (menu leva ao sistema)')
med = pntp_auto.medir(db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"), config.hoje())
checa(med.get('15.3', {}).get('itens', {}).get('disponibilidade'), '15.3 verde')
# sem o sistema: /protocolo volta ao fale conosco e o botão some
db.set_cfg(B, SIS.CHAVE, {})
checa(anon.get('/protocolo', follow_redirects=False).status_code == 302, 'sem sistema: redireciona')
checa('href="/protocolo"' not in anon.get('/fale-conosco').text, 'sem sistema: sem botão')
# pelo painel
c = tok(pm, '/admin/sistemas-terceiros')
pm.post('/admin/sistemas-terceiros', data={'csrf': c, 'url_protocolo': 'https://bora.1doc.com.br/b.php?pg=0wp', 'aba_protocolo': 'nova'})
checa(SIS.tem_protocolo(B), 'salvo pelo painel')
db.set_cfg(B, 'identidade', ident0); db.set_cfg(B, SIS.CHAVE, sis0)
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
