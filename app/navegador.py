"""Roda o sistema DENTRO DO NAVEGADOR (Pyodide), para o site de teste.

O painel chama `requisicao(...)` em vez de fazer uma chamada HTTP; a requisição
passa pelo MESMO código do servidor (app/servidor.py): mesmas rotas, permissões,
validações e auditoria. Só não há rede: tudo fica no navegador de quem testa.
"""
import io
import json
from datetime import date, timedelta
from email.message import Message

from . import db, seed, seguranca as S, servidor

_estado = {}


def iniciar(caminho_db="/dados/relatorios.db", dias=150):
    """Abre (ou cria) a base. Na primeira vez gera os dados de exemplo e o admin.
    Retorna JSON com a senha temporária do admin enquanto ele não a trocar."""
    con = db.conectar(caminho_db)
    db.criar_schema(con)
    criou = False
    if not con.execute("SELECT COUNT(*) FROM atendimentos").fetchone()[0]:
        hoje = date.today()
        seed.popular(con, inicio=hoje - timedelta(days=dias), fim=hoje)
        criou = True
    senha = S.garantir_administrador(con)
    if senha:
        # Só no site de teste: guarda a senha inicial para exibir na tela de login até ser trocada.
        con.execute("CREATE TABLE IF NOT EXISTS teste_senha_inicial (login TEXT PRIMARY KEY, senha TEXT)")
        con.execute("INSERT OR REPLACE INTO teste_senha_inicial VALUES ('admin', ?)", (senha,))
        con.commit()
    servidor._con = con
    _estado["con"] = con
    return json.dumps({"criou_dados": criou})


def senha_inicial_admin():
    """Senha temporária do admin, se ele ainda não fez o primeiro acesso."""
    con = _estado["con"]
    try:
        r = con.execute("""SELECT t.senha FROM teste_senha_inicial t JOIN usuarios u ON u.login=t.login
                           WHERE u.trocar_senha=1 AND u.ativo=1""").fetchone()
    except Exception:
        return None
    if not r:
        return None
    u = con.execute("SELECT senha_hash FROM usuarios WHERE login='admin'").fetchone()
    return r[0] if u and S.conferir_senha(r[0], u[0]) else None


def requisicao(metodo, caminho, corpo="", cookie=""):
    h = servidor.Handler.__new__(servidor.Handler)
    dados = (corpo or "").encode()
    cab = Message()
    cab["Content-Type"] = "application/json"
    cab["Content-Length"] = str(len(dados))
    cab["X-Oftalmed"] = "1"
    if cookie:
        cab["Cookie"] = cookie
    h.headers = cab
    h.command, h.path = metodo, caminho
    h.request_version = "HTTP/1.1"
    h.requestline = f"{metodo} {caminho} HTTP/1.1"
    h.client_address = ("navegador", 0)
    h.rfile, h.wfile = io.BytesIO(dados), io.BytesIO()
    h.close_connection = True
    (h.do_POST if metodo == "POST" else h.do_GET)()
    bruto = h.wfile.getvalue()
    cabecalho, _, corpo_resp = bruto.partition(b"\r\n\r\n")
    linhas = cabecalho.decode("latin-1").split("\r\n")
    status = int(linhas[0].split()[1])
    set_cookie = next((l.split(":", 1)[1].strip() for l in linhas[1:] if l.lower().startswith("set-cookie:")), None)
    return json.dumps({"status": status, "corpo": corpo_resp.decode("utf-8"), "set_cookie": set_cookie})
