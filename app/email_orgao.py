"""E-mail do portal (03/12/2026): UM servidor SMTP por órgão, para todos os serviços que mandam e-mail
(e-SIC, Ouvidoria e os que vierem). Não há SMTP por serviço: o serviço só aparece no nome do remetente
("Câmara de Borá — Ouvidoria") e no assunto, com o mesmo endereço.
- Sem SMTP próprio, o órgão da instalação principal usa o e-mail da plataforma (console → E-mail de saída);
  num nó, as mensagens esperam na fila até o SMTP do portal ser configurado.
- A senha fica CIFRADA com a CHAVE_CREDENCIAIS; nenhuma tela nem registro a devolve."""
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from . import config, db

TABELA = 'smtp_portal'


def atual(b):
    r = db.um(b, f'SELECT * FROM {TABELA} WHERE id=1')
    if not r:
        return None
    d = {k: r[k] for k in ('servidor', 'porta', 'seguranca', 'usuario', 'remetente', 'remetente_nome', 'atualizado_em', 'atualizado_por', 'teste_em', 'teste_resultado')}
    d['tem_senha'] = bool(r['senha_cifrada'])
    return d


def salvar(b, f, quem):
    from . import email_saida as EM, credenciais
    d, erros = EM.validar(f)
    if erros:
        return ' '.join(erros)
    ant = db.um(b, f'SELECT senha_cifrada FROM {TABELA} WHERE id=1')
    try:
        cif = credenciais._fernet().encrypt(d['senha'].encode()).decode() if d['senha'] else (ant or {}).get('senha_cifrada', '')
    except credenciais.SemChave:
        return 'Não gravado: falta a CHAVE_CREDENCIAIS da instalação (ela cifra a senha do SMTP). Peça à equipe técnica.'
    db.exe(b, f"""INSERT INTO {TABELA} (id, servidor, porta, seguranca, usuario, senha_cifrada, remetente, remetente_nome, atualizado_em, atualizado_por)
                 VALUES (1,%s,%s,%s,%s,%s,%s,%s,now(),%s) ON CONFLICT (id) DO UPDATE SET servidor=EXCLUDED.servidor, porta=EXCLUDED.porta, seguranca=EXCLUDED.seguranca,
                 usuario=EXCLUDED.usuario, senha_cifrada=EXCLUDED.senha_cifrada, remetente=EXCLUDED.remetente, remetente_nome=EXCLUDED.remetente_nome,
                 atualizado_em=now(), atualizado_por=EXCLUDED.atualizado_por, teste_em=NULL, teste_resultado=''""",
           (d['servidor'], d['porta'], d['seguranca'], d['usuario'], cif, d['remetente'], d['remetente_nome'], quem))
    return None


def remover(b):
    db.exe(b, f'DELETE FROM {TABELA} WHERE id=1')


def plataforma_disponivel():
    return config.PAPEL != 'no' and db.LOCAL == db.PLATAFORMA and bool(db.um(db.PLATAFORMA, 'SELECT 1 x FROM email_saida WHERE id=1'))


def via(b, nome_orgao=''):
    """Função de envio (para, assunto, texto, servico='') e o nome do caminho, ou (None, motivo)."""
    from . import email_saida as EM
    r = db.um(b, f'SELECT * FROM {TABELA} WHERE id=1')
    if r:
        def proprio(para, assunto, texto, servico=''):
            base = r['remetente_nome'] or nome_orgao or r['remetente']
            msg = EmailMessage()
            msg['From'] = formataddr((f'{base} — {servico}' if servico else base, r['remetente']))
            msg['To'] = para; msg['Subject'] = assunto
            msg['Message-ID'] = make_msgid(domain=r['remetente'].split('@')[1])
            msg.set_content(texto)
            try:
                EM._smtp_enviar(r, EM._senha(r), msg)
            except EM.NaoConfigurado as e:
                raise RuntimeError(str(e)) from None
            except Exception as e:  # mensagem sem segredos: só o tipo do erro
                raise RuntimeError(f'falha no SMTP do portal ({type(e).__name__})') from None
        return proprio, 'SMTP do portal'
    if plataforma_disponivel():
        def plataforma(para, assunto, texto, servico=''):
            EM.enviar(para, assunto, texto, nome=(f'{nome_orgao} — {servico}' if servico else nome_orgao) or None)
        return plataforma, 'e-mail da plataforma'
    return None, 'aguardando: configure o SMTP em Administração → E-mail do portal'


def testar(o, para, quem):
    from .atendimento import EMAIL
    b = o['banco']
    if not EMAIL.match(para or ''):
        return 'Informe um e-mail válido para o teste.'
    envia, nome = via(b, o['nome'])
    if not envia:
        res = 'falhou: ' + nome
    else:
        try:
            envia(para, f"Teste do e-mail do portal — {o['nome']}",
                  f"Se chegou, o e-mail do portal está funcionando. Ele é usado pelo e-SIC, pela Ouvidoria e pelos demais serviços que enviam e-mail.\n\n—\n{o['nome']}\nhttps://{o['dominio']}")
            res = f'enviado para {para} ({nome})'
        except Exception as e:
            res = f'falhou: {e}'
    db.exe(b, f'UPDATE {TABELA} SET teste_em=now(), teste_resultado=%s WHERE id=1', (res[:300],))
    return res
