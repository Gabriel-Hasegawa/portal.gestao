# Pedido de 07/12/2026: unidade em cadastro simplificado mostra o responsável no card de atendimento do portal,
# sem card próprio do responsável nem espaço de biografia. Nomes FICTÍCIOS. Só contra banco de TESTE.
import os, sys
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
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, "DELETE FROM secretarias WHERE nome LIKE 'Setor Portal Simples%%'")
c = tok(pm, '/admin/estrutura/nova')
pm.post('/admin/estrutura/nova', data={'csrf': c, 'nome': 'Setor Portal Simples', 'tipo': 'setor', 'cadastro': 'simples', 'publicada': '1', 'simples_campos': '1',
        'telefone': '(14) 3333-0000', 'email': 'setor@pmbora.test', 'horario_obs': '', 'resp_nome': 'Pessoa Ficticia Simples',
        'resp_cargo': 'Chefe do setor', 'competencias': 'Cuida das compras.'}, follow_redirects=False)
x = db.um(B, "SELECT * FROM secretarias WHERE nome='Setor Portal Simples'")
checa(x and x['cadastro'] == 'simples', 'cria simplificada')
h = anon.get('/estrutura/' + x['slug']).text
checa('un-resp-simples' in h and 'Pessoa Ficticia Simples' in h and 'Chefe do setor' in h, 'simples: responsável no card de atendimento')
checa('id="h-resp"' not in h, 'simples: sem card do responsável')
checa('Biografia' not in h, 'simples: sem espaço de biografia')
db.exe(B, "UPDATE secretarias SET cadastro='completo' WHERE id=%s", (x['id'],))
h = anon.get('/estrutura/' + x['slug']).text
checa('id="h-resp"' in h and 'Biografia ainda não publicada' in h, 'completo: card do responsável como antes')
checa('un-resp-simples' not in h, 'completo: responsável não duplica no atendimento')
db.exe(B, "DELETE FROM unidade_dirigentes WHERE secretaria_id=%s", (x['id'],))
db.exe(B, "DELETE FROM secretarias WHERE id=%s", (x['id'],))
print('ERROS', erros or 'nenhum')
