"""Base de relatórios (SQLite). Nenhuma tabela guarda identificação de paciente."""
import os
import sqlite3
from pathlib import Path

CAMINHO_DB = Path(os.environ.get("OFTALMED_DB",
                                 Path(__file__).resolve().parent.parent / "dados" / "relatorios.db"))

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS medicos (
    id TEXT PRIMARY KEY, nome TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS convenios (
    id TEXT PRIMARY KEY, nome TEXT NOT NULL, particular INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS procedimentos (
    codigo TEXT PRIMARY KEY, nome TEXT NOT NULL,
    categoria TEXT NOT NULL CHECK (categoria IN ('consulta','exame','cirurgia','procedimento')),
    grupo TEXT            -- ex.: Pentacam, Biometria, OCT, Catarata...
);

-- Fato principal: um registro por procedimento agendado/realizado. Sem paciente.
CREATE TABLE IF NOT EXISTS atendimentos (
    id TEXT PRIMARY KEY,              -- id de origem do Clinic (sem relação com paciente)
    data TEXT NOT NULL,               -- AAAA-MM-DD
    medico_id TEXT NOT NULL REFERENCES medicos(id),
    convenio_id TEXT NOT NULL REFERENCES convenios(id),
    procedimento TEXT NOT NULL REFERENCES procedimentos(codigo),
    categoria TEXT NOT NULL,
    local TEXT CHECK (local IN ('consultorio','diagnostico','externo','centro_cirurgico')),
    status TEXT NOT NULL CHECK (status IN ('realizado','falta','cancelado')),
    valor_bruto REAL NOT NULL DEFAULT 0,
    fat_status TEXT CHECK (fat_status IN ('particular','a_faturar','faturado','pago','glosado')),
    valor_glosa REAL NOT NULL DEFAULT 0,
    sexo TEXT CHECK (sexo IN ('F','M','N')),          -- N = não informado
    faixa_etaria TEXT,                                -- 0-11, 12-17, 18-39, 40-59, 60+
    atualizado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_at_data ON atendimentos(data);
CREATE INDEX IF NOT EXISTS ix_at_medico ON atendimentos(medico_id, data);

CREATE TABLE IF NOT EXISTS cirurgia_equipe (
    atendimento_id TEXT NOT NULL REFERENCES atendimentos(id) ON DELETE CASCADE,
    medico_id TEXT NOT NULL REFERENCES medicos(id),
    papel TEXT NOT NULL CHECK (papel IN ('principal','auxiliar')),
    PRIMARY KEY (atendimento_id, medico_id)
);

-- Repasse calculado (snapshot da regra vigente no cálculo)
CREATE TABLE IF NOT EXISTS repasses (
    atendimento_id TEXT NOT NULL REFERENCES atendimentos(id) ON DELETE CASCADE,
    beneficiario TEXT NOT NULL,       -- medico_id ou 'CLINICA'
    valor REAL NOT NULL,
    PRIMARY KEY (atendimento_id, beneficiario)
);
CREATE TABLE IF NOT EXISTS impostos (
    atendimento_id TEXT PRIMARY KEY REFERENCES atendimentos(id) ON DELETE CASCADE,
    valor REAL NOT NULL
);

-- Entradas de dinheiro (Clinic + lançamentos manuais)
CREATE TABLE IF NOT EXISTS recebimentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origem_id TEXT UNIQUE,            -- id no Clinic (evita duplicar na sincronização)
    data TEXT NOT NULL,
    meio TEXT NOT NULL CHECK (meio IN ('Cielo','Itaú','Stone','Pix','Dinheiro')),
    modalidade TEXT NOT NULL CHECK (modalidade IN ('debito','credito','parcelado','avista')),
    parcelas INTEGER NOT NULL DEFAULT 1,
    valor_bruto REAL NOT NULL CHECK (valor_bruto > 0),
    taxa REAL NOT NULL DEFAULT 0,
    valor_liquido REAL NOT NULL,
    categoria TEXT NOT NULL,          -- consulta, exame, cirurgia, lentes, outros
    descricao TEXT,                   -- texto livre SEM nome de paciente
    origem TEXT NOT NULL CHECK (origem IN ('clinic','manual')),
    lancado_por TEXT,
    conciliado INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rec_data ON recebimentos(data);

-- Lentes de contato
CREATE TABLE IF NOT EXISTS laboratorios (id TEXT PRIMARY KEY, nome TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lc_produtos (
    id TEXT PRIMARY KEY,
    laboratorio_id TEXT NOT NULL REFERENCES laboratorios(id),
    nome TEXT NOT NULL,
    tipo TEXT NOT NULL,               -- Gelatinosa esférica, Tórica, Multifocal, Rígida (RGP), Escleral, Ortho-K
    descarte TEXT,                    -- diário, quinzenal, mensal, anual
    custo REAL NOT NULL, preco_venda REAL NOT NULL,
    estoque_minimo INTEGER NOT NULL DEFAULT 2
);
CREATE TABLE IF NOT EXISTS lc_estoque_mov (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produto_id TEXT NOT NULL REFERENCES lc_produtos(id),
    data TEXT NOT NULL, quantidade INTEGER NOT NULL,   -- + entrada, - saída
    motivo TEXT NOT NULL, lancado_por TEXT, criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lc_pedidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    produto_id TEXT NOT NULL REFERENCES lc_produtos(id),
    medico_id TEXT REFERENCES medicos(id),
    quantidade INTEGER NOT NULL CHECK (quantidade > 0),
    valor_lente REAL NOT NULL, honorario_medico REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('solicitado','a_caminho','recebido','entregue','cancelado')),
    pacote_id INTEGER REFERENCES lc_pacotes(id),
    lancado_por TEXT, criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lc_pacotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    laboratorio_id TEXT NOT NULL REFERENCES laboratorios(id),
    descricao TEXT NOT NULL, qtd_caixas INTEGER NOT NULL, preco REAL NOT NULL,
    ativo INTEGER NOT NULL DEFAULT 1
);

-- Lentes intraoculares
CREATE TABLE IF NOT EXISTS lio_itens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fabricante TEXT NOT NULL, modelo TEXT NOT NULL,
    tipo TEXT NOT NULL,               -- Monofocal, Tórica, Multifocal, EDOF
    dioptria REAL NOT NULL,
    situacao TEXT NOT NULL CHECK (situacao IN ('a_caminho','em_estoque','consignada','utilizada','devolvida')),
    previsao_chegada TEXT, data_situacao TEXT NOT NULL,
    custo REAL, lancado_por TEXT, atualizado_em TEXT NOT NULL
);

-- Segurança
CREATE TABLE IF NOT EXISTS usuarios (
    login TEXT PRIMARY KEY, nome TEXT NOT NULL, perfil TEXT NOT NULL,
    senha_hash TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,
    tentativas_falhas INTEGER NOT NULL DEFAULT 0, bloqueado_ate TEXT,
    trocar_senha INTEGER NOT NULL DEFAULT 0      -- 1 = precisa trocar a senha no próximo acesso
);
CREATE TABLE IF NOT EXISTS sessoes (
    token_hash TEXT PRIMARY KEY, login TEXT NOT NULL REFERENCES usuarios(login),
    expira_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL, login TEXT, acao TEXT NOT NULL, recurso TEXT, ip TEXT, detalhe TEXT
);

CREATE TABLE IF NOT EXISTS sincronizacao (
    fonte TEXT PRIMARY KEY, ultima_execucao TEXT NOT NULL, registros INTEGER NOT NULL
);
"""


def conectar(caminho=None):
    caminho = Path(caminho or CAMINHO_DB)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    if os.environ.get("OFTALMED_SEM_WAL") != "1":  # no navegador (Pyodide) não há WAL
        con.execute("PRAGMA journal_mode = WAL")
    return con


def criar_schema(con):
    con.executescript(SCHEMA)
    # migração de bases criadas antes da coluna trocar_senha
    cols = {r["name"] for r in con.execute("PRAGMA table_info(usuarios)")}
    if "trocar_senha" not in cols:
        con.execute("ALTER TABLE usuarios ADD COLUMN trocar_senha INTEGER NOT NULL DEFAULT 0")
    con.commit()
