"""Regras de repasse e impostos, lidas de config/regras.json.

Todas as regras têm vigência ("vigente_desde"); vale a mais recente cuja data
seja <= data do atendimento. Assim, mudar um percentual não altera o passado.
"""
import json
from pathlib import Path

CAMINHO_PADRAO = Path(__file__).resolve().parent.parent / "config" / "regras.json"


def carregar(caminho=CAMINHO_PADRAO):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _vigente(lista, data):
    """Regra mais recente com vigente_desde <= data (datas ISO comparam como texto)."""
    validas = [r for r in lista if r["vigente_desde"] <= data]
    if not validas:
        raise ValueError(f"Nenhuma regra vigente em {data}")
    return max(validas, key=lambda r: r["vigente_desde"])


def pct_medico(regras, medico_id, data):
    """Percentual do médico sobre o bruto (regra própria ou padrão)."""
    proprias = regras.get("repasse_por_medico", {}).get(medico_id)
    regra = _vigente(proprias, data) if proprias else _vigente(regras["repasse_padrao"], data)
    return regra["pct_medico"]


def tem_regra_propria(regras, medico_id):
    return medico_id in regras.get("repasse_por_medico", {})


def imposto(regras, tipo_receita, valor):
    """Imposto estimado sobre o bruto. Retorna (total, detalhe por tributo)."""
    aliq = {k: v for k, v in regras["impostos"][tipo_receita].items() if not k.startswith("_")}
    detalhe = {k: round(valor * v, 2) for k, v in aliq.items()}
    return round(sum(detalhe.values()), 2), detalhe


def taxa_maquininha(regras, meio, modalidade, valor):
    tabela = regras["taxas_maquininha"].get(meio, {})
    pct = tabela.get(modalidade, tabela.get("avista", 0.0))
    return round(valor * pct, 2)


def repartir(regras, atendimento, equipe=None):
    """Divide o valor bruto de um atendimento entre médicos e clínica.

    atendimento: dict com data, categoria, local, medico_id, valor_bruto.
    equipe: para cirurgia, lista de (medico_id, papel) com papel 'principal'/'auxiliar'.
    Retorna {"medicos": {medico_id: valor}, "clinica": valor, "imposto": valor}.
    """
    bruto = atendimento["valor_bruto"] or 0.0
    data = atendimento["data"]
    cat = atendimento["categoria"]
    medicos = {}

    if cat == "cirurgia" and equipe:
        r = _vigente(regras["repasse_por_categoria"]["cirurgia"], data)
        principal = next((m for m, p in equipe if p == "principal"), atendimento["medico_id"])
        auxiliares = [m for m, p in equipe if p == "auxiliar"]
        pct_equipe = (pct_medico(regras, principal, data)
                      if tem_regra_propria(regras, principal) else r["pct_equipe_medica"])
        parte_medica = bruto * pct_equipe
        for aux in auxiliares:
            medicos[aux] = medicos.get(aux, 0) + bruto * r["pct_por_auxiliar"]
        medicos[principal] = medicos.get(principal, 0) + max(
            parte_medica - bruto * r["pct_por_auxiliar"] * len(auxiliares), 0)
    elif cat == "exame":
        r = _vigente(regras["repasse_por_categoria"]["exame"], data)
        pct = r["pct_medico_por_local"].get(atendimento.get("local") or "consultorio", 0.0)
        # médico com regra própria usa a regra dele nos exames de consultório
        if atendimento.get("local") == "consultorio" and tem_regra_propria(regras, atendimento["medico_id"]):
            pct = pct_medico(regras, atendimento["medico_id"], data)
        if pct:
            medicos[atendimento["medico_id"]] = bruto * pct
    else:  # consulta e demais procedimentos
        medicos[atendimento["medico_id"]] = bruto * pct_medico(regras, atendimento["medico_id"], data)

    medicos = {k: round(v, 2) for k, v in medicos.items()}
    imp, _ = imposto(regras, "servico_medico", bruto)
    return {"medicos": medicos, "clinica": round(bruto - sum(medicos.values()), 2), "imposto": imp}
