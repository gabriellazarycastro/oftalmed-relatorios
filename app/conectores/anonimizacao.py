"""Anonimização na origem.

Roda DENTRO do servidor da clínica, antes de qualquer gravação na base de
relatórios. Funciona por LISTA PERMITIDA: só passam os campos listados aqui;
qualquer campo novo que o Clinic venha a mandar (nome, CPF, telefone...) é
descartado por padrão.
"""
from datetime import date

CAMPOS_PERMITIDOS = {
    "id", "data", "medico_id", "convenio_id", "procedimento", "categoria", "local",
    "status", "valor_bruto", "fat_status", "valor_glosa", "equipe",
}

FAIXAS = [(0, 11, "0-11"), (12, 17, "12-17"), (18, 39, "18-39"), (40, 59, "40-59"), (60, 200, "60+")]


def faixa_etaria(nascimento: str | None, na_data: str) -> str | None:
    if not nascimento:
        return None
    n, d = date.fromisoformat(nascimento[:10]), date.fromisoformat(na_data[:10])
    idade = d.year - n.year - ((d.month, d.day) < (n.month, n.day))
    for ini, fim, rotulo in FAIXAS:
        if ini <= idade <= fim:
            return rotulo
    return None


def anonimizar(registro: dict) -> dict:
    """Recebe o registro bruto do Clinic e devolve só o que pode sair do servidor."""
    limpo = {k: v for k, v in registro.items() if k in CAMPOS_PERMITIDOS}
    sexo = (registro.get("sexo") or "").upper()[:1]
    limpo["sexo"] = sexo if sexo in ("F", "M") else "N"
    limpo["faixa_etaria"] = faixa_etaria(registro.get("data_nascimento"), registro["data"])
    return limpo
