import tempfile
import unittest
from datetime import date
from pathlib import Path

from app import db
from app.conectores.anonimizacao import anonimizar, faixa_etaria
from app.conectores.base import sincronizar
from app.conectores.exemplo import FonteExemplo

PROIBIDOS = ("nome_paciente", "cpf", "prontuario", "telefone", "data_nascimento", "PACIENTE FICTICIO",
             "000.000.000-00", "90000-0000")


class TestAnonimizacao(unittest.TestCase):
    def test_lista_permitida(self):
        bruto = {"id": "1", "data": "2026-11-10", "medico_id": "M01", "valor_bruto": 10, "status": "realizado",
                 "nome_paciente": "Fulano", "cpf": "123.456.789-00", "prontuario": "PR1", "email": "x@y",
                 "endereco": "Rua X", "campo_novo_desconhecido": "?", "sexo": "f", "data_nascimento": "2018-05-01"}
        a = anonimizar(bruto)
        for campo in ("nome_paciente", "cpf", "prontuario", "email", "endereco", "campo_novo_desconhecido",
                      "data_nascimento"):
            self.assertNotIn(campo, a)
        self.assertEqual(a["sexo"], "F")
        self.assertEqual(a["faixa_etaria"], "0-11")

    def test_faixas(self):
        self.assertEqual(faixa_etaria("2000-12-15", "2026-12-14"), "18-39")  # 25 anos (aniversário amanhã)
        self.assertEqual(faixa_etaria("1966-12-14", "2026-12-14"), "60+")
        self.assertIsNone(faixa_etaria(None, "2026-12-14"))

    def test_base_nao_contem_identificadores(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "t.db"
            con = db.conectar(caminho)
            db.criar_schema(con)
            sincronizar(con, FonteExemplo(date(2026, 11, 1), date(2026, 11, 5)))
            con.close()
            conteudo = caminho.read_bytes() + (caminho.with_name("t.db-wal").read_bytes()
                                              if caminho.with_name("t.db-wal").exists() else b"")
            for p in PROIBIDOS:
                self.assertNotIn(p.encode(), conteudo, f"'{p}' encontrado na base de relatórios")


if __name__ == "__main__":
    unittest.main()
