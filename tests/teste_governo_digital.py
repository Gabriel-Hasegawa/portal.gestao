# LGPD e governo digital (09/12/2026, PNTP 15.1 e 15.5). Dados FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, config, pntp_auto as PA, governo_digital as GD
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
O = orgaos.por_slug('pm-bora'); B = O['banco']
ant, ant2, idt = db.cfg(B, GD.CHAVE, None), db.cfg(B, GD.CHAVE_ANTIGA, None), db.cfg(B, 'identidade', {})
db.set_cfg(B, GD.CHAVE, {}); db.set_cfg(B, GD.CHAVE_ANTIGA, {})
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE '%%(exemplo gd)%%'")
g = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, ementa, origem) VALUES ('Decreto','9891',2024,'Regulamenta a Lei Federal nº 14.129/2021, Governo Digital (exemplo gd)','cadastro') RETURNING id")['id']
l = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, ementa, origem) VALUES ('Decreto','9784',2023,'Regulamenta a Lei Federal nº 13.709/2018, LGPD (exemplo gd)','cadastro') RETURNING id")['id']
a = TestClient(app, base_url='http://pmbora.localhost'); entrar(a, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')
r = PA.medir(dict(O), config.hoje())['15.5']
checa(r.get('itens') and not any(r['itens'].values()) and '/admin/lgpd' in r['link'], f'sem norma: 15.5 pendente ({r})')
t = a.get('/admin/lgpd').text
checa('href="/admin/lgpd"' in t and 'Governo Digital' in t and 'name="ato_governo_digital"' in t and f'value="{g}"' in t and f'value="{l}"' in t and 'data-ato-busca' not in t,
      'área própria no menu, com lista dos atos que citam cada lei (sem a busca genérica)')
checa(a.get('/admin/governo-digital', follow_redirects=False).status_code == 303, 'endereço antigo leva à área nova')
a.post('/admin/lgpd', data={'csrf': tok(a, '/admin/lgpd'), 'ato_governo_digital': str(g), 'num_lgpd': 'Decreto 9784/2023', 'encarregado': 'Encarregado de exemplo', 'encarregado_email': 'enc@exemplo.test'})
e = GD.escolhidas(B)
checa(e.get('governo_digital', {}).get('id') == g and e.get('lgpd', {}).get('id') == l and 'assinatura' not in e, f'normas vinculadas pela lista e pelo número ({list(e)})')
checa((db.cfg(B, 'identidade', {}) or {}).get('encarregado') == 'Encarregado de exemplo', 'encarregado salvo em Dados do órgão')
r = PA.medir(dict(O), config.hoje())['15.5']
checa(r.get('itens') and all(r['itens'].values()) and r['link'] == f'/legislacao/{g}', f'vinculado: 15.5 atendido ({r})')
p = pub.get('/privacidade').text
checa('id="normas"' in p and f'href="/legislacao/{g}"' in p and f'href="/legislacao/{l}"' in p and 'Encarregado de exemplo' in p, 'Política de privacidade mostra as normas e o encarregado')
s = pub.get('/servicos')
checa(s.status_code != 200 or f'href="/legislacao/{g}"' in s.text, 'Carta de Serviços mostra a norma do Governo Digital')
r = a.post('/admin/lgpd', data={'csrf': tok(a, '/admin/lgpd'), 'num_assinatura': 'Decreto 1/1900'}, follow_redirects=True)
checa('Não salvo' in r.text, 'ato inexistente recusado')
a.post('/admin/lgpd', data={'csrf': tok(a, '/admin/lgpd'), 'encarregado': 'Encarregado de exemplo', 'encarregado_email': 'enc@exemplo.test'})
checa(not GD.escolhidas(B), 'tirar os vínculos')
db.exe(B, 'DELETE FROM legislacao WHERE id IN (%s,%s)', (g, l))
db.set_cfg(B, GD.CHAVE, ant); db.set_cfg(B, GD.CHAVE_ANTIGA, ant2); db.set_cfg(B, 'identidade', idt)
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
