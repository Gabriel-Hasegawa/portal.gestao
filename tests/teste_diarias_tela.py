# Página de diárias (09/12/2026): colunas agrupadas sem rolagem e tabela de valores (PNTP 7.2) antes da relação.
# Dados FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, provision, config
erros = []
def checa(c, n):
    if not c: erros.append(n)
O = orgaos.por_slug('pm-bora'); B = O['banco']
provision.aplicar(B, provision.MIG_ORGAO)
pub = TestClient(app, base_url='http://pmbora.localhost')
A = config.hoje().year
db.exe(B, "DELETE FROM diarias WHERE chave='t-tela-1'")
db.exe(B, "DELETE FROM diarias_tabelas WHERE norma='Lei de exemplo (tela)'")
db.exe(B, "INSERT INTO diarias (chave, fonte, ano, empenho, data, favorecido, cargo, unidade, motivo, valor, destino, finalidade, saida, retorno, quantidade) VALUES ('t-tela-1','fiorilli',%s,'9999/1',%s,'Servidor de exemplo','Motorista','Saúde','Histórico longo de exemplo',150,'Bauru/SP','Levar pacientes',%s,%s,1)",
       (A, config.hoje(), config.hoje(), config.hoje()))
t = pub.get('/transparencia/diarias').text
checa('A tabela de valores das diárias ainda não foi publicada' in t, 'sem tabela: aviso antes da relação')
tid = db.um(B, "INSERT INTO diarias_tabelas (inicio, norma) VALUES ('2000-01-01','Lei de exemplo (tela)') RETURNING id")['id']
db.exe(B, "UPDATE diarias_tabelas SET fim='2000-12-31' WHERE id<>%s AND fim IS NULL", (tid,)) if False else None
db.exe(B, "INSERT INTO diarias_simples (tabela_id, ordem, codigo, descricao, valor1, valor2) VALUES (%s,0,'1','Deslocamento de até 150 km (exemplo)',50,150)", (tid,))
t = pub.get(f'/transparencia/diarias?ano={A}').text
i_val, i_rel = t.find('id="h-vd"'), t.find('<h2>Diárias pagas')
checa(0 < i_val < i_rel, 'tabela de valores antes da relação')
checa('Deslocamento de até 150 km (exemplo)' in t and 'Lei de exemplo (tela)' in t, 'tabela da norma na página de diárias')
checa('class="tabela compacta"' in t and '>Destino e motivo<' in t and '>Histórico<' not in t and 'Histórico: Histórico longo de exemplo' in t, 'colunas agrupadas na tela')
c = pub.get(f'/transparencia/diarias.csv?ano={A}').text
checa('motivo' in c.splitlines()[0] and 'saida' in c.splitlines()[0], 'CSV segue com todas as colunas')
db.exe(B, "DELETE FROM diarias WHERE chave='t-tela-1'")
db.exe(B, 'DELETE FROM diarias_tabelas WHERE id=%s', (tid,))
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
