import unittest

from app import regras as R


class TestRepasse(unittest.TestCase):
    def setUp(self):
        self.r = R.carregar()

    def at(self, **kw):
        base = {"data": "2026-11-10", "categoria": "consulta", "local": "consultorio", "medico_id": "M01",
                "valor_bruto": 1000.0}
        return {**base, **kw}

    def test_consulta_padrao_50_50(self):
        d = R.repartir(self.r, self.at())
        self.assertEqual(d["medicos"], {"M01": 500.0})
        self.assertEqual(d["clinica"], 500.0)

    def test_medico_70_30(self):
        d = R.repartir(self.r, self.at(medico_id="M03"))
        self.assertEqual(d["medicos"], {"M03": 700.0})
        self.assertEqual(d["clinica"], 300.0)

    def test_exame_por_local(self):
        self.assertEqual(R.repartir(self.r, self.at(categoria="exame", local="diagnostico"))["medicos"], {"M01": 300.0})
        self.assertEqual(R.repartir(self.r, self.at(categoria="exame", local="externo"))["medicos"], {})

    def test_cirurgia_principal_e_auxiliares(self):
        eq = [("M01", "principal"), ("M02", "auxiliar"), ("M04", "auxiliar")]
        d = R.repartir(self.r, self.at(categoria="cirurgia", valor_bruto=5000.0), eq)
        # parte médica 50% = 2500; cada auxiliar 10% = 500; principal 1500
        self.assertEqual(d["medicos"], {"M01": 1500.0, "M02": 500.0, "M04": 500.0})
        self.assertEqual(d["clinica"], 2500.0)

    def test_cirurgia_principal_com_regra_propria(self):
        d = R.repartir(self.r, self.at(categoria="cirurgia", valor_bruto=5000.0, medico_id="M03"),
                       [("M03", "principal"), ("M02", "auxiliar")])
        self.assertEqual(d["medicos"], {"M03": 3000.0, "M02": 500.0})  # 70% = 3500 - 500 do auxiliar
        self.assertEqual(d["clinica"], 1500.0)

    def test_soma_sempre_igual_ao_bruto(self):
        d = R.repartir(self.r, self.at(categoria="cirurgia", valor_bruto=4321.99),
                       [("M01", "principal"), ("M02", "auxiliar")])
        self.assertAlmostEqual(sum(d["medicos"].values()) + d["clinica"], 4321.99, places=2)

    def test_vigencia(self):
        regras = {"repasse_padrao": [{"vigente_desde": "2020-01-01", "pct_medico": 0.5},
                                     {"vigente_desde": "2027-01-01", "pct_medico": 0.6}]}
        self.assertEqual(R.pct_medico(regras, "X", "2026-12-31"), 0.5)
        self.assertEqual(R.pct_medico(regras, "X", "2027-01-01"), 0.6)

    def test_imposto(self):
        total, det = R.imposto(self.r, "servico_medico", 1000.0)
        self.assertAlmostEqual(total, sum(det.values()), places=2)
        self.assertIn("ISS", det)


if __name__ == "__main__":
    unittest.main()
