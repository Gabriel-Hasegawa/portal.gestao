"""Política de backup (08/12/2026): um backup completo a cada N dias, incremental diário e a cada atualização, e guarda os M
últimos completos (com os seus incrementais). Configurada no console da gestão (Backup), guardada na tabela backup_politica
da plataforma e entregue aos nós junto com as licenças (o nó grava no banco local). Quem executa é o deploy/backup.sh."""
from . import db

PADRAO = {'dias_completo': 30, 'completos': 3}
LIMITES = {'dias_completo': (1, 365), 'completos': (1, 12)}


def atual(banco=None):
    banco = banco or db.LOCAL  # na gestão, LOCAL é a plataforma
    try:
        r = db.um(banco, 'SELECT * FROM backup_politica WHERE id=1')
    except Exception:  # banco ainda sem a migração
        r = None
    if not r:
        return dict(PADRAO, atualizado_em=None, atualizado_por='')
    return {'dias_completo': r['dias_completo'], 'completos': r['completos'], 'atualizado_em': r['atualizado_em'], 'atualizado_por': r['atualizado_por']}


def validar(f):
    """(valores, erros) a partir do formulário ou do JSON recebido."""
    out, erros = {}, []
    for k, (lo, hi) in LIMITES.items():
        try:
            v = int(str(f.get(k, '')).strip())
        except ValueError:
            v = None
        if v is None or not lo <= v <= hi:
            erros.append({'dias_completo': f'Dias entre backups completos: de {lo} a {hi}.', 'completos': f'Completos guardados: de {lo} a {hi}.'}[k])
        else:
            out[k] = v
    return out, erros


def salvar(d, quem, banco=None):
    db.exe(banco or db.LOCAL, """INSERT INTO backup_politica (id, dias_completo, completos, atualizado_em, atualizado_por) VALUES (1,%s,%s,now(),%s)
                                 ON CONFLICT (id) DO UPDATE SET dias_completo=EXCLUDED.dias_completo, completos=EXCLUDED.completos,
                                 atualizado_em=now(), atualizado_por=EXCLUDED.atualizado_por""", (d['dias_completo'], d['completos'], quem[:120]))


def para_no():
    """O que a gestão entrega aos nós (na resposta das licenças)."""
    p = atual(db.PLATAFORMA)
    return {'dias_completo': p['dias_completo'], 'completos': p['completos']}


def guardar_no(d):
    """(nó) Grava a política recebida da gestão, se for válida e diferente da atual. Devolve True se mudou."""
    v, erros = validar(d or {})
    if erros:
        return False
    a = atual()
    if a['atualizado_em'] and all(a[k] == v[k] for k in v):
        return False
    salvar(v, 'gestão')
    return True
