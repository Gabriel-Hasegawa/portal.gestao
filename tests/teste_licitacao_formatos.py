# 30/12/2026 (pedido do DTIC): documentos de licitação aceitam planilhas (XLSX, ODS), Office antigo (DOC, XLS) e ZIP,
# conferidos pelo conteúdo, sem macro e sem executável; sempre entregues para baixar. Os demais cadastros não mudam.
# Só contra banco de TESTE.
import os, sys, io, struct, zipfile
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, legis_arquivos as LA, licitacoes as L
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
def recusa(dados, extras, trecho, nome):
    try:
        LA.detectar(dados, extras); erros.append(nome + ' (aceitou)')
    except ValueError as e:
        checa(trecho in str(e), f'{nome}: {e}')

def zipar(arqs):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n, c in arqs.items():
            z.writestr(n, c)
    return b.getvalue()
def ole(nomes):
    """Arquivo OLE/CFB mínimo (setor 0 = FAT, setor 1 = diretório) com as entradas pedidas."""
    h = bytearray(512)
    h[0:8] = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
    struct.pack_into('<HHHHH', h, 0x18, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<IIIIIIII', h, 0x2C, 1, 1, 0, 4096, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0)
    struct.pack_into('<109I', h, 0x4C, 0, *([0xFFFFFFFF] * 108))
    fat = struct.pack('<128I', 0xFFFFFFFD, 0xFFFFFFFE, *([0xFFFFFFFF] * 126))
    d = bytearray()
    for i, n in enumerate(['Root Entry'] + nomes):
        e = bytearray(128); u = n.encode('utf-16-le') + b'\0\0'
        e[:len(u)] = u; struct.pack_into('<HB', e, 64, len(u), 5 if i == 0 else 2)
        d += e
    return bytes(h) + fat + bytes(d).ljust(512, b'\0') + b'x' * 600

XLSX = zipar({'[Content_Types].xml': '<x/>', 'xl/workbook.xml': '<w/>'})
XLSM = zipar({'[Content_Types].xml': '<x/>', 'xl/workbook.xml': '<w/>', 'xl/vbaProject.bin': 'm'})
ODS = zipar({'mimetype': 'application/vnd.oasis.opendocument.spreadsheet', 'content.xml': '<c/>'})
ZIP = zipar({'projeto/planta.pdf': '%PDF-1.4', 'projeto/memorial.docx': 'x', 'planilha.xls': 'y'})
ZIPEXE = zipar({'leia.pdf': '%PDF', 'instalar.EXE': 'MZ'})
DOC, XLS = ole(['WordDocument', '1Table', '\x05SummaryInformation']), ole(['Workbook', '\x05SummaryInformation'])
DOCM, XLSV = ole(['WordDocument', 'Macros', 'VBA']), ole(['Workbook', '_VBA_PROJECT_CUR'])
E = LA.EXTRAS_LICITACAO

# formatos novos só onde o cadastro pede (licitações)
checa([LA.detectar(x, E) for x in (XLSX, ODS, ZIP, DOC, XLS)] == ['xlsx', 'ods', 'zip', 'doc', 'xls'], 'licitação: XLSX, ODS, ZIP, DOC e XLS aceitos')
checa(LA.detectar(b'%PDF-1.4 x', E) == 'pdf' and LA.detectar(zipar({'word/document.xml': '<d/>'}), E) == 'docx', 'PDF e DOCX continuam')
recusa(XLSM, E, 'macro', 'XLSM com macro')
recusa(DOCM, E, 'macro', 'DOC com macro')
recusa(XLSV, E, 'macro', 'XLS com macro')
recusa(ZIPEXE, E, 'executável', 'ZIP com executável')
recusa(b'MZ\x90\x00' + b'x' * 100, E, 'formato não aceito', 'executável solto')
recusa(ole(['Outra coisa']), E, 'formato não aceito', 'OLE que não é DOC nem XLS')
for x, n in ((XLSX, 'XLSX'), (ZIP, 'ZIP'), (DOC, 'DOC'), (XLS, 'XLS')):  # legislação, contratos etc. continuam como antes
    recusa(x, (), '', f'{n} fora das licitações')
checa(LA.detectar(b'%PDF-1.4 x') == 'pdf', 'PDF sem extras')
checa(all(LA.ARQ_OK.match('a' * 32 + '.' + e) for e in E), 'nomes dos novos formatos válidos no repositório')

# painel: envio de planilha e ZIP numa licitação, entrega pública sempre para baixar
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(PM, "DELETE FROM licitacoes WHERE numero='77/2026'")
N = '/admin/licitacoes/nova'
t = pm.get(N).text
checa('XLSX, ODS, DOC, XLS, ZIP' in t and '.xlsx,.ods,.doc,.xls,.zip' in t, 'formulário mostra e aceita os formatos novos')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Tomada de Preços', 'numero': '77/2026', 'ano': '2026', 'situacao': 'Homologada',
            'objeto': 'Reforma da escola', 'novo_tipo_1': 'Anexo do edital', 'novo_titulo_1': 'Planilha orçamentária', 'novo_tipo_2': 'Anexo do edital', 'novo_titulo_2': 'Projetos',
            'novo_tipo_3': 'Edital', 'novo_titulo_3': 'Minuta antiga'},
            files={'novo_arquivo_1': ('planilha.xlsx', XLSX, 'application/octet-stream'), 'novo_arquivo_2': ('projetos.zip', ZIP, 'application/zip'),
                   'novo_arquivo_3': ('minuta.doc', DOC, 'application/msword')}, follow_redirects=True)
x = db.um(PM, "SELECT * FROM licitacoes WHERE fonte='manual' AND numero='77/2026'")
docs = L.anexos(PM, x['id']) if x else []
checa(x and 'Licitação cadastrada' in r.text and sorted(LA.ext_de(d['url']) for d in docs) == ['doc', 'xlsx', 'zip'], f'planilha, ZIP e DOC gravados ({[d["url"] for d in docs]})')
for d in docs:
    f = anon.get(d['url']); ext = LA.ext_de(d['url'])
    checa(f.status_code == 200 and f.headers.get('content-disposition', '').startswith('attachment') and f.headers['content-type'].startswith(LA.TIPOS[ext]) and f.headers.get('x-content-type-options') == 'nosniff', f'{ext} entregue para baixar')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Tomada de Preços', 'numero': '78/2026', 'ano': '2026', 'situacao': 'Homologada',
            'objeto': 'Outra', 'novo_tipo_1': 'Anexo do edital'}, files={'novo_arquivo_1': ('macro.xlsm', XLSM, 'application/octet-stream')}, follow_redirects=True)
checa('Não salvo' in r.text and 'macro' in r.text and not db.um(PM, "SELECT 1 FROM licitacoes WHERE numero='78/2026'"), 'planilha com macro recusada no painel')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Tomada de Preços', 'numero': '79/2026', 'ano': '2026', 'situacao': 'Homologada',
            'objeto': 'Outra', 'novo_tipo_1': 'Anexo do edital'}, files={'novo_arquivo_1': ('p.zip', ZIPEXE, 'application/zip')}, follow_redirects=True)
checa('Não salvo' in r.text and 'executável' in r.text, 'ZIP com executável recusado no painel')
db.exe(PM, "DELETE FROM licitacoes WHERE numero IN ('77/2026','78/2026','79/2026')")
print('ERROS', erros)
