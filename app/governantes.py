"""Prefeito(a), vice-prefeito(a), chefe de gabinete e galeria dos prefeitos (16/12/2026).

Um registro por mandato (ou parte dele). Atual = o mais recente cujo período inclui hoje (sem fim = em exercício).
A galeria pode ser trazida de uma página "galeria de prefeitos" do portal antigo do órgão: só a página informada e as fotos
dela, no mesmo domínio e em endereço público (mesmos cuidados da busca no portal antigo). Nada de endereço fixo no código."""
import html as H
import re
from datetime import date
from urllib.parse import urljoin
from . import config, db

CARGOS = {'prefeito': 'Prefeito(a)', 'vice': 'Vice-prefeito(a)', 'chefe_gabinete': 'Chefe de Gabinete'}
CAMPOS = 'id, cargo, nome, foto, foto_alt, partido, inicio, fim, bio, bio_html, email, telefone, ato, ato_url, origem'


def lista(b, cargo=None):
    sql = f'SELECT {CAMPOS} FROM governantes' + (' WHERE cargo=%s' if cargo else '') + ' ORDER BY inicio DESC NULLS LAST, id DESC'
    return db.todos(b, sql, (cargo,) if cargo else ())


def atual(b, cargo, hoje=None):
    hoje = hoje or config.hoje()
    return db.um(b, f'SELECT {CAMPOS} FROM governantes WHERE cargo=%s AND (inicio IS NULL OR inicio <= %s) AND (fim IS NULL OR fim >= %s) '
                    'ORDER BY inicio DESC NULLS LAST, id DESC LIMIT 1', (cargo, hoje, hoje))


def atuais(b):
    return {c: atual(b, c) for c in CARGOS}


def galeria(b):
    """Prefeitos do mais recente ao mais antigo, com a marca de quem está no cargo; os vices vêm à parte."""
    at = atual(b, 'prefeito')
    pref = lista(b, 'prefeito')
    for g in pref:
        g['atual'] = bool(at) and g['id'] == at['id']
    return pref, lista(b, 'vice')


# ---------------- importação da página "galeria de prefeitos" do portal antigo ----------------
_BLOCO = re.compile(r'<div class="gpf_prefeito">(.*?)</a>\s*</div>', re.S)
_DATA = re.compile(r'(\d{2})/(\d{2})/(\d{4})')


def _data(s):
    m = _DATA.search(s or '')
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _limpo(s):
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def ler_galeria(pagina: str, url: str):
    """[{nome, foto (url absoluta), inicio, fim, origem}] a partir do HTML da galeria. Lista vazia se o formato não for reconhecido."""
    itens = []
    for bl in _BLOCO.findall(pagina):
        nome = _limpo((re.search(r'class="gpf_nome[^"]*"[^>]*>(.*?)</div>', bl, re.S) or [None, ''])[1])
        if len(nome) < 3:
            continue
        per = (re.search(r'class="gpf_periodo_atuacao[^"]*"[^>]*>(.*?)</div>', bl, re.S) or [None, ''])[1]
        datas = [x for x in (_data(s) for s in re.findall(r'<span>([^<]*)</span>', per)) if x]
        img = re.search(r'<img[^>]+src="([^"]+)"', bl)
        link = re.search(r'<a[^>]+href="([^"]+)"', bl)
        itens.append(dict(nome=nome[:120], foto=urljoin(url, H.unescape(img.group(1))) if img else '',
                          inicio=datas[0] if datas else None, fim=datas[1] if len(datas) > 1 else None,
                          origem=urljoin(url, H.unescape(link.group(1))) if link else f'{url}#{nome}'))
    return itens


def importar(o, url, autor):
    """Traz a galeria do portal antigo. Não apaga nem altera nada que já exista; devolve a mensagem para quem importou."""
    from . import portal_antigo as PA, vitrine as VT
    b = o['banco']
    url, host = PA.validar_endereco(url, (o.get('dominio') or '',))
    pub = {}
    with PA.cliente() as c:
        try:
            _, st, tipo, dados = PA.baixar(c, url, host, 3 * 1024 * 1024, pub)
        except PA.Recusado as e:
            raise ValueError(f'não foi possível ler a página: {e}.')
        if st != 200 or 'html' not in tipo:
            raise ValueError(f'a página não abriu (código {st}).')
        itens = ler_galeria(dados.decode('utf-8', 'replace'), url)
        if not itens:
            raise ValueError('não encontrei uma galeria de prefeitos nesse endereço (formato não reconhecido). Cadastre os mandatos à mão.')
        novos = ja = sem_foto = 0
        for it in itens:
            if db.um(b, 'SELECT 1 x FROM governantes WHERE origem=%s', (it['origem'],)):
                ja += 1
                continue
            foto = ''
            if it['foto']:
                try:
                    PA.dormir(1)
                    _, st, tipo, img = PA.baixar(c, it['foto'], host, 3 * 1024 * 1024, pub)
                    foto = VT.guardar_imagem(o, img, 800) if st == 200 and img else ''
                except Exception:   # foto que não abre não impede o registro
                    foto = ''
            sem_foto += not foto
            db.exe(b, 'INSERT INTO governantes (cargo, nome, foto, foto_alt, inicio, fim, origem, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                   ('prefeito', it['nome'], foto, f"Foto de {it['nome']}" if foto else '', it['inicio'], it['fim'], it['origem'][:500], autor))
            novos += 1
    partes = [f'{novos} mandato(s) importado(s)']
    if ja:
        partes.append(f'{ja} já estava(m) cadastrado(s)')
    if sem_foto:
        partes.append(f'{sem_foto} sem foto')
    return '; '.join(partes) + '. Confira as datas e cadastre o mandato atual, se não veio.'
