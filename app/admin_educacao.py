"""Painel — Educação (16/12/2026; PNTP 19.1 a 19.3; só Prefeitura)."""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from . import educacao as ED, legis_arquivos as LA, config
from .web import ler_form, ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
VOLTA = '/admin/educacao'
ABAS = {'documentos': 'Plano e documentos', 'creches': 'Lista de espera das creches', 'conselho': 'Conselho do Fundeb', 'recursos': 'Recursos recebidos'}
PARTE = {'documentos': 'doc', 'creches': 'creche', 'conselho': 'conselho', 'recursos': 'repasse'}


def _o(request):
    o = request.state.orgao
    if o['tipo'] != 'executivo':
        raise HTTPException(404)
    return o


def _data(s, rot, obrig=False):
    s = (s or '').strip()
    if not s:
        if obrig:
            raise ValueError(f'{rot}: informe a data')
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f'{rot}: data inválida')


def _int(s, rot, obrig=False):
    s = str(s or '').strip()
    if not s:
        if obrig:
            raise ValueError(f'{rot}: obrigatório')
        return None
    if not s.isdigit():
        raise ValueError(f'{rot}: use só números')
    return int(s)


def _link(s):
    s = (s or '').strip()
    if s and not (s.startswith('https://') or s.startswith('http://') or LA.local(s)):
        raise ValueError('Link: use um endereço completo (https://…)')
    return s


@r.get('/educacao')
def tela(request: Request, aba: str = 'documentos', id: int = 0, novo: str = '', ano: int = 0):
    u = exige(request, 'editar'); o = _o(request); b = o['banco']
    aba = aba if aba in ABAS else 'documentos'
    x = ED.um(b, PARTE[aba], id) if id else None
    anos = ED.repasses_anos(b); ano = ano or (anos[0] if anos else config.hoje().year)
    return T('educacao', request, u, aba=aba, ABAS=ABAS, x=x, form=bool(x or novo), DOCS=ED.DOCS, FUNCOES=ED.FUNCOES, FONTES=ED.FONTES,
             docs=ED.documentos(b) if aba == 'documentos' else [], creches=ED.creches(b) if aba == 'creches' else [],
             membros=ED.conselho(b, todos=True) if aba == 'conselho' else [], anos=anos, ano=ano,
             repasses=ED.repasses(b, ano) if aba == 'recursos' else [], resumo=ED.resumo(b, ano) if aba == 'recursos' else [],
             sit=ED.situacao(b), hoje=config.hoje())


@r.post('/educacao')
async def salvar(request: Request):
    u = exige(request, 'editar'); o = _o(request); b = o['banco']
    f = await ler_form(request)
    aba = f.get('aba') if f.get('aba') in ABAS else 'documentos'; parte = PARTE[aba]
    volta = f'{VOLTA}?aba={aba}'
    rid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    if f.get('acao') == 'importar':
        res = ED.sincronizar(o)
        auditar(request, 'Educação: importação do FNDE e do Fundeb')
        msg = f"Importação concluída: {res['fnde']} repasse(s) novo(s) do FNDE e {res['fundeb']} parcela(s) nova(s) do Fundeb."
        return ir(volta, msg + (' Avisos: ' + '; '.join(res['erros']) if res['erros'] else ''), request)
    if f.get('acao') == 'apagar' and rid:
        ED.remover(b, parte, rid)
        auditar(request, f'Educação: registro apagado ({parte} {rid})')
        return ir(volta, 'Registro apagado.', request)
    try:
        if parte == 'doc':
            if f.get('tipo') not in ED.DOCS:
                raise ValueError('Escolha o tipo do documento.')
            d = dict(tipo=f['tipo'], titulo=(f.get('titulo') or ED.DOCS[f['tipo']])[:200], ano=_int(f.get('ano'), 'Ano'),
                     data=_data(f.get('data'), 'Data'), url=_link(f.get('url')))
        elif parte == 'creche':
            d = dict(data_ref=_data(f.get('data_ref'), 'Data da posição', True), unidade=(f.get('unidade') or '')[:160], faixa=(f.get('faixa') or '')[:80],
                     quantidade=_int(f.get('quantidade'), 'Crianças na espera', True), url=_link(f.get('url')), obs=(f.get('obs') or '')[:500])
        elif parte == 'conselho':
            if not f.get('nome'):
                raise ValueError('Informe o nome.')
            d = dict(nome=f['nome'][:160], representacao=(f.get('representacao') or '')[:200], funcao=f.get('funcao') if f.get('funcao') in ED.FUNCOES else 'Titular',
                     inicio=_data(f.get('inicio'), 'Início do mandato'), fim=_data(f.get('fim'), 'Fim do mandato'))
        else:
            v = (f.get('valor') or '').replace('.', '').replace(',', '.')
            try:
                v = round(float(v), 2)
            except ValueError:
                raise ValueError('Valor inválido.')
            dt = _data(f.get('data'), 'Data')
            ano = _int(f.get('ano'), 'Ano') or (dt.year if dt else None)
            if not ano or not f.get('programa'):
                raise ValueError('Informe o programa e o ano (ou a data).')
            d = dict(ano=ano, mes=dt.month if dt else None, data=dt, programa=f['programa'][:120], detalhe=(f.get('detalhe') or '')[:300],
                     documento=(f.get('documento') or '')[:80], valor=v)
        arq = f.get('arquivo')
        if parte in ('doc', 'creche') and arq is not None and getattr(arq, 'filename', ''):
            d['url'], _ = LA.guardar(o, await arq.read(LA.LIMITE + 1))
        if parte == 'doc' and not d['url']:
            raise ValueError('Envie o arquivo ou informe o link.')
    except ValueError as e:
        return ir(volta + (f'&id={rid}' if rid else '&novo=1'), f'Não salvo: {e}', request)
    ED.salvar(b, parte, d, rid, u['nome'])
    auditar(request, f'Educação: {ABAS[aba]} salvo')
    return ir(volta, 'Salvo. Aparece em Transparência › Educação.', request)
