"""Coletor de convênios e transferências recebidos (08/12/2026, PNTP 5.1), só da Prefeitura.

- Transferegov (API aberta, sem chave): transferências especiais (emendas "Pix", pelo CNPJ do município) e fundo a fundo
  (pelo código IBGE). O CNPJ do município vem do próprio fundo a fundo ou, sem ele, de Dados do órgão.
- Governo de SP (dados abertos, sem chave): "Convênios com Municípios" da Secretaria de Governo (CSV), pelo nome do município.
- Portal da Transparência da CGU (convênios federais): só com a chave da API cadastrada pelo órgão (painel → Convênios e
  parcerias → Fontes); a chave fica cifrada (credenciais_orgao 'cgu').
Grava em `convenios` (tipo Recebido) pela chave natural; campos corrigidos à mão (editados) não são sobrescritos.
Parâmetros (fonte='convenios'): ibge, cnpj (herdados), sp (sim/não, padrão sim)."""
import csv, io, re
from datetime import date, datetime
import httpx
from .. import config, db, cadastro, convenios as CV
from .comum import buscar

FONTE = 'convenios'
TG = 'https://api.transferegov.gestao.gov.br/'
SP_CSV = ('https://dadosabertos.sp.gov.br/dataset/4c5d26af-c246-48d9-a726-613d6051493c/resource/0d03a6d3-7bb3-45a5-924b-f5233462f346/'
          'download/convenios-sgri-com-municipios.csv')
CGU = 'https://api.portaldatransparencia.gov.br/api-de-dados/convenios'

def _num(v):
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = re.sub(r'[^\d,.\-]', '', str(v))
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return round(float(s), 2)
    except ValueError:
        return None

def _data(v):
    s = str(v or '').strip()[:10]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None

def _txt(v, n=600):
    return ' '.join(str(v or '').split())[:n]

def _norm(s):
    import unicodedata
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()).strip()

def _tg(caminho, params):
    d = buscar(FONTE, TG + caminho, params)
    return d if isinstance(d, list) else []

def gravar(b, linhas):
    """Upsert pela chave; no registro existente, só os campos que o órgão não corrigiu."""
    if db.ENSAIO.get() is not None:
        db.ENSAIO.get().setdefault('escritas_evitadas', []).append(f'{len(linhas)} linha(s) em convenios')
        return len(linhas)
    n = 0
    for l in linhas:
        l = dict(l, tipo='Recebido')
        x = db.um(b, 'SELECT id, editados FROM convenios WHERE chave=%s', (l['chave'],))
        if x:
            campos = {k: v for k, v in l.items() if k in CV.CAMPOS and k not in (x['editados'] or [])}
            if campos:
                db.exe(b, 'UPDATE convenios SET ' + ', '.join(f'{k}=%s' for k in campos) + ', coletado_em=now() WHERE id=%s', (*campos.values(), x['id']))
        else:
            cols = list(l)
            db.exe(b, f"INSERT INTO convenios ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})", tuple(l.values()))
        n += 1
    return n

def _ids(xs):
    return 'in.(' + ','.join(str(x['id_plano_acao']) for x in xs) + ')'

def transferegov(b, p):
    ibge = str(p['ibge'])
    faf = _tg('fundoafundo/plano_acao', {'codigo_ibge_municipio_ente_recebedor_plano_acao': f'eq.{ibge}'})
    cnpj = next((x['cnpj_ente_recebedor_plano_acao'] for x in faf if x.get('cnpj_ente_recebedor_plano_acao')), None) or re.sub(r'\D', '', str(p.get('cnpj') or ''))
    L = []
    if faf:
        termos = {t['id_plano_acao']: t for t in _tg('fundoafundo/termo_adesao', {'id_plano_acao': _ids(faf)})}
        for x in faf:
            t = termos.get(x['id_plano_acao']) or {}
            ini, fim = _data(x.get('data_inicio_vigencia_plano_acao')), _data(x.get('data_fim_vigencia_plano_acao'))
            L.append(dict(chave=f"tg:faf:{x['id_plano_acao']}", fonte='transferegov', numero=_txt(x.get('codigo_plano_acao'), 60),
                          ano=(ini or _data(t.get('data_assinatura_termo_adesao')) or date.today()).year, modalidade='Transferência fundo a fundo',
                          parte=_txt(x.get('nome_orgao_repassador_plano_acao') or x.get('nome_fundo_repassador_plano_acao') or 'União', 200),
                          parte_cnpj=_txt(x.get('cnpj_orgao_repassador_plano_acao'), 20), objeto=_txt(x.get('objetivos_plano_acao') or t.get('objeto_termo_adesao'), 1000),
                          inicio=ini, fim=fim, situacao=_txt(x.get('situacao_plano_acao'), 60), valor_previsto=_num(x.get('valor_total_repasse_plano_acao')),
                          contrapartida=_num(x.get('valor_recursos_proprios_plano_acao')), valor_realizado=None, link=''))
    esp = _tg('transferenciasespeciais/plano_acao_especial', {'cnpj_beneficiario_plano_acao': f'eq.{cnpj}'}) if len(cnpj) == 14 else []
    if esp:
        exe = {}
        for e in _tg('transferenciasespeciais/executor_especial', {'id_plano_acao': _ids(esp)}):
            exe.setdefault(e['id_plano_acao'], []).append(e)
        pts = {t['id_plano_acao']: t for t in _tg('transferenciasespeciais/plano_trabalho_especial', {'id_plano_acao': _ids(esp)})}
        for x in esp:
            pt = pts.get(x['id_plano_acao']) or {}
            obj = '; '.join(dict.fromkeys(_txt(e.get('objeto_executor'), 400) for e in exe.get(x['id_plano_acao'], []) if e.get('objeto_executor')))
            prev = (_num(x.get('valor_custeio_plano_acao')) or 0) + (_num(x.get('valor_investimento_plano_acao')) or 0)
            L.append(dict(chave=f"tg:esp:{x['id_plano_acao']}", fonte='transferegov', numero=_txt(x.get('codigo_plano_acao'), 60), ano=int(x.get('ano_plano_acao') or date.today().year),
                          modalidade='Transferência especial', parte=_txt(f"União — emenda parlamentar de {x.get('nome_parlamentar_emenda_plano_acao') or 'parlamentar'}", 200),
                          parte_cnpj='', objeto=obj or _txt(x.get('codigo_descricao_areas_politicas_publicas_plano_acao'), 1000),
                          inicio=_data(pt.get('data_inicio_execucao_plano_trabalho')), fim=_data(pt.get('data_fim_execucao_plano_trabalho')),
                          situacao=_txt(pt.get('situacao_plano_trabalho') or x.get('situacao_plano_acao'), 60), valor_previsto=prev or None,
                          contrapartida=None, valor_realizado=None, link=''))
    n = gravar(b, L)
    return ('transferegov', True, n, f"{len(faf)} fundo a fundo e {len(esp)} transferência(s) especial(is)" + ('' if len(cnpj) == 14 else ' (sem o CNPJ do município: informe em Dados do órgão)'))

def baixar_sp():
    with httpx.Client(timeout=120, follow_redirects=True, headers={'User-Agent': config.USER_AGENT}) as c:
        r = c.get(SP_CSV)
    r.raise_for_status()
    return r.content

def governo_sp(b, p):
    m = cadastro.consultar_ibge(str(p['ibge']))
    if not m or m.get('uf') != 'SP':
        return ('sp', True, 0, 'município fora de SP: não se aplica')
    conteudo = baixar_sp()
    alvo = {_norm(f"prefeitura municipal de {m['municipio']}"), _norm(f"prefeitura de {m['municipio']}"), _norm(f"municipio de {m['municipio']}")}
    L = []
    for x in csv.DictReader(io.StringIO(conteudo.decode('utf-8-sig', 'replace')), delimiter=';'):
        if _norm(x.get('Demandante')) not in alvo:
            continue
        est, tot = _num(x.get('Valor do estado')), _num(x.get('Valor da demanda'))
        ini = _data(x.get('Data de Assinatura'))
        origem = _txt(x.get('Origem'), 200)
        L.append(dict(chave=f"sp:{_txt(x.get('Demanda'), 40)}", fonte='sp', numero=_txt(x.get('Convênio') or x.get('Processo'), 60),
                      ano=int(x.get('Ano') or 0) or (ini or date.today()).year, modalidade='Convênio',
                      parte='Governo do Estado de São Paulo (Secretaria de Governo e Relações Institucionais)' + (f' — emenda {origem}' if x.get('Origem da Demanda', '').lower().startswith('emenda') else ''),
                      parte_cnpj='', objeto=_txt(f"{x.get('Nome da Obra')} ({_txt(x.get('Portfólio'), 80).lower()})", 1000), inicio=ini, fim=None, situacao='',
                      valor_previsto=est, contrapartida=round(tot - est, 2) if est is not None and tot is not None and tot > est else None, valor_realizado=None, link=''))
    n = gravar(b, L)
    return ('sp', True, n, f"{n} convênio(s) do Estado com o município (arquivo da Secretaria de Governo)")

def pagina_cgu(chave, ibge, pag):
    with httpx.Client(timeout=90, headers={'User-Agent': config.USER_AGENT, 'Accept': 'application/json', 'chave-api-dados': chave}) as c:
        r = c.get(CGU, params={'codigoIBGE': ibge, 'pagina': pag})
    if r.status_code in (401, 403):
        return r.status_code, None
    r.raise_for_status()
    return r.status_code, r.json()

def cgu(b, p, chave):
    L, pag = [], 1
    if True:
        while pag <= 30:
            st, d = pagina_cgu(chave, str(p['ibge']), pag)
            if st in (401, 403):
                return ('cgu', False, 0, f'a API da CGU recusou a chave (HTTP {st}): confira a chave em Convênios e parcerias → Recebidos')
            if not isinstance(d, list) or not d:
                break
            for x in d:
                dc = x.get('dimConvenio') or {}
                ini = _data(x.get('dataInicioVigencia'))
                org = x.get('orgao') or {}
                L.append(dict(chave=f"cgu:{x.get('id')}", fonte='cgu', numero=_txt(dc.get('numero') or x.get('numero'), 60),
                              ano=(ini or _data(x.get('dataPublicacao')) or date.today()).year, modalidade=_txt(x.get('tipoInstrumento') or 'Convênio', 60),
                              parte=_txt(org.get('nome') or (x.get('orgaoSuperior') or {}).get('nome') or 'União', 200), parte_cnpj=_txt(org.get('cnpj'), 20),
                              objeto=_txt(dc.get('objeto') or x.get('objeto'), 1000), inicio=ini, fim=_data(x.get('dataFinalVigencia')), situacao=_txt(x.get('situacao'), 60),
                              valor_previsto=_num(x.get('valor')), contrapartida=_num(x.get('valorContrapartida')), valor_realizado=_num(x.get('valorLiberado')),
                              link=f"https://portaldatransparencia.gov.br/convenios/{x.get('id')}" if x.get('id') else ''))
            pag += 1
    n = gravar(b, L)
    return ('cgu', True, n, f'{n} convênio(s) federais do município')

def coletar(orgao, p, hoje=None):
    if orgao['tipo'] != 'executivo':
        return [('convenios', True, 0, 'na Câmara os convênios são cadastrados no painel')]
    b, res = orgao['banco'], []
    for nome, fn in (('transferegov', lambda: transferegov(b, p)), ('sp', lambda: governo_sp(b, p) if p.get('sp', True) else ('sp', True, 0, 'desligado nos parâmetros'))):
        try:
            res.append(fn())
        except Exception as e:
            res.append((nome, False, 0, f'{type(e).__name__}: {e}'[:300]))
    from .. import credenciais as CR
    cred = CR.obter_orgao(b, 'cgu')
    if cred:
        try:
            res.append(cgu(b, p, cred[1]))
        except Exception as e:
            res.append(('cgu', False, 0, f'{type(e).__name__}'))
    return res
