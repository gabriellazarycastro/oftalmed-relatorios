"""Cria a base de relatórios com DADOS DE EXEMPLO (fictícios).

Uso: python3 -m app.seed [--recriar]
"""
import random
import sys
from datetime import date, datetime, timedelta

from . import db, regras as R, seguranca as S
from .conectores.base import sincronizar
from .conectores.exemplo import FonteExemplo

SENHA_DEMO = "demo-oftalmed-2026"
USUARIOS_DEMO = [
    ("gabriel", "Gabriel (administração)", "diretoria"),
    ("silvano", "Dr. Silvano (fundador)", "diretoria"),
    ("mihael", "Dr. Mihael (fundador)", "diretoria"),
    ("bruna", "Bruna (financeiro)", "financeiro"),
    ("faturista", "Faturista de convênios", "faturamento"),
    ("cirurgias", "Responsável pelas cirurgias", "cirurgias"),
    ("lentes", "Equipe de lentes de contato", "lentes"),
]

LABS = [("LA", "Laboratório Alfa (exemplo)"), ("LB", "Laboratório Beta (exemplo)"),
        ("LG", "Laboratório Gama (exemplo)"), ("LD", "Laboratório Delta (exemplo)")]
# id, lab, nome, tipo, descarte, custo, preço
PRODUTOS_LC = [
    ("LC01", "LA", "Alfa Daily", "Gelatinosa esférica", "Diário", 90, 160),
    ("LC02", "LA", "Alfa Month", "Gelatinosa esférica", "Mensal", 70, 130),
    ("LC03", "LA", "Alfa Toric", "Tórica", "Mensal", 120, 220),
    ("LC04", "LB", "Beta Multi", "Multifocal", "Mensal", 160, 290),
    ("LC05", "LB", "Beta Toric Daily", "Tórica", "Diário", 150, 260),
    ("LC06", "LB", "Beta Comfort", "Gelatinosa esférica", "Quinzenal", 60, 115),
    ("LC07", "LG", "Gama RGP", "Rígida (RGP)", "Anual", 450, 850),
    ("LC08", "LG", "Gama Escleral", "Escleral", "Anual", 1200, 2300),
    ("LC09", "LG", "Gama Ortho-K", "Ortho-K", "Anual", 1400, 2800),
    ("LC10", "LD", "Delta Kids", "Controle de miopia", "Diário", 180, 330),
    ("LC11", "LD", "Delta Multi Daily", "Multifocal", "Diário", 190, 340),
]
LIO_MODELOS = [  # fabricante, modelo, tipo, custo
    ("Fabricante A", "A-Mono", "Monofocal", 450), ("Fabricante A", "A-Toric", "Tórica", 1600),
    ("Fabricante B", "B-Multi", "Multifocal", 3200), ("Fabricante B", "B-EDOF", "EDOF", 2900),
    ("Fabricante C", "C-Mono", "Monofocal", 380), ("Fabricante C", "C-Toric", "Tórica", 1500),
]


def popular(con, inicio=None, fim=None, semente=7):
    rnd = random.Random(semente)
    fim = fim or date.today()
    inicio = inicio or date(fim.year, fim.month, 1) - timedelta(days=150)
    inicio = inicio.replace(day=1)
    agora = datetime.now().isoformat(timespec="seconds")
    regras = R.carregar()

    n = sincronizar(con, FonteExemplo(inicio, fim), regras)

    for login, nome, perfil in USUARIOS_DEMO:
        S.criar_usuario(con, login, nome, perfil, SENHA_DEMO)

    # Recebimentos manuais: cirurgias (Pix/cartão) e cartão fora do Clinic
    d = inicio
    while d <= fim:
        if d.weekday() < 5:
            for _ in range(rnd.choices([0, 1, 2, 3], weights=[30, 35, 25, 10])[0]):
                meio = rnd.choice(["Pix", "Cielo", "Stone", "Itaú"])
                mod = "avista" if meio == "Pix" else rnd.choice(["credito", "parcelado"])
                valor = rnd.choice([1800, 3500, 5500, 6000, 7200, 9000])
                taxa = R.taxa_maquininha(regras, meio, mod, valor)
                con.execute("""INSERT INTO recebimentos (data,meio,modalidade,parcelas,valor_bruto,taxa,valor_liquido,
                    categoria,descricao,origem,lancado_por,conciliado,criado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (d.isoformat(), meio, mod, rnd.randint(2, 10) if mod == "parcelado" else 1, valor, taxa,
                             valor - taxa, "cirurgia", "Pagamento particular de cirurgia", "manual", "cirurgias",
                             1 if (fim - d).days > 7 else 0, agora))
            if rnd.random() < 0.25:
                meio = rnd.choice(["Cielo", "Stone"])
                valor = rnd.choice([120, 250, 380, 600])
                taxa = R.taxa_maquininha(regras, meio, "credito", valor)
                con.execute("""INSERT INTO recebimentos (data,meio,modalidade,parcelas,valor_bruto,taxa,valor_liquido,
                    categoria,descricao,origem,lancado_por,conciliado,criado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (d.isoformat(), meio, "credito", 1, valor, taxa, valor - taxa, "outros",
                             "Venda no cartão fora do Clinic (ex.: produto/colírio)", "manual", "bruna",
                             1 if (fim - d).days > 7 else 0, agora))
        d += timedelta(days=1)

    # Lentes de contato
    con.executemany("INSERT OR REPLACE INTO laboratorios VALUES (?,?)", LABS)
    for p in PRODUTOS_LC:
        con.execute("INSERT OR REPLACE INTO lc_produtos VALUES (?,?,?,?,?,?,?,?)", (*p, 3))
    con.executemany("INSERT INTO lc_pacotes (laboratorio_id,descricao,qtd_caixas,preco) VALUES (?,?,?,?)", [
        ("LA", "Pacote anual Alfa Daily (8 caixas)", 8, 1150), ("LA", "Pacote semestral Alfa Toric (6 caixas)", 6, 1180),
        ("LB", "Pacote anual Beta Multi (12 caixas)", 12, 3100), ("LD", "Pacote controle de miopia (12 caixas)", 12, 3500),
    ])
    medicos_lc = ["M04", "M06"]
    for p in PRODUTOS_LC:
        con.execute("INSERT INTO lc_estoque_mov (produto_id,data,quantidade,motivo,lancado_por,criado_em) "
                    "VALUES (?,?,?,?,?,?)", (p[0], inicio.isoformat(), rnd.randint(6, 20), "Inventário inicial",
                                             "lentes", agora))
    d = inicio
    while d <= fim:
        if d.weekday() < 5:
            for _ in range(rnd.choices([0, 1, 2, 3], weights=[25, 40, 25, 10])[0]):
                p = rnd.choices(PRODUTOS_LC, weights=[20, 15, 12, 10, 8, 10, 4, 2, 2, 6, 6])[0]
                qtd = rnd.choice([1, 2, 2, 4]) if p[4] != "Anual" else 1
                dias = (fim - d).days
                status = ("entregue" if dias > 20 else "recebido" if dias > 10 else
                          rnd.choice(["solicitado", "a_caminho"]))
                if rnd.random() < 0.03:
                    status = "cancelado"
                hon = rnd.choice([0, 250, 350]) if p[3] in ("Gelatinosa esférica", "Tórica", "Multifocal") else 600
                con.execute("""INSERT INTO lc_pedidos (data,produto_id,medico_id,quantidade,valor_lente,honorario_medico,
                    status,lancado_por,criado_em) VALUES (?,?,?,?,?,?,?,?,?)""",
                            (d.isoformat(), p[0], rnd.choice(medicos_lc), qtd, p[6] * qtd, hon, status, "lentes", agora))
                if status in ("recebido", "entregue"):
                    con.execute("INSERT INTO lc_estoque_mov (produto_id,data,quantidade,motivo,lancado_por,criado_em) "
                                "VALUES (?,?,?,?,?,?)", (p[0], d.isoformat(), qtd, "Entrada de pedido", "lentes", agora))
                if status == "entregue":
                    con.execute("INSERT INTO lc_estoque_mov (produto_id,data,quantidade,motivo,lancado_por,criado_em) "
                                "VALUES (?,?,?,?,?,?)", (p[0], d.isoformat(), -qtd, "Entrega ao paciente", "lentes", agora))
            if rnd.random() < 0.1:  # venda de pronta-entrega do estoque
                p = rnd.choice(PRODUTOS_LC[:6])
                con.execute("INSERT INTO lc_estoque_mov (produto_id,data,quantidade,motivo,lancado_por,criado_em) "
                            "VALUES (?,?,?,?,?,?)", (p[0], d.isoformat(), -1, "Venda pronta-entrega", "lentes", agora))
        d += timedelta(days=1)

    # Lentes intraoculares
    for _ in range(70):
        fab, mod, tipo, custo = rnd.choices(LIO_MODELOS, weights=[30, 8, 5, 5, 25, 6])[0]
        sit = rnd.choices(["em_estoque", "a_caminho", "consignada", "utilizada"], weights=[40, 15, 15, 30])[0]
        prev = (fim + timedelta(days=rnd.randint(1, 10))).isoformat() if sit == "a_caminho" else None
        if sit == "a_caminho" and rnd.random() < 0.15:
            prev = (fim - timedelta(days=rnd.randint(1, 4))).isoformat()  # atrasada
        con.execute("""INSERT INTO lio_itens (fabricante,modelo,tipo,dioptria,situacao,previsao_chegada,data_situacao,
            custo,lancado_por,atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (fab, mod, tipo, rnd.choice([x / 2 for x in range(30, 52)]), sit, prev,
                     (fim - timedelta(days=rnd.randint(0, 40))).isoformat(), custo, "cirurgias", agora))
    con.commit()
    return n


def main():
    if "--recriar" in sys.argv and db.CAMINHO_DB.exists():
        for suf in ("", "-wal", "-shm"):
            p = db.CAMINHO_DB.with_name(db.CAMINHO_DB.name + suf)
            if p.exists():
                p.unlink()
    con = db.conectar()
    db.criar_schema(con)
    if con.execute("SELECT COUNT(*) FROM atendimentos").fetchone()[0]:
        print("Base já tem dados. Use --recriar para apagar e gerar de novo.")
        return
    n = popular(con)
    print(f"Base criada em {db.CAMINHO_DB} com {n} registros sincronizados da fonte de exemplo.")
    print(f"Usuários de demonstração (senha '{SENHA_DEMO}'): " + ", ".join(u[0] for u in USUARIOS_DEMO))
    senha_admin = S.garantir_administrador(con)
    if senha_admin:
        print("\n=== ADMINISTRADOR ===")
        print("  login: admin")
        print(f"  senha temporária: {senha_admin}")
        print("  (será pedida uma nova senha no primeiro acesso; esta senha não é mostrada de novo)")


if __name__ == "__main__":
    main()
