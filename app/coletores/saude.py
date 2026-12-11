"""Coletor da saúde (11/12/2026, PNTP 18.1, 18.2 e 18.5), só da Prefeitura. Tudo aberto, sem login nem chave.

- DigiSUS Gestor, Módulo Planejamento (acesso público → Downloads de documentos): Plano de Saúde, Programação Anual
  de Saúde (PAS), Relatórios Detalhados do Quadrimestre Anterior (RDQA) e Relatório Anual de Gestão (RAG), com a
  situação de cada um e o link do PDF no próprio DigiSUS. Lê todas as fases (ciclos de quatro anos) que o sistema oferece.
- CNES (API de dados abertos do Ministério da Saúde): unidades de saúde do município com tipo, endereço, telefone,
  e-mail e turno de atendimento. Nunca a lista de profissionais.
- Estoque de medicamentos (API de dados abertos, BNAFAR/Hórus): posição do estoque por unidade e medicamento. Só tem dado
  quando o município envia o estoque à base nacional; até lá a página fica pronta, sem registros.
Grava em saude_instrumentos, saude_unidades e saude_estoque (chave natural; o que sumiu da fonte sai na coleta seguinte)."""
import re
from datetime import datetime
import httpx
from .. import config
from .comum import buscar, gravar

FONTE = 'saude'
DGMP = 'https://digisusgmp.saude.gov.br/v1.5/transparencia/'
API = 'https://apidadosabertos.saude.gov.br/'
UF = {'11': 'RO', '12': 'AC', '13': 'AM', '14': 'RR', '15': 'PA', '16': 'AP', '17': 'TO', '21': 'MA', '22': 'PI', '23': 'CE', '24': 'RN', '25': 'PB', '26': 'PE',
      '27': 'AL', '28': 'SE', '29': 'BA', '31': 'MG', '32': 'ES', '33': 'RJ', '35': 'SP', '41': 'PR', '42': 'SC', '43': 'RS', '50': 'MS', '51': 'MT', '52': 'GO', '53': 'DF'}
FASES_PADRAO = {1: (2018, 2021), 2: (2022, 2025), 9: (2026, 2029)}  # se a tela do DigiSUS não puder ser lida
ORDEM = {'Plano de Saúde': 1, 'Programação Anual de Saúde': 2, '1º RDQA': 3, '2º RDQA': 4, '3º RDQA': 5, 'RAG': 6}
NOME_TIPO = {'RAG': 'Relatório Anual de Gestão (RAG)', 'Programação Anual de Saúde': 'Programação Anual de Saúde (PAS)'}
XHR = {'X-Requested-With': 'XMLHttpRequest'}


def _txt(v, n=300):
    return ' '.join(str(v or '').split())[:n]


def _data(v):
    s = str(v or '').strip()[:10]
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except ValueError:
        return None


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def tipo_nome(t):
    t = _txt(t, 80)
    if re.fullmatch(r'\dº RDQA', t):
        return f'{t} (Relatório Detalhado do Quadrimestre Anterior)'
    return NOME_TIPO.get(t, t)


# ---------- DigiSUS Gestor (planejamento) ----------
def fases(html=None):
    """{código: (ano inicial, ano final)} das fases da tela de downloads do DigiSUS (ou as conhecidas)."""
    if html is None:
        try:
            with httpx.Client(timeout=60, follow_redirects=True, headers={'User-Agent': config.USER_AGENT}) as c:
                html = c.get(DGMP + 'downloads').text
        except httpx.HTTPError:
            html = ''
    fs = {int(c): (int(a), int(b)) for c, a, b in re.findall(r'<option[^>]*value="(\d+)"[^>]*>\s*(\d{4})\s*a\s*(\d{4})', html or '')}
    return fs or dict(FASES_PADRAO)


def instrumentos(d):
    """Linhas de saude_instrumentos a partir da resposta de downloads/list (uma fase)."""
    if not isinstance(d, dict):
        return []
    ini, fim = _int(d.get('nu_anoinicio_gestao')), _int(d.get('nu_anofim_gestao'))
    periodo = f'{ini} a {fim}' if ini and fim else ''
    out = []
    for p in d.get('projetos') or []:
        t = _txt((p.get('tipo') or {}).get('ds_projeto_tipo'), 80)
        ano = _int(p.get('nu_ano_exercicio')) or ini
        if not t or not ano:
            continue
        base = dict(fonte='digisus', ano=ano, ano_fim=fim if t == 'Plano de Saúde' else ano, periodo=periodo, tipo=tipo_nome(t), ordem=ORDEM.get(t, 9),
                    situacao=_txt((p.get('status_ocorrencia') or {}).get('ds_projeto_status'), 60))
        docs = p.get('documentos_vigentes') or p.get('documentos') or []
        vistos = 0
        for x in docs:
            url = str(x.get('ds_url_download_documento') or '')
            if not url.startswith('https://digisusgmp.saude.gov.br/'):
                continue
            desc = _txt(x.get('ds_descricao'), 200)
            desc = {'Aprovar': 'Parecer do Conselho de Saúde', 'Extrato': 'Extrato do sistema'}.get(desc, desc) or f'Documento — {base["tipo"]}'
            out.append(dict(base, chave=f"digisus:{x.get('co_seq_documento') or url}", documento=desc, data=_data(x.get('dt_emissao')), url=url))
            vistos += 1
        if not vistos and ano <= config.hoje().year:  # instrumento do ano ou de antes ainda sem documento: aparece com a situação (os dos anos seguintes, não)
            out.append(dict(base, chave=f"digisus:p:{p.get('co_seq_projeto')}", documento='Ainda sem documento no DigiSUS', data=_data(p.get('dt_alteracao_status')), url=''))
    return out


def digisus(b, ibge):
    uf = UF.get(ibge[:2])
    if not uf:
        return ('digisus', False, 0, 'código IBGE inválido')
    linhas, lidas = [], []
    for cod, (a, z) in sorted(fases().items(), key=lambda x: x[1]):
        try:
            d = buscar(FONTE, DGMP + 'downloads/list', {'co_fase': cod, 'sg_uf': uf, 'co_municipio_ibge': ibge[:6]}, headers=XHR, tentativas=2, timeout=90)
        except Exception:
            continue
        ls = instrumentos(d)
        if ls:
            linhas += ls; lidas.append(f'{a}–{z}')
    if not linhas:
        return ('digisus', False, 0, 'o DigiSUS não devolveu instrumentos do município')
    n = gravar(b, 'saude_instrumentos', linhas, substituir={'fonte': 'digisus'}, fonte='digisus')
    return ('digisus', True, n, f"{n} documento(s) do planejamento da saúde (fases {', '.join(lidas)})")


# ---------- CNES (unidades) ----------
def unidades(estab, tipos, ibge6):
    out = []
    for e in estab:
        cn = str(e.get('codigo_cnes') or '').strip()
        if not cn:
            continue
        end = ', '.join(x for x in (_txt(e.get('endereco_estabelecimento'), 120), _txt(e.get('numero_estabelecimento'), 20)) if x)
        cep = re.sub(r'\D', '', str(e.get('codigo_cep_estabelecimento') or ''))
        out.append(dict(chave=f'cnes:{cn}', fonte='cnes', ano=config.hoje().year, cnes=cn.zfill(7),
                        nome=_txt(e.get('nome_fantasia') or e.get('nome_razao_social'), 200).title(),
                        tipo=_txt(tipos.get(e.get('codigo_tipo_unidade')) or '', 120).capitalize(),
                        esfera=_txt(e.get('descricao_esfera_administrativa'), 40).capitalize(),
                        endereco=end.title() + (f" — {_txt(e.get('bairro_estabelecimento'), 60).title()}" if e.get('bairro_estabelecimento') else '') + (f' — CEP {cep[:5]}-{cep[5:]}' if len(cep) == 8 else ''),
                        telefone=_txt(e.get('numero_telefone_estabelecimento'), 40), email=_txt(e.get('endereco_email_estabelecimento'), 120).lower(),
                        turno=_txt(e.get('descricao_turno_atendimento'), 160).capitalize(),
                        url=f'https://cnes.datasus.gov.br/pages/estabelecimentos/ficha/index.jsp?coUnidade={ibge6}{cn.zfill(7)}'))
    return out


def cnes(b, ibge):
    ibge6 = ibge[:6]
    tipos = {t['codigo_tipo_unidade']: t['descricao_tipo_unidade'] for t in (buscar(FONTE, API + 'cnes/tipounidades') or {}).get('tipos_unidade', [])}
    estab, off = [], 0
    while off < 2000:
        d = buscar(FONTE, API + 'cnes/estabelecimentos', {'codigo_municipio': ibge6, 'limit': 20, 'offset': off})
        xs = (d or {}).get('estabelecimentos') or []
        estab += xs
        if len(xs) < 20:
            break
        off += 20
    linhas = unidades(estab, tipos, ibge6)
    if not linhas:
        return ('cnes', False, 0, 'o CNES não devolveu unidades do município')
    n = gravar(b, 'saude_unidades', linhas, substituir={'fonte': 'cnes'}, fonte='cnes')
    return ('cnes', True, n, f'{n} unidade(s) de saúde no CNES')


# ---------- estoque de medicamentos (BNAFAR) ----------
def estoque_linhas(regs):
    """Soma os lotes de cada medicamento em cada unidade; guarda a validade mais próxima."""
    ag = {}
    for r in regs:
        cat = _txt(r.get('codigo_catmat'), 40)
        if not cat:
            continue
        cn = str(r.get('codigo_cnes') or '0')
        k = (cn, cat)
        pos, val = _data(r.get('data_posicao_estoque')), _data(r.get('data_validade'))
        x = ag.get(k)
        if not x:
            uni = _txt(r.get('nome_fantasia') or r.get('razao_social'), 160).title() or ('Central de abastecimento farmacêutico' if cn == '0' else f'CNES {cn}')
            x = ag[k] = dict(chave=f'bnafar:{cn}:{cat}', fonte='bnafar', ano=(pos or config.hoje()).year, posicao=pos, cnes=cn, unidade=uni, catmat=cat,
                             produto=_txt(r.get('descricao_produto'), 300), programa=_txt(r.get('descricao_programa_saude'), 80).capitalize(), quantidade=0.0, validade=None)
        try:
            x['quantidade'] += float(r.get('quantidade_estoque') or 0)
        except (TypeError, ValueError):
            pass
        if pos and (not x['posicao'] or pos > x['posicao']):
            x['posicao'] = pos
        if val and (not x['validade'] or val < x['validade']):
            x['validade'] = val
    return list(ag.values())


def estoque(b, ibge):
    regs, off = [], 0
    while off < 100000:
        d = buscar(FONTE, API + 'daf/estoque-medicamentos-bnafar-horus', {'codigo_municipio': ibge[:6], 'limit': 1000, 'offset': off})
        xs = [x for x in ((d or {}).get('parametros') or []) if str(x.get('codigo_municipio')) == ibge[:6]]
        regs += xs
        if len((d or {}).get('parametros') or []) < 1000:
            break
        off += 1000
    linhas = estoque_linhas(regs)
    if not linhas:
        return ('estoque', True, 0, 'nenhum estoque do município na base nacional (BNAFAR): a página fica pronta e mostra os dados quando o município enviar')
    n = gravar(b, 'saude_estoque', linhas, substituir={'fonte': 'bnafar'}, fonte='bnafar')
    return ('estoque', True, n, f"{n} medicamento(s) em estoque, posição de {max(l['posicao'] for l in linhas if l['posicao']):%d/%m/%Y}" if any(l['posicao'] for l in linhas) else f'{n} medicamento(s) em estoque')


def coletar(orgao, p, hoje=None):
    if orgao['tipo'] != 'executivo':
        return [('saude', True, 0, 'na Câmara não se aplica')]
    ibge = re.sub(r'\D', '', str(p.get('ibge') or orgao.get('ibge') or ''))
    if len(ibge) < 6:
        return [('saude', False, 0, 'informe o código IBGE do município')]
    b, res = orgao['banco'], []
    for nome, fn in (('digisus', digisus), ('cnes', cnes), ('estoque', estoque)):
        try:
            res.append(fn(b, ibge))
        except Exception as e:
            res.append((nome, False, 0, f'{type(e).__name__}: {e}'[:300]))
    return res
