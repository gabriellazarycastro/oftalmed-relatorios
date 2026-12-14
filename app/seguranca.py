"""Login, perfis, sessões e registro de acessos (auditoria)."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

SESSAO_HORAS = 8
MAX_TENTATIVAS = 5
BLOQUEIO_MIN = 15

# O que cada perfil pode VER (relatórios) e LANÇAR. Checado no servidor.
PERFIS = {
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
    "diretoria": "Diretoria", "financeiro": "Financeiro", "faturamento": "Faturamento de convênios",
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


def criar_usuario(con, login, nome, perfil, senha):
    if perfil not in PERFIS:
        raise ValueError(f"Perfil inválido: {perfil}")
    if len(senha) < 10:
        raise ValueError("A senha precisa ter pelo menos 10 caracteres")
    con.execute("INSERT OR REPLACE INTO usuarios (login,nome,perfil,senha_hash) VALUES (?,?,?,?)",
                (login, nome, perfil, hash_senha(senha)))
    con.commit()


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
    row = con.execute("""SELECT u.login, u.nome, u.perfil FROM sessoes s JOIN usuarios u ON u.login=s.login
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
