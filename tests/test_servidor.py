"""Teste de ponta a ponta: sobe o servidor numa base temporária e confere permissões."""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path


class TestServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["OFTALMED_DB"] = str(Path(cls.tmp.name) / "t.db")
        from app import db, seed, servidor
        db.CAMINHO_DB = Path(os.environ["OFTALMED_DB"])
        con = db.conectar()
        db.criar_schema(con)
        hoje = date.today()
        seed.popular(con, inicio=hoje - timedelta(days=40), fim=hoje)
        from app import seguranca
        cls.senha_admin = seguranca.garantir_administrador(con)
        assert seguranca.garantir_administrador(con) is None  # não recria se já existe
        servidor._con = con
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.tmp.cleanup()

    def req(self, caminho, corpo=None, cookie=None, csrf=True):
        h = {"Content-Type": "application/json"}
        if csrf:
            h["X-Oftalmed"] = "1"
        if cookie:
            h["Cookie"] = cookie
        r = urllib.request.Request(self.url + caminho, data=json.dumps(corpo).encode() if corpo is not None else None,
                                   headers=h, method="POST" if corpo is not None else "GET")
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read()), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read()), e.headers

    def entrar(self, usuario):
        st, _, h = self.req("/api/login", {"usuario": usuario, "senha": "demo-oftalmed-2026"})
        self.assertEqual(st, 200)
        return h["Set-Cookie"].split(";")[0]

    def test_sem_login(self):
        self.assertEqual(self.req("/api/relatorio/geral")[0], 401)

    def test_senha_errada(self):
        self.assertEqual(self.req("/api/login", {"usuario": "bruna", "senha": "errada"})[0], 401)

    def test_csrf(self):
        self.assertEqual(self.req("/api/login", {"usuario": "bruna", "senha": "demo-oftalmed-2026"}, csrf=False)[0], 403)

    def test_permissoes(self):
        casos = {
            "gabriel": {"geral": 200, "repasse": 200, "auditoria": 200, "lentes": 200},
            "bruna": {"repasse": 200, "recebimentos": 200, "auditoria": 403},
            "faturista": {"faturamento": 200, "repasse": 403, "geral": 403, "recebimentos": 403},
            "lentes": {"lentes": 200, "geral": 403, "repasse": 403, "lio": 403},
            "cirurgias": {"cirurgias": 200, "lio": 200, "recebimentos": 200, "repasse": 403, "lentes": 403},
        }
        for usuario, rels in casos.items():
            c = self.entrar(usuario)
            for rel, esperado in rels.items():
                with self.subTest(usuario=usuario, rel=rel):
                    self.assertEqual(self.req(f"/api/relatorio/{rel}", cookie=c)[0], esperado)

    def test_cirurgias_sem_valores_para_perfil_cirurgias(self):
        c = self.entrar("cirurgias")
        _, d, _ = self.req("/api/relatorio/cirurgias", cookie=c)
        self.assertTrue(all("repasse" not in l for l in d["por_cirurgiao"]))

    def test_lancamentos(self):
        c = self.entrar("cirurgias")
        st, _, _ = self.req("/api/recebimentos", {"meio": "Pix", "valor": 3500, "categoria": "cirurgia"}, cookie=c)
        self.assertEqual(st, 200)
        st, _, _ = self.req("/api/recebimentos", {"meio": "Pix", "valor": 100, "categoria": "lentes"}, cookie=c)
        self.assertEqual(st, 403)
        st, d, _ = self.req("/api/recebimentos", {"meio": "Pix", "valor": 10, "categoria": "cirurgia",
                                                   "descricao": "paciente cpf 123.456.789-00"}, cookie=c)
        self.assertEqual(st, 400)
        c2 = self.entrar("lentes")
        self.assertEqual(self.req("/api/recebimentos", {"meio": "Pix", "valor": 1, "categoria": "lentes"}, cookie=c2)[0], 403)
        self.assertEqual(self.req("/api/lentes/pedido", {"produto_id": "LC01", "quantidade": 2}, cookie=c2)[0], 200)

    def test_auditoria_registra(self):
        c = self.entrar("gabriel")
        self.req("/api/relatorio/repasse", cookie=c)
        _, d, _ = self.req("/api/relatorio/auditoria", cookie=c)
        self.assertTrue(any(r["acao"] == "consultou" and r["recurso"] == "repasse" for r in d["registros"]))


    def _admin(self):
        """Faz login como admin; na primeira vez, troca a senha temporária."""
        if not hasattr(type(self), "senha_admin_final"):
            st, _, h = self.req("/api/login", {"usuario": "admin", "senha": self.senha_admin})
            self.assertEqual(st, 200)
            c = h["Set-Cookie"].split(";")[0]
            # com troca pendente: só /api/eu e troca de senha funcionam
            st, eu, _ = self.req("/api/eu", cookie=c)
            self.assertTrue(eu["trocar_senha"])
            self.assertEqual(self.req("/api/relatorio/geral", cookie=c)[0], 403)
            self.assertEqual(self.req("/api/usuarios", cookie=c)[0], 403)
            # senha fraca recusada
            self.assertEqual(self.req("/api/minha-senha", {"atual": self.senha_admin, "nova": "curta1"}, cookie=c)[0], 400)
            self.assertEqual(self.req("/api/minha-senha", {"atual": self.senha_admin, "nova": "semnumeroaqui"}, cookie=c)[0], 400)
            self.assertEqual(self.req("/api/minha-senha", {"atual": "errada", "nova": "NovaSenha2026x"}, cookie=c)[0], 400)
            self.assertEqual(self.req("/api/minha-senha", {"atual": self.senha_admin, "nova": "NovaSenha2026x"}, cookie=c)[0], 200)
            type(self).senha_admin_final = "NovaSenha2026x"
            self.assertEqual(self.req("/api/relatorio/geral", cookie=c)[0], 200)
            return c
        st, _, h = self.req("/api/login", {"usuario": "admin", "senha": self.senha_admin_final})
        self.assertEqual(st, 200)
        return h["Set-Cookie"].split(";")[0]

    def test_administrador(self):
        c = self._admin()
        st, d, _ = self.req("/api/usuarios", cookie=c)
        self.assertEqual(st, 200)
        self.assertIn("admin", [u["login"] for u in d["usuarios"]])
        self.assertTrue(all("senha_hash" not in u for u in d["usuarios"]))
        # criar usuário: recebe senha temporária, que exige troca no 1º acesso
        st, r, _ = self.req("/api/usuarios", {"login": "nova.pessoa", "nome": "Nova Pessoa", "perfil": "lentes"}, cookie=c)
        self.assertEqual(st, 200)
        st, _, h = self.req("/api/login", {"usuario": "nova.pessoa", "senha": r["senha_temporaria"]})
        self.assertEqual(st, 200)
        self.assertEqual(self.req("/api/relatorio/lentes", cookie=h["Set-Cookie"].split(";")[0])[0], 403)
        # login duplicado e login inválido
        self.assertEqual(self.req("/api/usuarios", {"login": "nova.pessoa", "nome": "X", "perfil": "lentes"}, cookie=c)[0], 400)
        self.assertEqual(self.req("/api/usuarios", {"login": "A B", "nome": "X", "perfil": "lentes"}, cookie=c)[0], 400)
        # não pode desativar a si mesmo nem rebaixar o último administrador
        self.assertEqual(self.req("/api/usuarios/acao", {"login": "admin", "acao": "desativar"}, cookie=c)[0], 400)
        self.assertEqual(self.req("/api/usuarios/acao", {"login": "admin", "acao": "perfil", "perfil": "lentes"}, cookie=c)[0], 400)
        # desativar encerra o acesso
        self.assertEqual(self.req("/api/usuarios/acao", {"login": "nova.pessoa", "acao": "desativar"}, cookie=c)[0], 200)
        self.assertEqual(self.req("/api/login", {"usuario": "nova.pessoa", "senha": r["senha_temporaria"]})[0], 401)
        # redefinir senha devolve nova senha temporária
        self.assertEqual(self.req("/api/usuarios/acao", {"login": "nova.pessoa", "acao": "reativar"}, cookie=c)[0], 200)
        st, r2, _ = self.req("/api/usuarios/acao", {"login": "nova.pessoa", "acao": "redefinir_senha"}, cookie=c)
        self.assertEqual(st, 200)
        self.assertEqual(self.req("/api/login", {"usuario": "nova.pessoa", "senha": r2["senha_temporaria"]})[0], 200)

    def test_so_administrador_gerencia_usuarios(self):
        for u in ("gabriel", "bruna", "lentes"):
            c = self.entrar(u)
            with self.subTest(usuario=u):
                self.assertEqual(self.req("/api/usuarios", cookie=c)[0], 403)
                self.assertEqual(self.req("/api/usuarios", {"login": "x123", "nome": "X", "perfil": "administrador"}, cookie=c)[0], 403)
                self.assertEqual(self.req("/api/usuarios/acao", {"login": "admin", "acao": "redefinir_senha"}, cookie=c)[0], 403)


if __name__ == "__main__":
    unittest.main()
