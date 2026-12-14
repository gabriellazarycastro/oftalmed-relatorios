"""Login, perfis, sessões e registro de acessos (auditoria)."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

SESSAO_HORAS = 8
MAX_TENTATIVAS = 5
BLOQUEIO_MIN = 15

# O que cada perfil pode VER (relatórios) e LANÇAR. Checado no servidor.
_VER_TUDO = {"geral", "faturamento", "repasse", "atendimentos", "exames", "cirurgias", "cirurgias_valores",
             "recebimentos", "lentes", "lio", "auditoria"}

PERFIS = {
    "administrador": {"ver": _VER_TUDO | {"usuarios"},
                      "lancar": {"recebimentos", "lentes", "lio", "conciliar", "usuarios"}},
    "diretoria":   {"ver": {"geral", "faturamento", "repasse", "atendimentos", "exames", "cirurgias",
                            "cirurgias_valores", "recebimentos", "lentes", "lio", "auditoria"},
                    "lancar": {"recebimentos", "lentes", "lio", "conciliar"}},
    "financeiro":  {"ver": {"geral", "faturamento", "repasse", "atendimentos", "exames", "cirurgias",
                            "cirurgias_valores", "recebimentos", "lentes", "lio"},
                    "lancar": {"recebimentos", "conciliar"}},
    "faturamento": {"ver": {"faturamento", "atendimentos", "exames"}, "lancar": set()},
    "cirurgias":   {"ver": {"cirurgias", "recebimentos_proprios", "lio"}, "lancar": {"recebimentos", "lio"}},
    "lentes":      {"ver": {"lentes"}, "lancar": {"lentes"}},
}

ROTULOS_PERFIL = {
    "administrador": "Administrador", "diretoria": "Diretoria", "financeiro": "Financeiro", "faturamento": "Faturamento de convênios",
    "cirurgias": "Cirurgias", "lentes": "Lentes de contato",
}


def _agora():
    return datetime.now()


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1)
    return f"scrypt${sal.hex()}${h.hex()}"


def conferir_senha(senha: str, guardado: str) -> bool:
    try:
        _, sal, h = guardado.split("$")
    except ValueError:
        return False
    calc = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=2**14, r=8, p=1)
    return hmac.compare_digest(calc.hex(), h)


LOGIN_VALIDO = re.compile(r"^[a-z0-9._-]{3,30}$")


def validar_senha(senha: str, login: str = ""):
    """Política mínima: 10+ caracteres, com letra e número, diferente do login."""
    if len(senha) < 10:
        raise ValueError("A senha precisa ter pelo menos 10 caracteres")
    if not re.search(r"[A-Za-zÀ-ÿ]", senha) or not re.search(r"\d", senha):
        raise ValueError("A senha precisa ter letras e números")
    if login and login.lower() in senha.lower():
        raise ValueError("A senha não pode conter o login")


def gerar_senha_temporaria() -> str:
    """Senha aleatória legível (sem 0/O, 1/l) para entregar ao usuário; ele troca no 1º acesso."""
    alfabeto = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        s = "".join(secrets.choice(alfabeto) for _ in range(12))
        if re.search(r"\d", s) and re.search(r"[A-Za-z]", s):
            return s


def criar_usuario(con, login, nome, perfil, senha, trocar_senha=False, substituir=True):
    login = (login or "").strip().lower()
    if not LOGIN_VALIDO.match(login):
        raise ValueError("Login inválido: use 3 a 30 letras minúsculas, números, ponto, hífen ou sublinhado")
    if perfil not in PERFIS:
        raise ValueError(f"Perfil inválido: {perfil}")
    nome = (nome or "").strip()[:80]
    if not nome:
        raise ValueError("Informe o nome")
    validar_senha(senha, login)
    if not substituir and con.execute("SELECT 1 FROM usuarios WHERE login=?", (login,)).fetchone():
        raise ValueError("Já existe um usuário com esse login")
    con.execute("INSERT OR REPLACE INTO usuarios (login,nome,perfil,senha_hash,trocar_senha) VALUES (?,?,?,?,?)",
                (login, nome, perfil, hash_senha(senha), 1 if trocar_senha else 0))
    con.commit()
    return login


def redefinir_senha(con, login):
    """Administrador redefine: gera senha temporária, encerra sessões e exige troca no próximo acesso."""
    if not con.execute("SELECT 1 FROM usuarios WHERE login=?", (login,)).fetchone():
        raise ValueError("Usuário não encontrado")
    nova = gerar_senha_temporaria()
    con.execute("""UPDATE usuarios SET senha_hash=?, trocar_senha=1, tentativas_falhas=0, bloqueado_ate=NULL
                   WHERE login=?""", (hash_senha(nova), login))
    con.execute("DELETE FROM sessoes WHERE login=?", (login,))
    con.commit()
    return nova


def trocar_propria_senha(con, login, atual, nova):
    u = con.execute("SELECT senha_hash FROM usuarios WHERE login=?", (login,)).fetchone()
    if not u or not conferir_senha(atual, u["senha_hash"]):
        raise ValueError("Senha atual incorreta")
    if atual == nova:
        raise ValueError("A nova senha precisa ser diferente da atual")
    validar_senha(nova, login)
    con.execute("UPDATE usuarios SET senha_hash=?, trocar_senha=0 WHERE login=?", (hash_senha(nova), login))
    con.commit()


def administradores_ativos(con):
    return con.execute("SELECT COUNT(*) FROM usuarios WHERE perfil='administrador' AND ativo=1").fetchone()[0]


def listar_usuarios(con):
    agora = _agora().isoformat()
    return [{**dict(r), "bloqueado": bool(r["bloqueado_ate"] and r["bloqueado_ate"] > agora)}
            for r in con.execute("""SELECT u.login, u.nome, u.perfil, u.ativo, u.trocar_senha, u.bloqueado_ate,
                   (SELECT MAX(ts) FROM auditoria a WHERE a.login=u.login AND a.acao='login') ultimo_acesso
                   FROM usuarios u ORDER BY u.ativo DESC, u.perfil, u.login""")]


def auditar(con, login, acao, recurso=None, ip=None, detalhe=None):
    con.execute("INSERT INTO auditoria (ts,login,acao,recurso,ip,detalhe) VALUES (?,?,?,?,?,?)",
                (_agora().isoformat(timespec="seconds"), login, acao, recurso, ip, detalhe))
    con.commit()


def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(con, usuario, senha, ip=None):
    """Retorna token de sessão ou None. Bloqueia após tentativas erradas."""
    u = con.execute("SELECT * FROM usuarios WHERE login=? AND ativo=1", (usuario,)).fetchone()
    if u and u["bloqueado_ate"] and u["bloqueado_ate"] > _agora().isoformat():
        auditar(con, usuario, "login_bloqueado", ip=ip)
        return None
    if not u or not conferir_senha(senha, u["senha_hash"]):
        if u:
            falhas = u["tentativas_falhas"] + 1
            bloq = (_agora() + timedelta(minutes=BLOQUEIO_MIN)).isoformat() if falhas >= MAX_TENTATIVAS else None
            con.execute("UPDATE usuarios SET tentativas_falhas=?, bloqueado_ate=? WHERE login=?",
                        (0 if bloq else falhas, bloq, usuario))
        auditar(con, usuario, "login_falhou", ip=ip)
        return None
    con.execute("UPDATE usuarios SET tentativas_falhas=0, bloqueado_ate=NULL WHERE login=?", (usuario,))
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO sessoes VALUES (?,?,?)",
                (_hash_token(token), usuario, (_agora() + timedelta(hours=SESSAO_HORAS)).isoformat()))
    con.execute("DELETE FROM sessoes WHERE expira_em < ?", (_agora().isoformat(),))
    auditar(con, usuario, "login", ip=ip)
    return token


def usuario_da_sessao(con, token):
    if not token:
        return None
    row = con.execute("""SELECT u.login, u.nome, u.perfil, u.trocar_senha FROM sessoes s JOIN usuarios u ON u.login=s.login
                         WHERE s.token_hash=? AND s.expira_em > ? AND u.ativo=1""",
                      (_hash_token(token), _agora().isoformat())).fetchone()
    return dict(row) if row else None


def logout(con, token):
    con.execute("DELETE FROM sessoes WHERE token_hash=?", (_hash_token(token),))
    con.commit()


def pode_ver(perfil, recurso):
    return recurso in PERFIS.get(perfil, {}).get("ver", set())


def pode_lancar(perfil, recurso):
    return recurso in PERFIS.get(perfil, {}).get("lancar", set())


def garantir_administrador(con):
    """Se não houver administrador ativo, cria o usuário 'admin' com senha temporária aleatória.
    Retorna a senha (para mostrar UMA vez no terminal) ou None se já existe administrador."""
    if administradores_ativos(con):
        return None
    senha = gerar_senha_temporaria()
    criar_usuario(con, "admin", "Administrador", "administrador", senha, trocar_senha=True)
    auditar(con, "sistema", "criou_usuario", "admin", detalhe="administrador inicial")
    return senha
