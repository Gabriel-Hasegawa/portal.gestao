# Licitação (11/12/2026): agendamento do edital, modalidade e processo separados, documentos arrastados com a fase,
# linha do tempo das movimentações e vínculo com a contratação no PNCP. Só banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE.')
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, licitacoes as L
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'x' * 2000
db.exe(PM, 'DELETE FROM licitacoes')
db.set_cfg(PM, L.CHAVE, {g: list(L.FONTES) for g in L.GRUPOS})
N = '/admin/licitacoes/nova'
agora = datetime.now()

# formulário novo: campos separados, agendamento, PNCP e área de arrastar
t = pm.get(N).text
checa(all(k in t for k in ('name="modalidade_numero"', 'name="modalidade_ano"', 'name="processo_numero"', 'name="processo_ano"', 'name="publicar_em"', 'name="pncp_id"', 'id="lic-arrastar"')), 'formulário com os campos novos')
checa(L.palpite_tipo('02_HOMOLOGACAO_pregao.pdf') == 'Homologação' and L.palpite_tipo('Edital Pregão 12.pdf') == 'Edital' and L.palpite_tipo('anexo I - termo de referencia.pdf') == 'Anexo do edital'
      and L.palpite_tipo('ata registro de preços.pdf') == 'Ata de registro de preços' and L.palpite_tipo('foto.pdf') == '', 'fase pelo nome do arquivo')

# cadastro com documentos "arrastados" (índices altos, um sem fase: vem do nome)
base = {'modalidade': 'Pregão Eletrônico', 'modalidade_numero': '012', 'modalidade_ano': '2026', 'processo_numero': '459', 'processo_ano': '2026',
        'situacao': 'Aberta', 'objeto': 'Aquisição de merenda escolar', 'abertura': (agora + timedelta(days=10)).strftime('%Y-%m-%dT%H:%M')}
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), **base, 'novo_tipo_101': 'Edital', 'novo_tipo_102': ''},
            files={'novo_arquivo_101': ('edital.pdf', PDF, 'application/pdf'), 'novo_arquivo_102': ('anexo_I_termo_de_referencia.pdf', PDF + b'2', 'application/pdf')}, follow_redirects=True)
x = db.um(PM, "SELECT * FROM licitacoes WHERE fonte='manual' AND modalidade_numero='012'")
checa(x and x['numero'] == '012/2026' and x['processo_numero'] == '459' and x['processo_ano'] == 2026 and x['ano'] == 2026, 'número composto e processo separado')
docs = L.anexos(PM, x['id']) if x else []
checa(sorted(d['tipo'] for d in docs) == ['Anexo do edital', 'Edital'] and any(d['titulo'] == 'anexo I termo de referencia' for d in docs), 'documentos arrastados com a fase e o nome')
ev = L.eventos(PM, x['id']) if x else []
checa(any(e['chave'] == 'cadastro' and 'Realização' in e['texto'] for e in ev) and sum(1 for e in ev if e['texto'].startswith('Arquivo cadastrado.')) == 2, 'movimentações automáticas do cadastro')
d = anon.get(f"/licitacao/{x['id']}").text
checa('Movimentações' in d and 'Arquivo cadastrado. EDITAL' in d and 'Nº do processo' in d and '459/2026' in d and 'Nº da modalidade' in d, 'linha do tempo e números na página')

# mudança de situação e de data viram movimentação; movimentação escrita no painel
U = f"/admin/licitacoes/{x['id']}"
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, U), 'id': x['id'], **base, 'situacao': 'Suspensa'}, follow_redirects=True)
checa('Licitação salva' in r.text and any('de Aberta para Suspensa' in e['texto'] for e in L.eventos(PM, x['id'])), 'situação alterada na linha do tempo')
r = pm.post('/admin/licitacoes/movimentacao', data={'csrf': tok(pm, U), 'id': x['id'], 'texto': 'Sessão suspensa para análise das propostas.'}, follow_redirects=True)
m = db.um(PM, "SELECT id FROM licitacao_eventos WHERE licitacao_id=%s AND origem='manual'", (x['id'],))
checa(m and 'Sessão suspensa para análise' in anon.get(f"/licitacao/{x['id']}").text, 'movimentação escrita no painel')
r = pm.post('/admin/licitacoes/movimentacao', data={'csrf': tok(pm, U), 'id': x['id'], 'apagar_evento': str(m['id'] if m else 0)}, follow_redirects=True)
checa('retirada' in r.text and not db.um(PM, "SELECT 1 x FROM licitacao_eventos WHERE licitacao_id=%s AND origem='manual'", (x['id'],)), 'retirar movimentação')

# agendamento: fora do portal até a hora; o painel mostra
fut = (agora + timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), **base, 'modalidade_numero': '013', 'objeto': 'Reforma da escola agendada', 'publicar_em': fut}, follow_redirects=True)
y = db.um(PM, "SELECT * FROM licitacoes WHERE modalidade_numero='013'")
checa('Publicação agendada' in r.text and y and y['publicar_em'], 'agendamento salvo')
checa(anon.get(f"/licitacao/{y['id']}").status_code == 404 and 'Reforma da escola agendada' not in anon.get('/transparencia/licitacoes?situacao=todas').text, 'agendada fora do portal')
checa('publica em' in pm.get('/admin/licitacoes').text, 'painel mostra o agendamento')
db.exe(PM, "UPDATE licitacoes SET publicar_em = now() AT TIME ZONE 'America/Sao_Paulo' - interval '1 minute' WHERE id=%s", (y['id'],))
db.exe(PM, "UPDATE licitacao_eventos SET quando = now() AT TIME ZONE 'America/Sao_Paulo' - interval '1 minute' WHERE licitacao_id=%s", (y['id'],))
checa(anon.get(f"/licitacao/{y['id']}").status_code == 200 and 'Reforma da escola agendada' in anon.get('/transparencia/licitacoes?situacao=todas').text, 'publicada na hora agendada')

# PNCP: identificador, leitura (simulada) e a contratação do PNCP não aparece em dobro
checa(L.pncp_partes('44544906000142-1-000544/2025') == ('44544906000142', 2025, 544) and L.pncp_partes('https://pncp.gov.br/app/editais/44544906000142/2025/544') == ('44544906000142', 2025, 544)
      and L.pncp_id_de('https://pncp.gov.br/app/editais/44544906000142/2025/544') == '44544906000142-1-000544/2025' and L.pncp_partes('abc') is None, 'identificador do PNCP')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, U), 'id': x['id'], **base, 'pncp_id': 'xyz'}, follow_redirects=True)
checa('identificador do PNCP não reconhecido' in r.text, 'identificador inválido recusado')
FAKE = {
    'consulta': {'situacaoCompraNome': 'Revogada', 'dataAtualizacao': '2026-12-05T10:00:00', 'valorTotalEstimado': 144000.0, 'valorTotalHomologado': 86400.0,
                 'dataAberturaProposta': '2025-12-08T08:00:00', 'dataEncerramentoProposta': '2025-12-18T13:30:00'},
    'arquivos': [{'url': 'https://pncp.gov.br/pncp-api/v1/orgaos/44544906000142/compras/2025/544/arquivos/1', 'statusAtivo': True, 'sequencialDocumento': 1,
                  'tipoDocumentoNome': 'Edital', 'titulo': '0102__EDITAL__PERSONAL_TRAINER', 'dataPublicacaoPncp': '2026-12-04T10:43:07'},
                 {'url': 'https://pncp.gov.br/x/2', 'statusAtivo': False, 'sequencialDocumento': 2, 'tipoDocumentoNome': 'Outros Documentos', 'titulo': 'retirado'}],
    'historico': [{'logManutencaoDataInclusao': '2026-12-04T10:43:07', 'tipoLogManutencao': 0, 'tipoLogManutencaoNome': 'Inclusão', 'categoriaLogManutencao': 6,
                   'categoriaLogManutencaoNome': 'Documento de Contratação', 'documentoSequencial': 1, 'documentoTipo': 'Edital', 'documentoTitulo': '0102__EDITAL__PERSONAL_TRAINER'},
                  {'logManutencaoDataInclusao': '2026-12-04T10:43:09', 'tipoLogManutencao': 0, 'tipoLogManutencaoNome': 'Inclusão', 'categoriaLogManutencao': 5,
                   'categoriaLogManutencaoNome': 'Resultado de Item de Contratação', 'itemNumero': 1, 'itemResultadoSequencial': 1}],
    'resultados': [{'sequencialResultado': 1, 'nomeRazaoSocialFornecedor': 'A & D EVENTOS LTDA', 'valorTotalHomologado': 86400.0}],
}
FAKE['itens'] = [{'numeroItem': 1, 'descricao': 'PERSONAL TRAINER', 'quantidade': 12, 'unidadeMedida': 'Mês', 'valorTotal': 144000.0, 'temResultado': True,
                   'situacaoCompraItemNome': 'Homologado', 'dataAtualizacao': '2026-12-04T10:43:09'},
                  {'numeroItem': 2, 'descricao': 'ITEM SEM RESULTADO', 'quantidade': 1, 'valorTotal': 10.0, 'temResultado': False, 'situacaoCompraItemNome': 'Em andamento'}]
FAKE['atas'] = {'data': [{'sequencialAta': 1, 'numeroAtaRegistroPreco': '34', 'anoAta': 2025, 'numeroControlePNCP': '44544906000142-1-000544/2025-000001',
                          'dataAssinatura': '2025-12-28', 'dataVigenciaInicio': '2025-12-28', 'dataVigenciaFim': '2026-12-28', 'cancelado': False}]}
FAKE['contratos'] = {'totalPaginas': 1, 'data': [{'numeroControlePncpCompra': '44544906000142-1-000544/2025', 'numeroControlePNCP': '44544906000142-2-000673/2025',
                     'numeroContratoEmpenho': '003257', 'tipoContrato': {'id': 7, 'nome': 'Empenho'}, 'nomeRazaoSocialFornecedor': 'A & D EVENTOS LTDA', 'niFornecedor': '11491720000113',
                     'valorGlobal': 4490.0, 'dataAssinatura': '2025-12-30', 'anoContrato': 2025, 'sequencialContrato': 673, 'dataAtualizacaoGlobal': '2025-12-30T10:00:00'},
                    {'numeroControlePncpCompra': '44544906000142-1-000999/2025', 'numeroControlePNCP': 'outro', 'numeroContratoEmpenho': '9', 'anoContrato': 2025, 'sequencialContrato': 9}]}
def falso(url, params=None):
    if url == L.PNCP_CONTRATOS: return FAKE['contratos'] if (params or {}).get('dataInicial', '').startswith('2025') else {'data': [], 'totalPaginas': 1}
    if url.endswith('/contratos/2025/673/arquivos'): return [{'url': 'https://pncp.gov.br/pncp-api/v1/orgaos/44544906000142/contratos/2025/673/arquivos/1', 'titulo': 'NOTA_DE_EMPENHO_3257', 'statusAtivo': True}]
    if url.endswith('/itens'): return FAKE['itens']
    if url.endswith('/atas'): return FAKE['atas']
    if '/api/consulta/' in url: return FAKE['consulta']
    if url.endswith('/arquivos'): return FAKE['arquivos']
    if url.endswith('/historico'): return FAKE['historico']
    if url.endswith('/resultados'): return FAKE['resultados']
    return []
L._pncp_get = falso
PID = '44544906000142-1-000544/2025'
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, U), 'id': x['id'], **base, 'situacao': 'Aberta', 'pncp_id': 'https://pncp.gov.br/app/editais/44544906000142/2025/544'}, follow_redirects=True)
x = db.um(PM, 'SELECT * FROM licitacoes WHERE id=%s', (x['id'],))
checa(x['pncp_id'] == PID and 'PNCP:' in r.text and x['pncp_situacao'] == 'Revogada' and x['situacao'] == 'Revogada' and str(x['pncp_homologado']) == '86400.00', 'vínculo e leitura do PNCP')
pd = [d for d in L.anexos(PM, x['id']) if d['origem'] == 'pncp']
checa(len(pd) == 1 and pd[0]['tipo'] == 'Edital' and pd[0]['titulo'] == '0102 EDITAL PERSONAL TRAINER', 'documento do PNCP com a fase (o retirado fica de fora)')
tx = [e['texto'] for e in L.eventos(PM, x['id'])]
checa(any('PNCP: inclusão de documento. EDITAL' in s for s in tx) and any('resultado do item 1 — A & D EVENTOS LTDA (R$ 86.400,00)' in s for s in tx)
      and any('para Revogada (conforme o PNCP)' in s for s in tx), 'histórico do PNCP na linha do tempo')
n1 = db.um(PM, 'SELECT count(*) n FROM licitacao_eventos WHERE licitacao_id=%s', (x['id'],))['n']
L.pncp_sincronizar(PM, x['id'])
checa(db.um(PM, 'SELECT count(*) n FROM licitacao_eventos WHERE licitacao_id=%s', (x['id'],))['n'] == n1 and len([d for d in L.anexos(PM, x['id']) if d['origem'] == 'pncp']) == 1, 'nova leitura não duplica')
db.exe(PM, "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto, situacao) VALUES ('pncp:dup', 'pncp', 2025, %s, 'Pregão - Eletrônico', 'Objeto duplicado do PNCP', 'Divulgada no PNCP')", (PID,))
p = anon.get('/transparencia/licitacoes?situacao=todas').text
checa('Objeto duplicado do PNCP' not in p and 'Aquisição de merenda escolar' in p, 'contratação vinculada não aparece em dobro')
dd = L.pncp_dados(db.um(PM, 'SELECT pncp_dados FROM licitacoes WHERE id=%s', (x['id'],)))
checa(dd and dd['resumo']['itens'] == 2 and dd['resumo']['com_resultado'] == 1 and dd['resumo']['atas'] == 1 and dd['resumo']['contratos'] == 1
      and dd['vencedores'][0]['fornecedor'] == 'A & D EVENTOS LTDA', 'retrato do PNCP: itens, ata e empenho')
checa(any('PNCP: empenho nº 003257 assinado em 30/12/2025' in e['texto'] for e in L.eventos(PM, x['id'])) and any('ata de registro de preços nº 34/2025' in e['texto'] for e in L.eventos(PM, x['id'])), 'ata e empenho na linha do tempo')
d = anon.get(f"/licitacao/{x['id']}").text
checa('id="h-pncp"' in d and 'Ver no PNCP' in d and 'pncp-kpis' not in d and 'pncp.gov.br/app/contratos/44544906000142/2025/673' in d and 'NOTA DE EMPENHO 3257' in d
      and 'pncp.gov.br/app/atas/44544906000142/2025/544/1' in d and 'PERSONAL TRAINER' in d and 'Fornecedores vencedores' in d, 'painel do PNCP na página')
db.set_cfg(PM, L.CHAVE_CONTRATOS, {g: list(L.FONTES) for g in L.GRUPOS})
ctid = db.um(PM, "INSERT INTO contratos (chave, fonte, ano, numero, fornecedor, objeto, processo, valor, situacao) VALUES ('fio:ct-teste', 'fiorilli', 2026, '45/2026', 'FORNECEDOR DO PROCESSO', 'Objeto', '000459/26', 999.9, 'Vigente') RETURNING id")['id']
d = anon.get(f"/licitacao/{x['id']}").text
checa('id="h-ctr"' in d and f'/contrato/{ctid}' in d and 'FORNECEDOR DO PROCESSO' in d and 'Empenho nº 003257' in d and 'nova aba' not in d, 'contratos do processo (sistema e PNCP) e sem "nova aba"')
checa(d.index('id="h-obj"') < d.index('class="lic-meta"'), 'objeto no primeiro quadro')
db.exe(PM, "DELETE FROM contratos WHERE chave='fio:ct-teste'")
checa('Valor homologado' in d and 'pncp.gov.br/app/editais/44544906000142/2025/544' in d and 'Fonte: PNCP' in d, 'página com o PNCP')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), **base, 'modalidade_numero': '099', 'objeto': 'Outra com o mesmo PNCP', 'pncp_id': PID}, follow_redirects=True)
checa('já está vinculada' in r.text, 'mesmo PNCP em duas licitações recusado')
db.exe(PM, 'DELETE FROM licitacoes')
print('=== teste_licitacao_linha_tempo ERROS', erros or 'nenhum')
