"""Relatórios avulsos da Ouvidoria, do e-SIC e do Protocolo (16/12/2026).

Quando o serviço funciona em sistema de terceiros (Sistemas de terceiros), o painel não controla os pedidos: só publica
relatórios (PDF, planilha ou documento) que aparecem na página do serviço no portal. Arquivos em
DADOS_DIR/<órgão>/relatorios_atendimento/<32 hex>.<ext>, validados pelo conteúdo (mesmas regras dos anexos)."""
import secrets
from pathlib import Path
from . import config, db, anexos as AX

SERVICOS = {'esic': 'Acesso à Informação (e-SIC)', 'ouvidoria': 'Ouvidoria', 'protocolo': 'Protocolo digital'}
PORTAL = {'esic': '/e-sic', 'ouvidoria': '/ouvidoria', 'protocolo': '/protocolo'}
ACEITOS = AX.ACEITOS


def pasta(o):
    p = Path(config.DADOS_DIR) / o['slug'] / 'relatorios_atendimento'
    p.mkdir(parents=True, exist_ok=True)
    return p


def listar(b, s):
    try:
        return db.todos(b, 'SELECT * FROM relatorios_atendimento WHERE servico=%s ORDER BY ano DESC NULLS LAST, id DESC', (s,))
    except Exception:
        return []


def salvar(o, s, dados, titulo, ano, quem):
    if s not in SERVICOS:
        raise ValueError('serviço inválido')
    titulo = ' '.join((titulo or '').split())[:200]
    if len(titulo) < 3:
        raise ValueError('escreva o título do relatório')
    ext = AX.detectar(dados)
    nome = f'{secrets.token_hex(16)}.{ext}'
    (pasta(o) / nome).write_bytes(dados)
    return db.exe(o['banco'], 'INSERT INTO relatorios_atendimento (servico, titulo, ano, arquivo, ext, tamanho, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id',
                  (s, titulo, ano, nome, ext, len(dados), quem))['id']


def remover(o, rid, s):
    x = db.um(o['banco'], 'DELETE FROM relatorios_atendimento WHERE id=%s AND servico=%s RETURNING arquivo', (rid, s))
    if x:
        (pasta(o) / x['arquivo']).unlink(missing_ok=True)
    return bool(x)


def arquivo(o, nome):
    if not AX.ARQ_OK.match(nome or ''):
        return None, None
    x = db.um(o['banco'], 'SELECT ext, titulo FROM relatorios_atendimento WHERE arquivo=%s', (nome,))
    f = pasta(o) / nome
    return (f, x) if x and f.is_file() else (None, None)


def rotulo(x):
    return f"{AX.TIPOS[x['ext']][1]}, {AX.tamanho(x['tamanho']) if hasattr(AX, 'tamanho') else ''}".rstrip(', ')
