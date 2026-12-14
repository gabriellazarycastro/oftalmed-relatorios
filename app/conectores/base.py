"""Contrato de um conector com o Clinic e rotina de sincronização.

Para ligar no Clinic de verdade, basta escrever uma classe que herde de
FonteClinic (ex.: FonteApiRisc ou FonteBancoLeitura). O resto do sistema não muda.
"""
from abc import ABC, abstractmethod
from datetime import datetime

from .. import regras as R
from .anonimizacao import anonimizar


class FonteClinic(ABC):
    nome = "base"

    @abstractmethod
    def cadastros(self) -> dict:
        """{'medicos': [...], 'convenios': [...], 'procedimentos': [...]}"""

    @abstractmethod
    def atendimentos_alterados(self, desde: str | None):
        """Itera registros BRUTOS alterados desde a data/hora indicada.
        Cada registro: id, data, medico_id, convenio_id, procedimento, categoria, local,
        status, valor_bruto, fat_status, valor_glosa, sexo, data_nascimento,
        equipe=[(medico_id, papel)] para cirurgias. Pode trazer outros campos:
        eles são descartados pela anonimização."""

    @abstractmethod
    def recebimentos_alterados(self, desde: str | None):
        """Itera recebimentos registrados no caixa do Clinic."""


def gravar_atendimento(con, regras, reg):
    """Grava um atendimento JÁ ANONIMIZADO e recalcula repasse e imposto."""
    agora = datetime.now().isoformat(timespec="seconds")
    equipe = reg.pop("equipe", None) or []
    con.execute("""INSERT INTO atendimentos (id,data,medico_id,convenio_id,procedimento,categoria,local,
                   status,valor_bruto,fat_status,valor_glosa,sexo,faixa_etaria,atualizado_em)
                   VALUES (:id,:data,:medico_id,:convenio_id,:procedimento,:categoria,:local,:status,
                   :valor_bruto,:fat_status,:valor_glosa,:sexo,:faixa_etaria,:agora)
                   ON CONFLICT(id) DO UPDATE SET data=excluded.data, medico_id=excluded.medico_id,
                   convenio_id=excluded.convenio_id, procedimento=excluded.procedimento,
                   categoria=excluded.categoria, local=excluded.local, status=excluded.status,
                   valor_bruto=excluded.valor_bruto, fat_status=excluded.fat_status,
                   valor_glosa=excluded.valor_glosa, sexo=excluded.sexo,
                   faixa_etaria=excluded.faixa_etaria, atualizado_em=excluded.atualizado_em""",
                {**{"local": None, "fat_status": None, "valor_glosa": 0}, **reg, "agora": agora})
    for tabela in ("cirurgia_equipe", "repasses", "impostos"):
        con.execute(f"DELETE FROM {tabela} WHERE atendimento_id=?", (reg["id"],))
    for medico_id, papel in equipe:
        con.execute("INSERT INTO cirurgia_equipe VALUES (?,?,?)", (reg["id"], medico_id, papel))
    if reg["status"] == "realizado" and reg["valor_bruto"]:
        div = R.repartir(regras, reg, equipe)
        for m, v in div["medicos"].items():
            con.execute("INSERT INTO repasses VALUES (?,?,?)", (reg["id"], m, v))
        con.execute("INSERT INTO repasses VALUES (?,?,?)", (reg["id"], "CLINICA", div["clinica"]))
        con.execute("INSERT INTO impostos VALUES (?,?)", (reg["id"], div["imposto"]))


def sincronizar(con, fonte: FonteClinic, regras=None):
    regras = regras or R.carregar()
    row = con.execute("SELECT ultima_execucao FROM sincronizacao WHERE fonte=?", (fonte.nome,)).fetchone()
    desde = row["ultima_execucao"] if row else None
    inicio = datetime.now().isoformat(timespec="seconds")

    cad = fonte.cadastros()
    con.executemany("INSERT OR REPLACE INTO medicos (id,nome) VALUES (:id,:nome)", cad["medicos"])
    con.executemany("INSERT OR REPLACE INTO convenios (id,nome,particular) VALUES (:id,:nome,:particular)",
                    cad["convenios"])
    con.executemany("INSERT OR REPLACE INTO procedimentos VALUES (:codigo,:nome,:categoria,:grupo)",
                    cad["procedimentos"])
    n = 0
    for bruto in fonte.atendimentos_alterados(desde):
        gravar_atendimento(con, regras, anonimizar(bruto))
        n += 1
    for rec in fonte.recebimentos_alterados(desde):
        taxa = R.taxa_maquininha(regras, rec["meio"], rec["modalidade"], rec["valor_bruto"])
        con.execute("""INSERT OR REPLACE INTO recebimentos (origem_id,data,meio,modalidade,parcelas,valor_bruto,taxa,valor_liquido,
                       categoria,descricao,origem,lancado_por,conciliado,criado_em)
                       VALUES (?,?,?,?,?,?,?,?,?,?,'clinic','sincronização',?,?)""",
                    (rec["id"], rec["data"], rec["meio"], rec["modalidade"], rec.get("parcelas", 1), rec["valor_bruto"],
                     taxa, round(rec["valor_bruto"] - taxa, 2), rec["categoria"], rec.get("descricao"),
                     rec.get("conciliado", 0), inicio))
        n += 1
    con.execute("INSERT OR REPLACE INTO sincronizacao VALUES (?,?,?)", (fonte.nome, inicio, n))
    con.commit()
    return n
