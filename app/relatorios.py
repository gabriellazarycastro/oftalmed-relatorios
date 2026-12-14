"""Consultas dos relatórios. Todas recebem um dicionário de filtros:
inicio, fim (AAAA-MM-DD), medico (id), convenio (id).
"""
from . import regras as R

MIN_GRUPO = 5  # grupos demográficos menores que isso aparecem como "<5"


def _filtro(f, alias="a", com_medico=True):
    cond, par = [f"{alias}.data BETWEEN ? AND ?"], [f["inicio"], f["fim"]]
    if com_medico and f.get("medico"):
        cond.append(f"{alias}.medico_id = ?"); par.append(f["medico"])
    if f.get("convenio"):
        cond.append(f"{alias}.convenio_id = ?"); par.append(f["convenio"])
    return " AND ".join(cond), par


def _linhas(cur):
    return [dict(r) for r in cur.fetchall()]


def _r(v):
    return round(v or 0, 2)


def filtros_disponiveis(con):
    return {
        "medicos": _linhas(con.execute("SELECT id, nome FROM medicos WHERE ativo=1 ORDER BY nome")),
        "convenios": _linhas(con.execute("SELECT id, nome FROM convenios ORDER BY particular DESC, nome")),
        "periodo": dict(con.execute("SELECT MIN(data) inicio, MAX(data) fim FROM atendimentos").fetchone()),
        "sincronizacao": _linhas(con.execute("SELECT * FROM sincronizacao")),
    }


def geral(con, f):
    w, p = _filtro(f)
    k = dict(con.execute(f"""
        SELECT SUM(CASE WHEN status='realizado' THEN valor_bruto END) bruto,
               SUM(CASE WHEN categoria='consulta' AND status='realizado' THEN 1 END) consultas,
               SUM(CASE WHEN categoria='consulta' AND status='falta' THEN 1 END) faltas,
               SUM(CASE WHEN categoria='consulta' AND status IN ('realizado','falta') THEN 1 END) agendadas,
               SUM(CASE WHEN categoria='exame' AND status='realizado' THEN 1 END) exames,
               SUM(CASE WHEN categoria='cirurgia' AND status='realizado' THEN 1 END) cirurgias
        FROM atendimentos a WHERE {w}""", p).fetchone())
    rep = dict(con.execute(f"""
        SELECT SUM(CASE WHEN r.beneficiario='CLINICA' THEN r.valor END) clinica,
               SUM(CASE WHEN r.beneficiario<>'CLINICA' THEN r.valor END) medicos
        FROM repasses r JOIN atendimentos a ON a.id=r.atendimento_id WHERE {w}""", p).fetchone())
    imp = con.execute(f"SELECT SUM(i.valor) FROM impostos i JOIN atendimentos a ON a.id=i.atendimento_id WHERE {w}",
                      p).fetchone()[0]
    rec = dict(con.execute("""SELECT SUM(valor_bruto) bruto, SUM(valor_liquido) liquido,
                              SUM(CASE WHEN conciliado=0 THEN valor_bruto END) pendente
                              FROM recebimentos WHERE data BETWEEN ? AND ?""", (f["inicio"], f["fim"])).fetchone())
    serie = _linhas(con.execute(f"""
        SELECT strftime('%Y-%W', data) semana, MIN(data) inicio, categoria, SUM(valor_bruto) valor
        FROM atendimentos a WHERE {w} AND status='realizado' GROUP BY semana, categoria ORDER BY semana""", p))
    taxa = (k["faltas"] or 0) / k["agendadas"] if k["agendadas"] else 0
    return {
        "kpis": {"bruto": _r(k["bruto"]), "imposto": _r(imp), "repasse_medicos": _r(rep["medicos"]),
                 "clinica": _r(rep["clinica"]), "clinica_apos_imposto": _r((rep["clinica"] or 0) - (imp or 0)),
                 "consultas": k["consultas"] or 0, "faltas": k["faltas"] or 0, "taxa_falta": round(taxa, 4),
                 "exames": k["exames"] or 0, "cirurgias": k["cirurgias"] or 0,
                 "recebido_bruto": _r(rec["bruto"]), "recebido_liquido": _r(rec["liquido"]),
                 "a_conciliar": _r(rec["pendente"])},
        "serie_semanal": serie,
        "por_convenio": faturamento(con, f)["por_convenio"],
    }


def faturamento(con, f):
    w, p = _filtro(f)
    por_conv = _linhas(con.execute(f"""
        SELECT c.id, c.nome, COUNT(*) qtd, SUM(a.valor_bruto) bruto,
               SUM(CASE WHEN a.fat_status='a_faturar' THEN a.valor_bruto ELSE 0 END) a_faturar,
               SUM(CASE WHEN a.fat_status='faturado' THEN a.valor_bruto ELSE 0 END) faturado,
               SUM(CASE WHEN a.fat_status IN ('pago','particular') THEN a.valor_bruto ELSE 0 END) recebido,
               SUM(a.valor_glosa) glosa,
               SUM(COALESCE(i.valor,0)) imposto
        FROM atendimentos a JOIN convenios c ON c.id=a.convenio_id
        LEFT JOIN impostos i ON i.atendimento_id=a.id
        WHERE {w} AND a.status='realizado' GROUP BY c.id ORDER BY bruto DESC""", p))
    por_cat = _linhas(con.execute(f"""
        SELECT c.nome convenio, a.categoria, COUNT(*) qtd, SUM(a.valor_bruto) bruto
        FROM atendimentos a JOIN convenios c ON c.id=a.convenio_id
        WHERE {w} AND a.status='realizado' GROUP BY c.id, a.categoria ORDER BY c.nome, a.categoria""", p))
    for r in por_conv:
        for k in ("bruto", "a_faturar", "faturado", "recebido", "glosa", "imposto"):
            r[k] = _r(r[k])
    return {"por_convenio": por_conv, "por_convenio_categoria": por_cat}


def repasse(con, f, regras=None):
    """Repasse por médico. Filtro de médico aplica-se ao beneficiário."""
    regras = regras or R.carregar()
    w, p = _filtro(f, com_medico=False)
    extra, par = "", list(p)
    if f.get("medico"):
        extra, par = " AND r.beneficiario = ?", p + [f["medico"]]
    linhas = _linhas(con.execute(f"""
        SELECT m.id, m.nome,
            SUM(CASE WHEN a.categoria='consulta' THEN r.valor ELSE 0 END) consultas,
            SUM(CASE WHEN a.categoria='exame' THEN r.valor ELSE 0 END) exames,
            SUM(CASE WHEN a.categoria='procedimento' THEN r.valor ELSE 0 END) procedimentos,
            SUM(CASE WHEN a.categoria='cirurgia' AND e.papel='principal' THEN r.valor ELSE 0 END) cir_principal,
            SUM(CASE WHEN a.categoria='cirurgia' AND e.papel='auxiliar' THEN r.valor ELSE 0 END) cir_auxiliar,
            SUM(r.valor) total,
            SUM(CASE WHEN a.medico_id=m.id THEN a.valor_bruto ELSE 0 END) producao_bruta
        FROM repasses r JOIN atendimentos a ON a.id=r.atendimento_id
        JOIN medicos m ON m.id=r.beneficiario
        LEFT JOIN cirurgia_equipe e ON e.atendimento_id=a.id AND e.medico_id=m.id
        WHERE {w}{extra} GROUP BY m.id ORDER BY total DESC""", par))
    for l in linhas:
        for k in list(l):
            if k not in ("id", "nome"):
                l[k] = _r(l[k])
        l["regra"] = f"{int(R.pct_medico(regras, l['id'], f['fim']) * 100)}/" \
                     f"{100 - int(R.pct_medico(regras, l['id'], f['fim']) * 100)}"
    lc = lentes_resumo_honorarios(con, f, regras)
    return {"por_medico": linhas, "honorarios_lentes": lc,
            "obs": "Repasse calculado sobre o valor bruto, conforme config/regras.json. "
                   "Honorários de lentes de contato aparecem à parte."}


def atendimentos(con, f):
    w, p = _filtro(f)
    por_medico = _linhas(con.execute(f"""
        SELECT m.nome, SUM(a.status='realizado') realizadas, SUM(a.status='falta') faltas,
               SUM(a.status='cancelado') canceladas, COUNT(*) agendadas
        FROM atendimentos a JOIN medicos m ON m.id=a.medico_id
        WHERE {w} AND a.categoria='consulta' GROUP BY m.id ORDER BY realizadas DESC""", p))
    por_conv = _linhas(con.execute(f"""
        SELECT c.nome, SUM(a.status='realizado') realizadas, SUM(a.status='falta') faltas, COUNT(*) agendadas
        FROM atendimentos a JOIN convenios c ON c.id=a.convenio_id
        WHERE {w} AND a.categoria='consulta' GROUP BY c.id ORDER BY realizadas DESC""", p))
    for l in por_medico + por_conv:
        base = (l["realizadas"] or 0) + (l["faltas"] or 0)
        l["taxa_falta"] = round(l["faltas"] / base, 4) if base else 0
    tipos = _linhas(con.execute(f"""
        SELECT pr.grupo tipo, COUNT(*) qtd FROM atendimentos a JOIN procedimentos pr ON pr.codigo=a.procedimento
        WHERE {w} AND a.categoria='consulta' AND a.status='realizado' GROUP BY pr.grupo""", p))
    demo = _linhas(con.execute(f"""
        SELECT COALESCE(faixa_etaria,'não inf.') faixa, sexo, COUNT(*) qtd FROM atendimentos a
        WHERE {w} AND a.categoria='consulta' AND a.status='realizado' AND procedimento='CONS'
        GROUP BY faixa, sexo ORDER BY faixa""", p))
    for d in demo:  # supressão de grupos pequenos (LGPD)
        if d["qtd"] < MIN_GRUPO:
            d["qtd"] = None
            d["suprimido"] = True
    criancas = sum(d["qtd"] or 0 for d in demo if d["faixa"] == "0-11")
    return {"por_medico": por_medico, "por_convenio": por_conv, "tipos": tipos,
            "demografia": demo, "criancas": criancas,
            "obs": "Perfil demográfico considera só primeiras consultas (sem retorno). Grupos com menos de "
                   f"{MIN_GRUPO} pacientes aparecem como '<5'."}


def exames(con, f):
    w, p = _filtro(f)
    por_tipo = _linhas(con.execute(f"""
        SELECT pr.grupo tipo, a.local, COUNT(*) qtd, SUM(a.valor_bruto) bruto
        FROM atendimentos a JOIN procedimentos pr ON pr.codigo=a.procedimento
        WHERE {w} AND a.categoria='exame' AND a.status='realizado'
        GROUP BY pr.grupo, a.local ORDER BY qtd DESC""", p))
    por_local = _linhas(con.execute(f"""
        SELECT a.local, COUNT(*) qtd, SUM(a.valor_bruto) bruto FROM atendimentos a
        WHERE {w} AND a.categoria='exame' AND a.status='realizado' GROUP BY a.local ORDER BY qtd DESC""", p))
    por_medico = _linhas(con.execute(f"""
        SELECT m.nome, COUNT(*) qtd, SUM(a.valor_bruto) bruto FROM atendimentos a
        JOIN medicos m ON m.id=a.medico_id
        WHERE {w} AND a.categoria='exame' AND a.status='realizado' GROUP BY m.id ORDER BY qtd DESC""", p))
    for l in por_tipo + por_local + por_medico:
        l["bruto"] = _r(l["bruto"])
    return {"por_tipo": por_tipo, "por_local": por_local, "por_medico": por_medico}


def cirurgias(con, f, com_valores=True):
    w, p = _filtro(f, com_medico=False)
    extra, par = "", list(p)
    if f.get("medico"):
        extra = " AND EXISTS (SELECT 1 FROM cirurgia_equipe x WHERE x.atendimento_id=a.id AND x.medico_id=?)"
        par = p + [f["medico"]]
    base = f"FROM atendimentos a JOIN procedimentos pr ON pr.codigo=a.procedimento WHERE {w}{extra} " \
           f"AND a.categoria='cirurgia' AND a.status='realizado'"
    por_tipo = _linhas(con.execute(f"SELECT pr.grupo tipo, COUNT(*) qtd, SUM(a.valor_bruto) bruto {base} "
                                   "GROUP BY pr.grupo ORDER BY qtd DESC", par))
    por_cirurgiao = _linhas(con.execute(f"""
        SELECT m.nome, SUM(e.papel='principal') principal, SUM(e.papel='auxiliar') auxiliar,
               SUM(CASE WHEN e.papel='principal' THEN a.valor_bruto ELSE 0 END) bruto_principal,
               SUM(COALESCE(r.valor,0)) repasse
        FROM cirurgia_equipe e JOIN atendimentos a ON a.id=e.atendimento_id
        JOIN procedimentos pr ON pr.codigo=a.procedimento
        JOIN medicos m ON m.id=e.medico_id
        LEFT JOIN repasses r ON r.atendimento_id=a.id AND r.beneficiario=e.medico_id
        WHERE {w}{extra} AND a.categoria='cirurgia' AND a.status='realizado'
        GROUP BY m.id ORDER BY principal DESC""", par))
    recentes = _linhas(con.execute(f"""
        SELECT a.id, a.data, pr.grupo tipo, (SELECT nome FROM convenios WHERE id=a.convenio_id) convenio,
               a.valor_bruto bruto,
               (SELECT GROUP_CONCAT(m.nome || CASE e.papel WHEN 'principal' THEN ' (principal)' ELSE ' (aux.)' END, '; ')
                FROM cirurgia_equipe e JOIN medicos m ON m.id=e.medico_id WHERE e.atendimento_id=a.id) equipe
        {base} ORDER BY a.data DESC, a.id DESC LIMIT 40""", par))
    if not com_valores:
        for l in por_tipo + recentes:
            l.pop("bruto", None)
        for l in por_cirurgiao:
            l.pop("bruto_principal", None); l.pop("repasse", None)
    else:
        for l in por_tipo + por_cirurgiao + recentes:
            for k in ("bruto", "bruto_principal", "repasse"):
                if k in l:
                    l[k] = _r(l[k])
    return {"por_tipo": por_tipo, "por_cirurgiao": por_cirurgiao, "recentes": recentes}


def recebimentos(con, f, so_login=None):
    cond, par = "data BETWEEN ? AND ?", [f["inicio"], f["fim"]]
    if so_login:
        cond += " AND lancado_por = ?"; par.append(so_login)
    por_meio = _linhas(con.execute(f"""
        SELECT meio, COUNT(*) qtd, SUM(valor_bruto) bruto, SUM(taxa) taxa, SUM(valor_liquido) liquido,
               SUM(CASE WHEN conciliado=0 THEN valor_bruto ELSE 0 END) a_conciliar
        FROM recebimentos WHERE {cond} GROUP BY meio ORDER BY bruto DESC""", par))
    por_modalidade = _linhas(con.execute(f"""
        SELECT meio, modalidade, COUNT(*) qtd, SUM(valor_bruto) bruto, SUM(taxa) taxa
        FROM recebimentos WHERE {cond} GROUP BY meio, modalidade ORDER BY meio, modalidade""", par))
    por_origem = _linhas(con.execute(f"""
        SELECT origem, categoria, COUNT(*) qtd, SUM(valor_bruto) bruto
        FROM recebimentos WHERE {cond} GROUP BY origem, categoria ORDER BY origem, bruto DESC""", par))
    lista = _linhas(con.execute(f"""
        SELECT id, data, meio, modalidade, parcelas, valor_bruto, taxa, valor_liquido, categoria, descricao,
               origem, lancado_por, conciliado FROM recebimentos
        WHERE {cond} AND (origem='manual' OR conciliado=0) ORDER BY data DESC, id DESC LIMIT 100""", par))
    for l in por_meio + por_modalidade + por_origem:
        for k in ("bruto", "taxa", "liquido", "a_conciliar"):
            if k in l:
                l[k] = _r(l[k])
    return {"por_meio": por_meio, "por_modalidade": por_modalidade, "por_origem": por_origem,
            "lancamentos": lista}


def lentes_resumo_honorarios(con, f, regras=None):
    regras = regras or R.carregar()
    pct = regras["lentes_contato"]["pct_honorario_para_medico"]
    cond, par = "p.data BETWEEN ? AND ? AND p.status<>'cancelado'", [f["inicio"], f["fim"]]
    if f.get("medico"):
        cond += " AND p.medico_id=?"; par.append(f["medico"])
    linhas = _linhas(con.execute(f"""
        SELECT m.nome, COUNT(*) pedidos, SUM(p.honorario_medico) honorarios
        FROM lc_pedidos p JOIN medicos m ON m.id=p.medico_id WHERE {cond} GROUP BY m.id ORDER BY honorarios DESC""",
                                 par))
    for l in linhas:
        l["honorarios"] = _r(l["honorarios"])
        l["medico"] = _r(l["honorarios"] * pct)
        l["clinica"] = _r(l["honorarios"] - l["medico"])
    return linhas


def lentes(con, f, laboratorio=None, tipo=None, regras=None):
    regras = regras or R.carregar()
    pct = regras["lentes_contato"]["pct_honorario_para_medico"]
    cond, par = ["1=1"], []
    if laboratorio:
        cond.append("p.laboratorio_id=?"); par.append(laboratorio)
    if tipo:
        cond.append("p.tipo=?"); par.append(tipo)
    w = " AND ".join(cond)
    estoque = _linhas(con.execute(f"""
        SELECT p.id, l.nome laboratorio, p.nome produto, p.tipo, p.descarte, p.custo, p.preco_venda,
               p.estoque_minimo, COALESCE((SELECT SUM(quantidade) FROM lc_estoque_mov m WHERE m.produto_id=p.id),0) saldo,
               COALESCE((SELECT SUM(quantidade) FROM lc_pedidos x WHERE x.produto_id=p.id
                         AND x.status IN ('solicitado','a_caminho')),0) a_caminho
        FROM lc_produtos p JOIN laboratorios l ON l.id=p.laboratorio_id WHERE {w}
        ORDER BY l.nome, p.tipo, p.nome""", par))
    for e in estoque:
        e["alerta"] = e["saldo"] <= e["estoque_minimo"]
    pw = w + " AND x.data BETWEEN ? AND ?"
    pp = par + [f["inicio"], f["fim"]]
    pedidos = _linhas(con.execute(f"""
        SELECT x.id, x.data, l.nome laboratorio, p.nome produto, p.tipo, x.quantidade, x.valor_lente,
               x.honorario_medico, x.status, (SELECT nome FROM medicos WHERE id=x.medico_id) medico
        FROM lc_pedidos x JOIN lc_produtos p ON p.id=x.produto_id JOIN laboratorios l ON l.id=p.laboratorio_id
        WHERE {pw} ORDER BY x.data DESC, x.id DESC LIMIT 200""", pp))
    resumo = _linhas(con.execute(f"""
        SELECT l.nome laboratorio, p.tipo, COUNT(*) pedidos, SUM(x.quantidade) caixas,
               SUM(x.valor_lente) venda_lentes, SUM(p.custo * x.quantidade) custo_lentes,
               SUM(x.honorario_medico) honorarios
        FROM lc_pedidos x JOIN lc_produtos p ON p.id=x.produto_id JOIN laboratorios l ON l.id=p.laboratorio_id
        WHERE {pw} AND x.status<>'cancelado' GROUP BY l.id, p.tipo ORDER BY l.nome, p.tipo""", pp))
    for r in resumo:
        r["margem_lentes"] = _r((r["venda_lentes"] or 0) - (r["custo_lentes"] or 0))
        r["honorario_medico"] = _r((r["honorarios"] or 0) * pct)
        r["honorario_clinica"] = _r((r["honorarios"] or 0) - r["honorario_medico"])
        for k in ("venda_lentes", "custo_lentes", "honorarios"):
            r[k] = _r(r[k])
    pw2, pp2 = ("WHERE k.laboratorio_id=?", [laboratorio]) if laboratorio else ("", [])
    pacotes = _linhas(con.execute(f"""SELECT k.id, l.nome laboratorio, k.descricao, k.qtd_caixas, k.preco
        FROM lc_pacotes k JOIN laboratorios l ON l.id=k.laboratorio_id {pw2} ORDER BY l.nome""", pp2))
    return {"estoque": estoque, "pedidos": pedidos, "resumo": resumo, "pacotes": pacotes,
            "laboratorios": _linhas(con.execute("SELECT id, nome FROM laboratorios ORDER BY nome")),
            "tipos": [r[0] for r in con.execute("SELECT DISTINCT tipo FROM lc_produtos ORDER BY tipo")],
            "produtos": _linhas(con.execute("SELECT p.id, p.nome, l.nome laboratorio, p.tipo, p.preco_venda "
                                            "FROM lc_produtos p JOIN laboratorios l ON l.id=p.laboratorio_id "
                                            "ORDER BY l.nome, p.nome"))}


def lio(con):
    resumo = _linhas(con.execute("""SELECT tipo, situacao, COUNT(*) qtd FROM lio_itens
        WHERE situacao IN ('a_caminho','em_estoque','consignada') GROUP BY tipo, situacao ORDER BY tipo"""))
    itens = _linhas(con.execute("""SELECT * FROM lio_itens WHERE situacao IN ('a_caminho','em_estoque','consignada')
        ORDER BY CASE situacao WHEN 'a_caminho' THEN 0 ELSE 1 END, previsao_chegada, tipo, dioptria"""))
    usadas = con.execute("SELECT COUNT(*) FROM lio_itens WHERE situacao='utilizada' "
                         "AND data_situacao >= date('now','-30 day')").fetchone()[0]
    return {"resumo": resumo, "itens": itens, "utilizadas_30d": usadas,
            "atualizado_em": con.execute("SELECT MAX(atualizado_em) FROM lio_itens").fetchone()[0]}


def auditoria(con, limite=300):
    return _linhas(con.execute("SELECT * FROM auditoria ORDER BY id DESC LIMIT ?", (limite,)))
