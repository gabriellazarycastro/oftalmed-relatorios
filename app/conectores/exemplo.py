"""Fonte de EXEMPLO: simula o que o Clinic entregaria. Todos os dados são fictícios.

Os registros trazem de propósito campos identificadores falsos (nome, CPF,
prontuário, telefone) para provar que a anonimização os descarta.
"""
import random
from datetime import date, timedelta

from .base import FonteClinic

MEDICOS = [
    {"id": "M01", "nome": "Dra. Ana (exemplo)"},
    {"id": "M02", "nome": "Dr. Bruno (exemplo)"},
    {"id": "M03", "nome": "Dr. Carlos (exemplo) — 70/30"},
    {"id": "M04", "nome": "Dra. Daniela (exemplo)"},
    {"id": "M05", "nome": "Dr. Eduardo (exemplo)"},
    {"id": "M06", "nome": "Dra. Fernanda (exemplo)"},
    {"id": "M07", "nome": "Dr. Gustavo (exemplo)"},
]
CIRURGIOES = ["M01", "M02", "M03", "M05"]

CONVENIOS = [  # id, nome, particular, peso, fator de preço sobre a tabela particular
    ("PART", "Particular", 1, 30, 1.00),
    ("UNI", "Unimed", 0, 30, 0.55),
    ("BRA", "Bradesco Saúde", 0, 10, 0.65),
    ("SUL", "SulAmérica", 0, 8, 0.62),
    ("CAS", "Cassi", 0, 8, 0.58),
    ("AMI", "Amil", 0, 6, 0.50),
    ("OUT", "Outros convênios", 0, 8, 0.50),
]

# codigo, nome, categoria, grupo, preço particular, local padrão
PROCEDIMENTOS = [
    ("CONS", "Consulta oftalmológica", "consulta", "Consulta", 300, "consultorio"),
    ("RET", "Consulta de retorno", "consulta", "Retorno", 0, "consultorio"),
    ("MAP", "Mapeamento de retina", "exame", "Mapeamento de retina", 180, "consultorio"),
    ("GON", "Gonioscopia", "exame", "Gonioscopia", 120, "consultorio"),
    ("TON", "Curva tensional", "exame", "Curva tensional", 150, "consultorio"),
    ("PEN", "Tomografia de córnea (Pentacam)", "exame", "Pentacam", 350, "diagnostico"),
    ("BIO", "Biometria óptica", "exame", "Biometria", 280, "diagnostico"),
    ("OCT", "Tomografia de coerência óptica (OCT)", "exame", "OCT", 320, "diagnostico"),
    ("RTG", "Retinografia", "exame", "Retinografia", 200, "diagnostico"),
    ("CV", "Campo visual computadorizado", "exame", "Campo visual", 220, "diagnostico"),
    ("MIC", "Microscopia especular", "exame", "Microscopia especular", 200, "diagnostico"),
    ("USG", "Ultrassonografia ocular", "exame", "Ultrassom", 300, "externo"),
    ("ANG", "Angiofluoresceinografia", "exame", "Angiografia", 450, "externo"),
    ("YAG", "Capsulotomia YAG laser", "procedimento", "YAG laser", 600, "consultorio"),
    ("FACO", "Facectomia com implante de LIO", "cirurgia", "Catarata", 5500, "centro_cirurgico"),
    ("REF", "Cirurgia refrativa", "cirurgia", "Refrativa", 6000, "centro_cirurgico"),
    ("IVT", "Injeção intravítrea", "cirurgia", "Intravítrea", 1800, "centro_cirurgico"),
    ("PTE", "Exérese de pterígio", "cirurgia", "Pterígio", 1600, "centro_cirurgico"),
    ("CXL", "Crosslinking de córnea", "cirurgia", "Crosslinking", 4000, "centro_cirurgico"),
]
PRECO = {p[0]: p[4] for p in PROCEDIMENTOS}
LOCAL = {p[0]: p[5] for p in PROCEDIMENTOS}
CAT = {p[0]: p[2] for p in PROCEDIMENTOS}

FAIXAS_NASC = [(5, 11, 8), (12, 17, 6), (18, 39, 18), (40, 59, 28), (60, 88, 40)]


def _dias_uteis(inicio, fim):
    d = inicio
    while d <= fim:
        if d.weekday() < 5 or (d.weekday() == 5 and d.day % 2 == 0):  # alguns sábados
            yield d
        d += timedelta(days=1)


class FonteExemplo(FonteClinic):
    nome = "exemplo"

    def __init__(self, inicio: date, fim: date, semente=42):
        self.inicio, self.fim, self.rnd = inicio, fim, random.Random(semente)
        self._recebimentos = []

    def cadastros(self):
        return {
            "medicos": MEDICOS,
            "convenios": [{"id": c[0], "nome": c[1], "particular": c[2]} for c in CONVENIOS],
            "procedimentos": [{"codigo": p[0], "nome": p[1], "categoria": p[2], "grupo": p[3]}
                              for p in PROCEDIMENTOS],
        }

    def _nascimento(self, data):
        r = self.rnd
        ini, fim, _ = r.choices(FAIXAS_NASC, weights=[f[2] for f in FAIXAS_NASC])[0]
        idade = r.randint(ini, fim)
        return (data - timedelta(days=idade * 365 + r.randint(0, 364))).isoformat()

    def _registro(self, rid, data, medico, conv, proc, status, equipe=None):
        r = self.rnd
        _, _, particular, _, fator = conv
        valor = round(PRECO[proc] * fator, 2) if status == "realizado" else 0.0
        hoje = date.today()
        if particular:
            fat = "particular"
        elif status != "realizado":
            fat = None
        elif (hoje - data).days > 75:
            fat = r.choices(["pago", "glosado"], weights=[93, 7])[0]
        elif (hoje - data).days > 30:
            fat = "faturado"
        else:
            fat = "a_faturar"
        glosa = round(valor * r.choice([0.1, 0.3, 1.0]), 2) if fat == "glosado" else 0.0
        reg = {
            "id": rid, "data": data.isoformat(), "medico_id": medico, "convenio_id": conv[0],
            "procedimento": proc, "categoria": CAT[proc], "local": LOCAL[proc], "status": status,
            "valor_bruto": valor, "fat_status": fat, "valor_glosa": glosa,
            "sexo": r.choices(["F", "M"], weights=[57, 43])[0],
            "data_nascimento": self._nascimento(data),
            # Campos identificadores FALSOS — devem ser descartados pela anonimização:
            "nome_paciente": f"PACIENTE FICTICIO {rid}", "cpf": "000.000.000-00",
            "prontuario": f"PR{r.randint(1, 80000):06d}", "telefone": "(44) 90000-0000",
        }
        if equipe:
            reg["equipe"] = equipe
        if particular and status == "realizado" and valor > 0:
            self._gera_recebimento(rid, data, valor, CAT[proc])
        return reg

    def _gera_recebimento(self, rid, data, valor, categoria):
        r = self.rnd
        meio = r.choices(["Cielo", "Itaú", "Stone", "Pix", "Dinheiro"], weights=[30, 15, 20, 30, 5])[0]
        if meio in ("Pix", "Dinheiro"):
            mod, parc = "avista", 1
        else:
            mod = r.choices(["debito", "credito", "parcelado"], weights=[30, 40, 30 if valor > 1000 else 0])[0]
            parc = r.randint(2, 10) if mod == "parcelado" else 1
        self._recebimentos.append({
            "id": f"REC-{rid}", "data": data.isoformat(), "meio": meio, "modalidade": mod, "parcelas": parc,
            "valor_bruto": valor, "categoria": categoria,
            "conciliado": 1 if (date.today() - data).days > 10 and r.random() < 0.9 else 0,
        })

    def atendimentos_alterados(self, desde=None):
        r = self.rnd
        conv_pesos = [c[3] for c in CONVENIOS]
        n = 0
        for dia in _dias_uteis(self.inicio, self.fim):
            sabado = dia.weekday() == 5
            for medico in [m["id"] for m in MEDICOS]:
                if sabado and medico not in ("M01", "M04"):
                    continue
                if r.random() < 0.08:  # médico ausente (férias, congresso)
                    continue
                for _ in range(r.randint(10, 22) if not sabado else r.randint(6, 10)):
                    n += 1
                    conv = r.choices(CONVENIOS, weights=conv_pesos)[0]
                    proc = r.choices(["CONS", "RET"], weights=[70, 30])[0]
                    futuro = dia > date.today()
                    status = "realizado"
                    if not futuro:
                        x = r.random()
                        status = "falta" if x < 0.12 else ("cancelado" if x < 0.16 else "realizado")
                    yield self._registro(f"A{n:07d}", dia, medico, conv, proc, status)
                    if status != "realizado":
                        continue
                    # exames solicitados no dia
                    for ex in r.sample(["MAP", "GON", "TON", "PEN", "BIO", "OCT", "RTG", "CV", "MIC", "USG", "ANG"],
                                       k=r.choices([0, 1, 2, 3], weights=[45, 30, 17, 8])[0]):
                        if ex in ("USG", "ANG") and r.random() < 0.6:
                            continue
                        n += 1
                        yield self._registro(f"A{n:07d}", dia, medico, conv, ex, "realizado")
                    if r.random() < 0.02:
                        n += 1
                        yield self._registro(f"A{n:07d}", dia, medico, conv, "YAG", "realizado")
            # cirurgias do dia (terças e quintas mais)
            qtd = r.randint(4, 9) if dia.weekday() in (1, 3) else r.randint(0, 2)
            for _ in range(qtd):
                n += 1
                principal = r.choice(CIRURGIOES)
                proc = r.choices(["FACO", "REF", "IVT", "PTE", "CXL"], weights=[50, 12, 25, 8, 5])[0]
                aux_pool = [m["id"] for m in MEDICOS if m["id"] != principal]
                aux = r.sample(aux_pool, k=r.choices([0, 1, 2], weights=[35, 50, 15])[0]) if proc in ("FACO", "REF", "CXL") else []
                equipe = [(principal, "principal")] + [(a, "auxiliar") for a in aux]
                conv = r.choices(CONVENIOS, weights=[45, 25, 8, 7, 6, 4, 5])[0]
                status = "realizado" if dia <= date.today() else "realizado"
                yield self._registro(f"A{n:07d}", dia, principal, conv, proc, status, equipe)

    def recebimentos_alterados(self, desde=None):
        return list(self._recebimentos)
