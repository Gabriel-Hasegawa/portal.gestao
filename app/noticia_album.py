"""Mini álbum da notícia (16/12/2026): até 10 fotos que compõem a notícia e formam, sozinhas, um álbum em Fotos e vídeos.
O álbum tem o título e o resumo da notícia, a capa da notícia como capa e é publicado (ou tirado do ar) junto com ela."""
from . import db

MAX = 10
LICENCA = 'Uso institucional (cedida ao órgão)'

def album_de(b, cid):
    return db.um(b, 'SELECT * FROM albuns WHERE conteudo_id=%s', (cid,)) if cid else None

def fotos_noticia(b, cid):
    """Fotos do mini álbum (sem a capa da notícia), na ordem de envio."""
    a = album_de(b, cid)
    return db.todos(b, 'SELECT * FROM album_fotos WHERE album_id=%s AND NOT capa_noticia ORDER BY ordem, id', (a['id'],)) if a else []

def sincronizar(b, cid, autor='', novos=(), remover=(), credito=''):
    """Cria, atualiza ou apaga o álbum da notícia. Sem fotos no mini álbum, não há álbum."""
    c = db.um(b, 'SELECT * FROM conteudos WHERE id=%s', (cid,))
    if not c:
        return
    a = album_de(b, cid)
    if a and remover:
        db.exe(b, 'DELETE FROM album_fotos WHERE album_id=%s AND NOT capa_noticia AND id = ANY(%s)', (a['id'], list(remover)))
    if not a and not novos:
        return
    titulo = c['titulo'] or 'Notícia'
    if not a:
        a = db.exe(b, '''INSERT INTO albuns (titulo, descricao, publicado, autor, conteudo_id) VALUES (%s,%s,FALSE,%s,%s) RETURNING *''',
                   (titulo[:160], (c['resumo'] or '')[:2000], autor or c.get('autor') or '', cid))
    aid = a['id']
    base = (db.um(b, 'SELECT count(*) AS n FROM album_fotos WHERE album_id=%s', (aid,)) or {}).get('n', 0)
    for i, url in enumerate(novos):
        db.exe(b, '''INSERT INTO album_fotos (album_id, url, credito, licenca, alt, ordem, principal, capa_noticia)
                     VALUES (%s,%s,%s,%s,%s,%s,FALSE,FALSE)''', (aid, url, (credito or '')[:200], LICENCA, f'Foto da notícia: {titulo}'[:300], 100 + base + i))
    if not db.um(b, 'SELECT 1 FROM album_fotos WHERE album_id=%s AND NOT capa_noticia', (aid,)):
        db.exe(b, 'DELETE FROM albuns WHERE id=%s', (aid,))
        return
    capa = c['imagem'] if (c['imagem'] or '').startswith('/') else ''
    db.exe(b, 'DELETE FROM album_fotos WHERE album_id=%s AND capa_noticia AND url<>%s', (aid, capa))
    if capa and not db.um(b, 'SELECT 1 FROM album_fotos WHERE album_id=%s AND capa_noticia', (aid,)):
        db.exe(b, '''INSERT INTO album_fotos (album_id, url, licenca, alt, ordem, principal, capa_noticia) VALUES (%s,%s,%s,%s,0,TRUE,TRUE)''',
               (aid, capa, LICENCA, ((c.get('imagem_alt') or '') if len(c.get('imagem_alt') or '') >= 5 else f'Capa da notícia: {titulo}')[:300]))
    elif capa:
        db.exe(b, 'UPDATE album_fotos SET alt=%s WHERE album_id=%s AND capa_noticia', (((c.get('imagem_alt') or '') if len(c.get('imagem_alt') or '') >= 5 else f'Capa da notícia: {titulo}')[:300], aid))
    pri = db.um(b, 'SELECT id FROM album_fotos WHERE album_id=%s ORDER BY capa_noticia DESC, ordem, id LIMIT 1', (aid,))
    db.exe(b, 'UPDATE album_fotos SET principal=(id=%s) WHERE album_id=%s', (pri['id'], aid))
    pub = c['situacao'] == 'publicado' and c['tipo'] == 'Notícia'
    db.exe(b, 'UPDATE albuns SET titulo=%s, descricao=%s, publicado=%s, aguarda_aprovacao=FALSE, secretaria_id=%s, destaque_ordem=%s, destaque_ate=%s, destaque_em=%s WHERE id=%s',
           (titulo[:160], (c['resumo'] or '')[:2000], pub, c.get('secretaria_id'), c.get('destaque_ordem') or 0, c.get('destaque_ate'), c.get('destaque_em'), aid))

def galeria(b, c):
    """Fotos do mini álbum para a página da notícia (mesmas regras do portal: autorização de imagem, defeso)."""
    a = db.um(b, 'SELECT * FROM albuns WHERE conteudo_id=%s AND publicado', (c['id'],))
    if not a:
        return None
    from .portal_fase9 import fotos_publicas, com_alt
    fs = com_alt([x for x in fotos_publicas(b, a) if not x.get('capa_noticia')], a)
    return dict(album=a, fotos=fs) if fs else None
