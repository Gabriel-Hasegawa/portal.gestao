"""Erros com mensagem clara (07/12/2026): em vez de "Internal Server Error", diz o que deu errado, em qual campo, e dá um
código para a DTIC achar o erro no log (docker compose logs app | grep ERRO-<código>).

- Erro do banco ao salvar (campo vazio, longo demais, repetido, fora do formato): volta para a tela de onde veio, com a
  mensagem no aviso de cima (como os outros "Não salvo: ..."). Sem tela de origem, mostra uma página com a mensagem.
- Qualquer outro erro: página "Não foi possível concluir" com o código; o detalhe técnico fica só no log."""
import secrets, traceback
from urllib.parse import urlsplit
from fastapi import Request
from fastapi.responses import HTMLResponse
import psycopg

TABELAS = {'unidade_dirigentes': 'Responsável da unidade', 'secretarias': 'Unidade', 'unidade_midias': 'Fotos e vídeos da unidade',
           'unidade_perguntas': 'Perguntas frequentes', 'usuarios': 'Usuário', 'conteudos': 'Página ou notícia', 'servicos': 'Serviço',
           'legislacao': 'Ato da legislação', 'licitacoes': 'Licitação', 'contratos': 'Contrato', 'licitacao_anexos': 'Documento da licitação',
           'contrato_anexos': 'Documento do contrato', 'albuns': 'Álbum', 'config': 'Configuração', 'esic_pedidos': 'Pedido de e-SIC',
           'ouvidoria': 'Manifestação da ouvidoria', 'comunicados': 'Comunicado', 'diario_edicoes': 'Edição do Diário'}
CAMPOS = {'nome': 'Nome', 'cargo': 'Cargo', 'email': 'E-mail', 'telefone': 'Telefone', 'titulo': 'Título', 'slug': 'Endereço (slug)',
          'sigla': 'Sigla', 'tipo': 'Tipo', 'ato': 'Ato de nomeação', 'url': 'Endereço (link)', 'resumo': 'Resumo', 'numero': 'Número',
          'objeto': 'Objeto', 'data': 'Data', 'inicio': 'Início', 'fim': 'Fim', 'valor': 'Valor', 'pergunta': 'Pergunta', 'resposta': 'Resposta',
          'endereco': 'Endereço', 'site': 'Site', 'whatsapp': 'WhatsApp', 'cpf': 'CPF', 'senha_hash': 'Senha', 'perfil': 'Perfil', 'situacao': 'Situação'}

def _rotulo_campo(c):
    return CAMPOS.get(c, (c or '').replace('_', ' ').capitalize())

def _coluna_da_regra(regra, tabela):
    """'unidade_dirigentes_cargo_check' -> 'cargo'."""
    r = regra or ''
    for suf in ('_check', '_key', '_fkey', '_not_null'):
        if r.endswith(suf):
            r = r[:-len(suf)]
            break
    if tabela and r.startswith(tabela + '_'):
        r = r[len(tabela) + 1:]
    return r

def traduzir(exc):
    """Mensagem em português para um erro do banco: onde (tela/registro), qual campo e o que fazer."""
    d = getattr(exc, 'diag', None)
    tabela = getattr(d, 'table_name', None) or ''
    regra = getattr(d, 'constraint_name', None) or ''
    coluna = getattr(d, 'column_name', None) or _coluna_da_regra(regra, tabela)
    onde = TABELAS.get(tabela, (tabela or 'registro').replace('_', ' ').capitalize())
    campo = _rotulo_campo(coluna) if coluna else ''
    q = f'{onde}: o campo “{campo}”' if campo else onde + ':'
    if isinstance(exc, psycopg.errors.NotNullViolation):
        return f'{q} é obrigatório. Preencha e salve de novo.'
    if isinstance(exc, psycopg.errors.CheckViolation):
        return f'{q} está vazio, curto ou longo demais, ou fora do formato aceito. Confira o que foi digitado e salve de novo.'
    if isinstance(exc, psycopg.errors.UniqueViolation):
        return f'{q} já existe em outro registro. Use outro valor.' if campo else f'{onde}: já existe um registro igual.'
    if isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return f'{onde}: este registro está ligado a outro (ou depende de um que não existe mais). Desfaça a ligação antes.'
    if isinstance(exc, psycopg.errors.StringDataRightTruncation):
        return f'{q} tem texto longo demais. Encurte e salve de novo.' if campo else f'{onde}: texto longo demais. Encurte e salve de novo.'
    if isinstance(exc, psycopg.errors.InvalidDatetimeFormat) or isinstance(exc, psycopg.errors.DatetimeFieldOverflow):
        return f'{onde}: data inválida. Use dia/mês/ano válidos.'
    if isinstance(exc, psycopg.errors.NumericValueOutOfRange) or isinstance(exc, psycopg.errors.InvalidTextRepresentation):
        return f'{onde}: número ou valor em formato inválido.'
    return f'{onde}: o banco de dados recusou a gravação.'

def _codigo():
    return secrets.token_hex(3).upper()

def _pagina(titulo, msg, codigo, status):
    html = (f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{titulo}</title>'
            f'<body style="font-family:system-ui;max-width:680px;margin:10vh auto;padding:0 20px;line-height:1.5"><h1 style="font-size:1.5rem">{titulo}</h1>'
            f'<p>{msg}</p><p style="color:#555">Código do erro: <strong>{codigo}</strong>. Se precisar de ajuda, envie este código à equipe de TI.</p>'
            '<p><a href="javascript:history.back()">Voltar</a> · <a href="/">Início</a></p></body></html>')
    return HTMLResponse(html, status_code=status)

def _volta(request):
    """Endereço da tela de onde veio o formulário (mesmo site), para voltar com a mensagem."""
    ref = request.headers.get('referer') or ''
    if request.method != 'POST' or not ref:
        return ''
    p = urlsplit(ref)
    if p.netloc and p.netloc != request.headers.get('host', ''):
        return ''
    return (p.path or '/') + (f'?{p.query}' if p.query else '')

async def erro_banco(request: Request, exc: Exception):
    codigo = _codigo()
    msg = traduzir(exc)
    print(f'ERRO-{codigo} {request.method} {request.url.path}: {type(exc).__name__}: {str(exc).strip()[:500]}', flush=True)
    traceback.print_exception(exc)
    volta = _volta(request)
    if volta and 'session' in request.scope:
        from .web import ir
        return ir(volta, f'Não salvo: {msg} (código {codigo})', request)
    return _pagina('Não foi possível salvar', msg, codigo, 400)

async def erro_geral(request: Request, exc: Exception):
    codigo = _codigo()
    print(f'ERRO-{codigo} {request.method} {request.url.path}: {type(exc).__name__}: {str(exc).strip()[:500]}', flush=True)
    return _pagina('Não foi possível concluir', 'Aconteceu um erro inesperado nesta operação. Nada foi perdido do que já estava salvo; tente de novo em instantes.', codigo, 500)
