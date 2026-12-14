"""Gerencia usuários.

  python3 -m app.usuarios criar <login> "<Nome>" <perfil>   (pede a senha sem mostrar na tela)
  python3 -m app.usuarios redefinir <login>                  (gera senha temporária; troca no próximo acesso)
  python3 -m app.usuarios desativar <login>
  python3 -m app.usuarios listar
Perfis: administrador, diretoria, financeiro, faturamento, cirurgias, lentes
"""
import getpass
import sys

from . import db, seguranca as S


def main():
    con = db.conectar(); db.criar_schema(con)
    a = sys.argv[1:]
    if a[:1] == ["criar"] and len(a) == 4:
        senha = getpass.getpass("Senha (mín. 10 caracteres): ")
        if senha != getpass.getpass("Repita a senha: "):
            sys.exit("As senhas não conferem.")
        try:
            S.criar_usuario(con, a[1], a[2], a[3], senha)
        except ValueError as e:
            sys.exit(str(e))
        S.auditar(con, "admin-cli", "criou_usuario", a[1], detalhe=a[3])
        print(f"Usuário {a[1]} ({a[3]}) criado.")
    elif a[:1] == ["redefinir"] and len(a) == 2:
        nova = S.redefinir_senha(con, a[1])
        S.auditar(con, "admin-cli", "usuario_redefinir_senha", a[1])
        print(f"Senha temporária de {a[1]}: {nova}  (troca obrigatória no próximo acesso)")
    elif a[:1] == ["desativar"] and len(a) == 2:
        con.execute("UPDATE usuarios SET ativo=0 WHERE login=?", (a[1],))
        con.execute("DELETE FROM sessoes WHERE login=?", (a[1],))
        con.commit(); S.auditar(con, "admin-cli", "desativou_usuario", a[1])
        print(f"Usuário {a[1]} desativado.")
    elif a[:1] == ["listar"]:
        for u in con.execute("SELECT login, nome, perfil, ativo FROM usuarios ORDER BY perfil, login"):
            print(f"{u['login']:12} {u['perfil']:12} {'ativo' if u['ativo'] else 'INATIVO':8} {u['nome']}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
