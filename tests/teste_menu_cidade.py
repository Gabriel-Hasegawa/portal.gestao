# Menu "Conheça <cidade>" (02/12/2026): o rótulo acompanha o nome curto da Identidade, em vez de ficar fixo no nome da época.
# Só contra banco de TESTE recém-provisionado:  PYTHONPATH=. python tests/teste_menu_cidade.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, menus as MN
from app.web import limpar_cache

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
def nav():
    limpar_cache()
    return pm.get('/').text

# provisionado pelo código novo: o item guarda "{cidade}" e a marca de conversão está feita
m = db.um(B, "SELECT rotulo FROM menus WHERE destino='/conheca'")
checa(m and m['rotulo'] == 'Conheça {cidade}', f'item guarda "Conheça {{cidade}}" (está {m and m["rotulo"]!r})')
ident = db.cfg(B, 'identidade', {})
checa(f">Conheça {ident.get('nome_curto')}<" in nav(), 'portal mostra "Conheça" + nome curto da Identidade')

# trocar o nome curto muda o menu na hora
db.set_cfg(B, 'identidade', dict(ident, nome_curto='Alfa'))
t = nav()
checa('>Conheça Alfa<' in t and '{cidade}' not in t, 'novo nome curto aparece no menu, sem "{cidade}" cru')

# órgão com o rótulo antigo gravado (como antes de 02/12/2026): a conversão roda uma vez
db.exe(B, "UPDATE menus SET rotulo='Conheça Borá' WHERE destino='/conheca'")
db.exe(B, "DELETE FROM config WHERE chave='menu_conheca_cidade'")
MN.semear(B, 'executivo')
checa(db.um(B, "SELECT rotulo FROM menus WHERE destino='/conheca'")['rotulo'] == 'Conheça {cidade}', 'rótulo antigo "Conheça Borá" convertido')
checa('>Conheça Alfa<' in nav(), 'depois da conversão o menu segue a Identidade')

# rótulo editado depois pelo órgão é respeitado (a conversão não roda de novo)
db.exe(B, "UPDATE menus SET rotulo='Conheça nossa terra' WHERE destino='/conheca'")
MN.semear(B, 'executivo')
checa(db.um(B, "SELECT rotulo FROM menus WHERE destino='/conheca'")['rotulo'] == 'Conheça nossa terra', 'rótulo editado pelo órgão não é trocado de novo')
checa('>Conheça nossa terra<' in nav(), 'rótulo editado aparece')

# sem nome curto: "a cidade"
db.exe(B, "UPDATE menus SET rotulo='Conheça {cidade}' WHERE destino='/conheca'")
db.set_cfg(B, 'identidade', dict(ident, nome_curto=''))
checa('>Conheça a cidade<' in nav(), 'sem nome curto: "Conheça a cidade"')
db.set_cfg(B, 'identidade', ident)

if erros:
    print('ERROS:', len(erros)); [print(e) for e in erros]; sys.exit(1)
print('menu Conheça <cidade>: tudo ok')
