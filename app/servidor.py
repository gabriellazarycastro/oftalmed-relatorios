"""Servidor web do painel (somente biblioteca padrão do Python).

Uso: python3 -m app.servidor [--porta 8080] [--host 127.0.0.1]

Em produção, fica atrás de um proxy reverso com HTTPS (ex.: Caddy) e com
OFTALMED_COOKIE_SEGURO=1.
"""
import json
import os
import re
import sys
import threading
from datetime import date, datetime, timedelta
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import db, regras as R, relatorios as REL, seguranca as S

ESTATICOS = Path(__file__).resolve().parent / "static"
COOKIE = "oftalmed_sessao"
COOKIE_SEGURO = os.environ.get("OFTALMED_COOKIE_SEGURO") == "1"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json",
         ".webmanifest": "application/manifest+json", ".png": "image/png"}
# Recusa textos livres que pareçam CPF ou telefone (dado pessoal não deve entrar aqui)
PADRAO_PESSOAL = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}|\(?\d{2}\)?\s?9?\d{4}-?\d{4}")

_lock = threading.Lock()
_con = None


class ErroHttp(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status, self.msg = status, msg


def _data(v, padrao):
    if not v:
        return padrao
    try:
        return date.fromisoformat(v).isoformat()
    except ValueError:
        raise ErroHttp(400, f"Data inválida: {v}")


def _num(v, nome, minimo=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ErroHttp(400, f"Valor inválido em '{nome}'")
    if minimo is not None and x < minimo:
        raise ErroHttp(400, f"'{nome}' precisa ser no mínimo {minimo}")
    return x


def _texto_livre(v):
    v = (v or "").strip()[:200]
    if PADRAO_PESSOAL.search(v):
        raise ErroHttp(400, "A descrição parece conter CPF ou telefone. Não registre dados de paciente aqui.")
    return v


class Handler(BaseHTTPRequestHandler):
    server_version = "Oftalmed"
    sys_version = ""

    # ---------- utilidades ----------
    def log_message(self, fmt, *args):  # log de acesso enxuto, sem query string
        sys.stderr.write(f"{self.address_string()} {self.command} {urlparse(self.path).path}\n")

    def _ip(self):
        return self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()

    def _token(self):
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return c[COOKIE].value if COOKIE in c else None

    def _cabecalhos_seguranca(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                         "frame-ancestors 'none'; form-action 'self'")
        if COOKIE_SEGURO:
            self.send_header("Strict-Transport-Security", "max-age=31536000")

    def _json(self, obj, status=200, extra=None):
        corpo = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._cabecalhos_seguranca()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 100_000:
            raise ErroHttp(413, "Requisição grande demais")
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            raise ErroHttp(400, "JSON inválido")

    def _usuario(self, permitir_troca_pendente=False):
        u = S.usuario_da_sessao(_con, self._token())
        if not u:
            raise ErroHttp(401, "Faça login")
        if u["trocar_senha"] and not permitir_troca_pendente:
            raise ErroHttp(403, "Troque sua senha antes de continuar")
        return u

    def _exigir_ver(self, u, recurso):
        if not S.pode_ver(u["perfil"], recurso):
            S.auditar(_con, u["login"], "acesso_negado", recurso, self._ip())
            raise ErroHttp(403, "Seu perfil não tem acesso a este relatório")

    def _exigir_lancar(self, u, recurso):
        if not S.pode_lancar(u["perfil"], recurso):
            S.auditar(_con, u["login"], "lancamento_negado", recurso, self._ip())
            raise ErroHttp(403, "Seu perfil não pode fazer este lançamento")

    # ---------- roteamento ----------
    def do_GET(self):
        self._despachar("GET")

    def do_POST(self):
        # Proteção CSRF: cookie SameSite=Strict + cabeçalho que formulários de outros sites não conseguem enviar
        if self.headers.get("X-Oftalmed") != "1":
            return self._json({"erro": "Requisição recusada"}, 403)
        self._despachar("POST")

    def _despachar(self, metodo):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            with _lock:
                if metodo == "GET" and not url.path.startswith("/api/"):
                    return self._estatico(url.path)
                rota = getattr(self, f"_{metodo.lower()}_" + url.path.strip("/").replace("/", "_")
                               .replace("-", "_").replace("api_", "", 1), None)
                m = re.match(r"^/api/(\w+)/(\d+)/(\w+)$", url.path)
                if m and metodo == "POST":
                    return self._post_item(m.group(1), int(m.group(2)), m.group(3))
                if m := re.match(r"^/api/relatorio/(\w+)$", url.path):
                    return self._relatorio(m.group(1), q)
                if not rota:
                    raise ErroHttp(404, "Não encontrado")
                return rota(q)
        except ErroHttp as e:
            self._json({"erro": e.msg}, e.status)
        except Exception as e:  # não vaza detalhes internos ao navegador
            sys.stderr.write(f"ERRO: {e!r}\n")
            self._json({"erro": "Erro interno"}, 500)

    def _estatico(self, caminho):
        caminho = "index.html" if caminho in ("", "/") else caminho.lstrip("/")
        alvo = (ESTATICOS / caminho).resolve()
        if ESTATICOS not in alvo.parents or not alvo.is_file():
            raise ErroHttp(404, "Não encontrado")
        corpo = alvo.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TIPOS.get(alvo.suffix, "application/octet-stream"))
        self.send_header("Cache-Control", "no-cache")
        self._cabecalhos_seguranca()
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    # ---------- sessão ----------
    def _post_login(self, q):
        b = self._corpo()
        token = S.login(_con, str(b.get("usuario", ""))[:50], str(b.get("senha", ""))[:200], self._ip())
        if not token:
            raise ErroHttp(401, "Usuário ou senha incorretos (após 5 tentativas o acesso é bloqueado por 15 min)")
        c = f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={S.SESSAO_HORAS * 3600}"
        if COOKIE_SEGURO:
            c += "; Secure"
        self._json({"ok": True}, extra={"Set-Cookie": c})

    def _post_logout(self, q):
        if t := self._token():
            u = S.usuario_da_sessao(_con, t)
            S.logout(_con, t)
            if u:
                S.auditar(_con, u["login"], "logout", ip=self._ip())
        self._json({"ok": True}, extra={"Set-Cookie": f"{COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})

    def _get_eu(self, q):
        u = self._usuario(permitir_troca_pendente=True)
        p = S.PERFIS[u["perfil"]]
        self._json({**u, "trocar_senha": bool(u["trocar_senha"]), "perfil_nome": S.ROTULOS_PERFIL[u["perfil"]],
                    "ver": sorted(p["ver"]), "lancar": sorted(p["lancar"])})

    def _post_minha_senha(self, q):
        u = self._usuario(permitir_troca_pendente=True)
        b = self._corpo()
        try:
            S.trocar_propria_senha(_con, u["login"], str(b.get("atual", ""))[:200], str(b.get("nova", ""))[:200])
        except ValueError as e:
            S.auditar(_con, u["login"], "troca_senha_falhou", ip=self._ip())
            raise ErroHttp(400, str(e))
        S.auditar(_con, u["login"], "trocou_senha", ip=self._ip())
        self._json({"ok": True})

    # ---------- administração de usuários ----------
    def _get_usuarios(self, q):
        u = self._usuario(); self._exigir_ver(u, "usuarios")
        self._json({"usuarios": S.listar_usuarios(_con),
                    "perfis": [{"id": k, "nome": v} for k, v in S.ROTULOS_PERFIL.items()]})

    def _post_usuarios(self, q):
        u = self._usuario(); self._exigir_lancar(u, "usuarios")
        b = self._corpo()
        temp = S.gerar_senha_temporaria()
        try:
            login = S.criar_usuario(_con, str(b.get("login", ""))[:30], str(b.get("nome", ""))[:80],
                                    b.get("perfil"), temp, trocar_senha=True, substituir=False)
        except ValueError as e:
            raise ErroHttp(400, str(e))
        S.auditar(_con, u["login"], "criou_usuario", login, self._ip(), b.get("perfil"))
        # A senha temporária é devolvida UMA vez, para o administrador entregar pessoalmente.
        self._json({"ok": True, "login": login, "senha_temporaria": temp})

    def _post_usuarios_acao(self, q):
        u = self._usuario(); self._exigir_lancar(u, "usuarios")
        b = self._corpo()
        alvo = _con.execute("SELECT * FROM usuarios WHERE login=?", (str(b.get("login", "")),)).fetchone()
        if not alvo:
            raise ErroHttp(404, "Usuário não encontrado")
        acao, resposta = b.get("acao"), {"ok": True}
        ultimo_admin = alvo["perfil"] == "administrador" and alvo["ativo"] and S.administradores_ativos(_con) <= 1
        if acao == "redefinir_senha":
            resposta["senha_temporaria"] = S.redefinir_senha(_con, alvo["login"])
        elif acao == "desativar":
            if alvo["login"] == u["login"]:
                raise ErroHttp(400, "Você não pode desativar o próprio usuário")
            if ultimo_admin:
                raise ErroHttp(400, "Não é possível desativar o último administrador")
            _con.execute("UPDATE usuarios SET ativo=0 WHERE login=?", (alvo["login"],))
            _con.execute("DELETE FROM sessoes WHERE login=?", (alvo["login"],))
        elif acao == "reativar":
            _con.execute("UPDATE usuarios SET ativo=1 WHERE login=?", (alvo["login"],))
        elif acao == "desbloquear":
            _con.execute("UPDATE usuarios SET bloqueado_ate=NULL, tentativas_falhas=0 WHERE login=?", (alvo["login"],))
        elif acao == "perfil":
            novo = b.get("perfil")
            if novo not in S.PERFIS:
                raise ErroHttp(400, "Perfil inválido")
            if ultimo_admin and novo != "administrador":
                raise ErroHttp(400, "Não é possível tirar o perfil do último administrador")
            _con.execute("UPDATE usuarios SET perfil=? WHERE login=?", (novo, alvo["login"]))
            _con.execute("DELETE FROM sessoes WHERE login=?", (alvo["login"],))  # novo perfil vale no próximo login
        else:
            raise ErroHttp(400, "Ação inválida")
        _con.commit()
        S.auditar(_con, u["login"], f"usuario_{acao}", alvo["login"], self._ip(),
                  b.get("perfil") if acao == "perfil" else None)
        self._json(resposta)

    def _get_filtros(self, q):
        self._usuario()
        self._json(REL.filtros_disponiveis(_con))

    def _post_auditar_exportacao(self, q):
        u = self._usuario()
        b = self._corpo()
        S.auditar(_con, u["login"], "exportou_csv", str(b.get("relatorio", ""))[:60], self._ip(),
                  str(b.get("tabela", ""))[:60])
        self._json({"ok": True})

    # ---------- relatórios ----------
    def _relatorio(self, nome, q):
        u = self._usuario()
        hoje = date.today()
        f = {"inicio": _data(q.get("inicio"), hoje.replace(day=1).isoformat()),
             "fim": _data(q.get("fim"), hoje.isoformat()),
             "medico": q.get("medico") or None, "convenio": q.get("convenio") or None}
        perfil = u["perfil"]
        if nome == "geral":
            self._exigir_ver(u, "geral"); dados = REL.geral(_con, f)
        elif nome == "faturamento":
            self._exigir_ver(u, "faturamento"); dados = REL.faturamento(_con, f)
        elif nome == "repasse":
            self._exigir_ver(u, "repasse"); dados = REL.repasse(_con, f)
        elif nome == "atendimentos":
            self._exigir_ver(u, "atendimentos"); dados = REL.atendimentos(_con, f)
        elif nome == "exames":
            self._exigir_ver(u, "exames"); dados = REL.exames(_con, f)
        elif nome == "cirurgias":
            self._exigir_ver(u, "cirurgias")
            dados = REL.cirurgias(_con, f, com_valores=S.pode_ver(perfil, "cirurgias_valores"))
        elif nome == "recebimentos":
            if S.pode_ver(perfil, "recebimentos"):
                dados = REL.recebimentos(_con, f)
            elif S.pode_ver(perfil, "recebimentos_proprios"):
                dados = REL.recebimentos(_con, f, so_login=u["login"])
            else:
                self._exigir_ver(u, "recebimentos")
        elif nome == "lentes":
            self._exigir_ver(u, "lentes")
            dados = REL.lentes(_con, f, q.get("laboratorio") or None, q.get("tipo") or None)
        elif nome == "lio":
            self._exigir_ver(u, "lio"); dados = REL.lio(_con)
        elif nome == "auditoria":
            self._exigir_ver(u, "auditoria"); dados = {"registros": REL.auditoria(_con)}
        else:
            raise ErroHttp(404, "Relatório inexistente")
        S.auditar(_con, u["login"], "consultou", nome, self._ip(),
                  json.dumps({k: v for k, v in f.items() if v}, ensure_ascii=False))
        self._json(dados)

    # ---------- lançamentos ----------
    def _post_recebimentos(self, q):
        u = self._usuario(); self._exigir_lancar(u, "recebimentos")
        b = self._corpo()
        meio, mod = b.get("meio"), b.get("modalidade")
        if meio not in ("Cielo", "Itaú", "Stone", "Pix", "Dinheiro"):
            raise ErroHttp(400, "Meio de pagamento inválido")
        if meio in ("Pix", "Dinheiro"):
            mod = "avista"
        elif mod not in ("debito", "credito", "parcelado"):
            raise ErroHttp(400, "Modalidade inválida")
        valor = round(_num(b.get("valor"), "valor", 0.01), 2)
        cat = b.get("categoria")
        if cat not in ("consulta", "exame", "cirurgia", "lentes", "outros"):
            raise ErroHttp(400, "Categoria inválida")
        if u["perfil"] == "cirurgias" and cat != "cirurgia":
            raise ErroHttp(403, "Seu perfil lança apenas recebimentos de cirurgia")
        dia = _data(b.get("data"), date.today().isoformat())
        parcelas = int(_num(b.get("parcelas") or 1, "parcelas", 1)) if mod == "parcelado" else 1
        taxa = R.taxa_maquininha(R.carregar(), meio, mod, valor)
        cur = _con.execute("""INSERT INTO recebimentos (data,meio,modalidade,parcelas,valor_bruto,taxa,valor_liquido,
            categoria,descricao,origem,lancado_por,conciliado,criado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                           (dia, meio, mod, parcelas, valor, taxa, round(valor - taxa, 2), cat,
                            _texto_livre(b.get("descricao")), "manual", u["login"],
                            datetime.now().isoformat(timespec="seconds")))
        _con.commit()
        S.auditar(_con, u["login"], "lancou_recebimento", str(cur.lastrowid), self._ip(), f"{meio} {valor}")
        self._json({"ok": True, "id": cur.lastrowid, "taxa": taxa})

    def _post_lentes_pedido(self, q):
        u = self._usuario(); self._exigir_lancar(u, "lentes")
        b = self._corpo()
        prod = _con.execute("SELECT * FROM lc_produtos WHERE id=?", (b.get("produto_id"),)).fetchone()
        if not prod:
            raise ErroHttp(400, "Produto inválido")
        med = b.get("medico_id") or None
        if med and not _con.execute("SELECT 1 FROM medicos WHERE id=?", (med,)).fetchone():
            raise ErroHttp(400, "Médico inválido")
        qtd = int(_num(b.get("quantidade"), "quantidade", 1))
        valor = round(_num(b.get("valor_lente") or prod["preco_venda"] * qtd, "valor_lente", 0), 2)
        hon = round(_num(b.get("honorario_medico") or 0, "honorario_medico", 0), 2)
        cur = _con.execute("""INSERT INTO lc_pedidos (data,produto_id,medico_id,quantidade,valor_lente,honorario_medico,
            status,lancado_por,criado_em) VALUES (?,?,?,?,?,?,'solicitado',?,?)""",
                           (_data(b.get("data"), date.today().isoformat()), prod["id"], med, qtd, valor, hon,
                            u["login"], datetime.now().isoformat(timespec="seconds")))
        _con.commit()
        S.auditar(_con, u["login"], "lancou_pedido_lc", str(cur.lastrowid), self._ip())
        self._json({"ok": True, "id": cur.lastrowid})

    def _post_lentes_estoque(self, q):
        u = self._usuario(); self._exigir_lancar(u, "lentes")
        b = self._corpo()
        if not _con.execute("SELECT 1 FROM lc_produtos WHERE id=?", (b.get("produto_id"),)).fetchone():
            raise ErroHttp(400, "Produto inválido")
        qtd = int(_num(b.get("quantidade"), "quantidade"))
        if qtd == 0:
            raise ErroHttp(400, "Quantidade não pode ser zero")
        _con.execute("INSERT INTO lc_estoque_mov (produto_id,data,quantidade,motivo,lancado_por,criado_em) "
                     "VALUES (?,?,?,?,?,?)", (b["produto_id"], date.today().isoformat(), qtd,
                                              _texto_livre(b.get("motivo")) or "Ajuste", u["login"],
                                              datetime.now().isoformat(timespec="seconds")))
        _con.commit()
        S.auditar(_con, u["login"], "movimentou_estoque_lc", b["produto_id"], self._ip(), str(qtd))
        self._json({"ok": True})

    def _post_lio(self, q):
        u = self._usuario(); self._exigir_lancar(u, "lio")
        b = self._corpo()
        sit = b.get("situacao", "a_caminho")
        if sit not in ("a_caminho", "em_estoque", "consignada"):
            raise ErroHttp(400, "Situação inválida")
        qtd = int(_num(b.get("quantidade") or 1, "quantidade", 1))
        agora = datetime.now().isoformat(timespec="seconds")
        for _ in range(min(qtd, 50)):
            _con.execute("""INSERT INTO lio_itens (fabricante,modelo,tipo,dioptria,situacao,previsao_chegada,
                data_situacao,custo,lancado_por,atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                         (_texto_livre(b.get("fabricante")) or "?", _texto_livre(b.get("modelo")) or "?",
                          b.get("tipo") if b.get("tipo") in ("Monofocal", "Tórica", "Multifocal", "EDOF") else "Monofocal",
                          _num(b.get("dioptria"), "dioptria"), sit,
                          _data(b.get("previsao_chegada"), None) if sit == "a_caminho" else None,
                          date.today().isoformat(), _num(b.get("custo") or 0, "custo", 0), u["login"], agora))
        _con.commit()
        S.auditar(_con, u["login"], "lancou_lio", None, self._ip(), str(qtd))
        self._json({"ok": True})

    def _post_item(self, recurso, item_id, acao):
        u = self._usuario()
        b = self._corpo()
        agora = datetime.now().isoformat(timespec="seconds")
        if recurso == "recebimentos" and acao == "conciliar":
            self._exigir_lancar(u, "conciliar")
            _con.execute("UPDATE recebimentos SET conciliado=1 WHERE id=?", (item_id,))
        elif recurso == "lio" and acao == "situacao":
            self._exigir_lancar(u, "lio")
            sit = b.get("situacao")
            if sit not in ("em_estoque", "consignada", "utilizada", "devolvida"):
                raise ErroHttp(400, "Situação inválida")
            _con.execute("UPDATE lio_itens SET situacao=?, data_situacao=?, atualizado_em=? WHERE id=?",
                         (sit, date.today().isoformat(), agora, item_id))
        elif recurso == "lentes" and acao == "status":
            self._exigir_lancar(u, "lentes")
            st = b.get("status")
            if st not in ("a_caminho", "recebido", "entregue", "cancelado"):
                raise ErroHttp(400, "Status inválido")
            ped = _con.execute("SELECT * FROM lc_pedidos WHERE id=?", (item_id,)).fetchone()
            if not ped:
                raise ErroHttp(404, "Pedido não encontrado")
            mov = {("recebido", "a_caminho"): 1, ("recebido", "solicitado"): 1,
                   ("entregue", "recebido"): -1}.get((st, ped["status"]))
            if mov:
                _con.execute("INSERT INTO lc_estoque_mov (produto_id,data,quantidade,motivo,lancado_por,criado_em) "
                             "VALUES (?,?,?,?,?,?)", (ped["produto_id"], date.today().isoformat(),
                                                      mov * ped["quantidade"],
                                                      "Entrada de pedido" if mov > 0 else "Entrega ao paciente",
                                                      u["login"], agora))
            _con.execute("UPDATE lc_pedidos SET status=? WHERE id=?", (st, item_id))
        else:
            raise ErroHttp(404, "Não encontrado")
        _con.commit()
        S.auditar(_con, u["login"], f"{recurso}_{acao}", str(item_id), self._ip(), json.dumps(b, ensure_ascii=False)[:200])
        self._json({"ok": True})


def main():
    global _con
    args = sys.argv[1:]
    porta = int(args[args.index("--porta") + 1]) if "--porta" in args else 8080
    host = args[args.index("--host") + 1] if "--host" in args else "127.0.0.1"
    _con = db.conectar()
    db.criar_schema(_con)
    if senha := S.garantir_administrador(_con):
        print("Nenhum administrador encontrado. Criado o usuário inicial:")
        print(f"  login: admin   senha temporária: {senha}   (troca obrigatória no primeiro acesso)")
    srv = ThreadingHTTPServer((host, porta), Handler)
    print(f"Painel Oftalmed em http://{host}:{porta}  (Ctrl+C para sair)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
