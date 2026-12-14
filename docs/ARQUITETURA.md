# Oftalmed — Sistema de Relatórios Administrativos

Arquitetura e plano por etapas. Versão 0.1, dezembro de 2026.

## 1. Objetivo

Tirar da Bruna e da faturista o trabalho de montar relatórios à mão (PDF, cópia da tela, planilha) e dar ao Gabriel e aos fundadores (Dr. Silvano e Dr. Mihael) um painel atualizado **em até algumas horas**, com:

- faturamento por convênio e por médico, já com as regras de repasse e o imposto de cada operação;
- consultas e faltas;
- exames do setor de diagnóstico, do consultório e externos (Pentacam, biometria, OCT, retinografia etc.);
- cirurgias com cirurgião principal e auxiliares;
- recebimentos por Cielo, Itaú, Stone, Pix e dinheiro, incluindo os lançados à mão;
- lentes de contato (estoque, pedidos, pacotes, honorário × clínica) e lentes intraoculares (em estoque e a caminho).

O Clinic (RISC) **continua sendo o sistema principal**. O sistema de relatórios só lê dele e nunca escreve nele.

## 2. Visão geral

```
 ┌──────────────── SERVIDOR DA CLÍNICA (rede interna) ────────────────┐
 │                                                                     │
 │  Clinic / RISC ──(API RISC ou usuário SOMENTE LEITURA no banco)──┐  │
 │                                                                  ▼  │
 │                                    ┌─────────────────────────────┐  │
 │                                    │ CONECTOR (ETL) a cada 15 min│  │
 │                                    │ 1. lê só o que mudou         │  │
 │                                    │ 2. ANONIMIZA na origem:      │  │
 │                                    │    descarta nome, CPF,       │  │
 │                                    │    prontuário, telefone;     │  │
 │                                    │    nascimento → faixa etária │  │
 │                                    │ 3. grava fatos agregáveis    │  │
 │                                    └──────────────┬──────────────┘  │
 └───────────────────────────────────────────────────┼─────────────────┘
                                                     │ só dados anonimizados (HTTPS)
                                                     ▼
 ┌────────────────────── BASE DE RELATÓRIOS ───────────────────────────┐
 │ fatos: atendimentos, exames, cirurgias+equipe, recebimentos,        │
 │        lentes de contato, LIO, impostos                              │
 │ cadastros: médicos, convênios, procedimentos, laboratórios           │
 │ regras: repasse, divisão de cirurgia, alíquotas (versionadas)        │
 │ segurança: usuários, perfis, sessões, registro de acessos            │
 └────────────────────────────────┬────────────────────────────────────┘
                                  │
          ┌───────────────────────┼─────────────────────────┐
          ▼                       ▼                         ▼
  Painel web / app (PWA)   Lançamentos manuais       Exportação CSV/Excel
  por perfil               (Pix, cartão, lentes,     para contabilidade
                            LIO, compras fora do
                            Clinic)
```

### Decisões e motivos

| Decisão | Motivo |
|---|---|
| Base de relatórios **separada** do Clinic | Não pesa no Clinic, não arrisca os 80 mil cadastros, e permite juntar dados que o Clinic não tem (maquininhas, lentes, compras manuais). |
| Conector **incremental** a cada 15 min | Atende "tempo real ou quase". Consulta pequena e frequente (só registros alterados) em vez de uma pesada por mês. |
| **Anonimizar na origem** (dentro do servidor da clínica) | Nome, CPF, prontuário e documentos nunca saem do servidor. A base de relatórios guarda só sexo, faixa etária e se é criança. Se a base vazar, não há paciente identificável. |
| Regras de repasse e alíquotas em **arquivo de configuração versionado** | Mudou o percentual de um médico? Altera-se a regra com data de início, e o histórico continua correto. Nada fica "escondido" em fórmula de planilha. |
| Lançamentos manuais **dentro do sistema** | Substitui planilhas paralelas; cada lançamento tem autor, data e trilha de auditoria. |
| Painel em **página web responsiva (PWA)** | Funciona no computador e no celular sem publicar app em loja. Pode virar app instalável depois. |

### Duas formas de ler o Clinic (a definir com a RISC)

1. **API da RISC** (preferida, se cobrir os dados). Já existe um bot usando a API para agenda e cadastro. Falta saber se cobre financeiro, produção, cirurgias e equipe cirúrgica.
2. **Usuário somente leitura no banco do Clinic**, criado pela RISC ou pelo TI, com acesso só às tabelas necessárias (ou a *views* preparadas pela RISC). Exige confirmar com a RISC que isso não fere o contrato nem o suporte.

O código já separa isso: `app/conectores/base.py` define o que o conector precisa entregar, e há um conector de exemplo. Quando a forma de acesso for definida, escreve-se só o conector novo; painel, regras e banco não mudam.

**Perguntas para levar à RISC** estão em `docs/PERGUNTAS_RISC.md`.

## 3. Modelo de dados (resumo)

Nenhuma tabela tem nome, CPF, prontuário, telefone ou endereço de paciente.

| Tabela | Conteúdo | Origem |
|---|---|---|
| `atendimentos` | data, médico, convênio, procedimento, categoria (consulta/exame/cirurgia), local (consultório/diagnóstico/externo), status (realizado/falta/cancelado), valor bruto, status de faturamento do convênio, glosa, **sexo, faixa etária** | Clinic |
| `cirurgia_equipe` | atendimento, médico, papel (principal/auxiliar) | Clinic |
| `recebimentos` | data, meio (Cielo, Itaú, Stone, Pix, dinheiro), modalidade (débito/crédito/parcelado), bruto, taxa, líquido, categoria, origem (Clinic ou manual), quem lançou, conciliado | Clinic + manual; depois arquivos das adquirentes |
| `lc_produtos`, `lc_estoque_mov`, `lc_pedidos`, `lc_pacotes` | lentes de contato por laboratório e tipo; pedidos; pacotes; honorário médico × clínica | Equipe de lentes (manual) ou sistema de estoque via API |
| `lio_itens` | lente intraocular: fabricante, modelo, tipo, dioptria, situação (a caminho, em estoque, consignada, utilizada), previsão de chegada | Pessoa das cirurgias (manual) |
| `medicos`, `convenios`, `procedimentos`, `laboratorios` | cadastros | Clinic + manual |
| `usuarios`, `sessoes`, `auditoria` | segurança | Sistema |

Regras de repasse e impostos ficam em `config/regras.json` (seção 5).

## 4. Perfis de acesso

| Perfil | Quem | Vê | Lança |
|---|---|---|---|
| `administrador` | Gabriel (ou quem ele indicar) | Tudo | Tudo, mais criar usuários, mudar perfil, redefinir senha, desbloquear e desativar |
| `diretoria` | Gabriel, Dr. Silvano, Dr. Mihael | Tudo, inclusive repasse por médico e auditoria | Tudo |
| `financeiro` | Bruna | Faturamento, repasse, impostos, recebimentos, lentes, LIO | Recebimentos, conciliação |
| `faturamento` | Faturista | Produção e faturamento por convênio, glosas. **Não vê repasse.** | — |
| `cirurgias` | Responsável pelas cirurgias | Cirurgias (sem valores de repasse), LIO, os próprios lançamentos | Recebimentos de Pix e cartão; LIO |
| `lentes` | Equipe de lentes de contato | Só lentes de contato | Lentes de contato (estoque, pedidos, pacotes) |

Permissões checadas **no servidor** (não basta esconder botão). Etapa futura: perfil `medico`, em que cada médico vê só a própria produção e o próprio repasse.

## 5. Regras de negócio configuráveis

`config/regras.json` (valores de exemplo; **precisam ser validados pela Bruna e pelo contador**):

- **Repasse padrão:** 50% médico / 50% clínica, sobre o valor bruto.
- **Exceção por médico:** um médico com 70% / 30%.
- **Cirurgia:** parte da equipe médica sobre o bruto. Cada auxiliar recebe um percentual fixo do bruto, e o principal fica com o restante da parte médica.
- **Exames:** percentual por local (consultório, diagnóstico, externo). O valor é provisório.
- **Lentes de contato:** honorário médico de adaptação separado da margem da clínica sobre a lente.
- **Impostos:** alíquota efetiva por tipo de receita (serviço médico, venda de produto). O regime tributário exato (Simples, Lucro Presumido, equiparação hospitalar etc.) vem do contador.
- Cada regra tem **vigência** (`vigente_desde`). Uma mudança de percentual não altera meses passados.

## 6. LGPD e segurança

| Exigência | Como é atendida |
|---|---|
| Minimização / anonimização na origem | O conector recebe o registro do Clinic e só repassa campos de uma **lista permitida**. Data de nascimento vira faixa etária (0–11, 12–17, 18–39, 40–59, 60+), e o restante é descartado antes de gravar. O teste `tests/test_anonimizacao.py` garante que nenhum campo identificador passe. |
| Agregados pequenos | Quando um grupo tem menos de 5 pacientes, o painel mostra "<5" no perfil demográfico, para evitar reidentificação. |
| Login e perfil | Usuário individual (nada de senha compartilhada), criado pelo administrador. Senha temporária gerada pelo sistema, com troca obrigatória no 1º acesso e após redefinição. Mínimo de 10 caracteres, com letras e números. Senha guardada com *scrypt*. Sessão expira em 8 h. Bloqueio de 15 min após 5 tentativas erradas. Mudar perfil ou desativar encerra a sessão na hora. |
| Registro de acessos | Todo login, consulta a relatório, exportação e lançamento é gravado em `auditoria` (quem, quando, o quê, IP). Só a diretoria consulta. |
| Criptografia | Em trânsito: HTTPS obrigatório (proxy reverso com certificado, ex.: Caddy). Em repouso: disco do servidor criptografado (BitLocker/LUKS) e backups criptografados. Dados bancários de médicos, se entrarem, ficam cifrados campo a campo e visíveis só para diretoria e financeiro. |
| Repasse e conta de médico são dados pessoais | Só `diretoria` e `financeiro` veem repasse por médico. A faturista vê produção por convênio, sem repasse. |
| Acesso de fora da clínica | Na etapa 1, só na rede interna ou por VPN. Para abrir ao celular fora da clínica: VPN (ex.: WireGuard/Tailscale) ou hospedagem com 2FA. Decisão da diretoria. |
| Retenção | Dados anonimizados podem ser guardados por prazo longo. Logs de auditoria, por pelo menos 6 meses (sugestão: 5 anos). |
| Documentação | Registrar este tratamento no inventário de dados da clínica (ROPA) e informar o encarregado (DPO). |

## 7. Plano por etapas

Cada etapa entrega algo usável. A ordem prioriza **aliviar a Bruna**.

| Etapa | Entrega | Depende de | Prazo indicativo |
|---|---|---|---|
| **0 — Protótipo (esta entrega)** | Painel com dados de exemplo, perfis, regras de repasse, lançamentos manuais, auditoria. Serve para validar telas e regras com Gabriel, Bruna e fundadores. | — | pronto |
| **1 — Validar regras** | Bruna e contador conferem `regras.json`: percentuais, divisão de cirurgia, exames, lentes, alíquotas. Lista real de médicos, convênios e procedimentos. | Reunião de 1 h com Bruna + contador | 1 semana |
| **2 — Ligar no Clinic** | Resposta da RISC (API ou leitura do banco). Conector real de atendimentos, cirurgias e recebimentos do Clinic. Instalação no servidor da clínica, com HTTPS. Conferir um mês fechado contra o PDF do Clinic. | **Autorização do Gabriel** + RISC | 2–4 semanas |
| **3 — Uso diário pela Bruna** | Recebimentos manuais substituem a planilha. Fechamento de repasse mensal em 1 clique (CSV/Excel por médico). Conciliação Clinic × maquininha marcada no sistema. | Etapa 2 | 2 semanas |
| **4 — Adquirentes** | Importar extratos de Cielo, Stone, Itaú (arquivo EDI/CSV exportado do portal, ou API das adquirentes) e conciliar automaticamente com o Clinic. Pix pelo extrato do banco, se a diretoria liberar. | Autorização + credenciais das adquirentes | 2–3 semanas |
| **5 — Lentes e LIO** | Equipe de lentes e de cirurgias lançando no sistema. Se houver sistema de estoque, integração por API. Alerta de estoque baixo e de LIO atrasada. | Etapa 2 | 2 semanas |
| **6 — Acesso externo e app** | VPN ou hospedagem com 2FA, com HTTPS válido. O app instalável (PWA) já está pronto no código: falta só o endereço HTTPS para instalar no iPhone dos fundadores. Resumo diário por e-mail/WhatsApp (só números agregados). | Decisão da diretoria | 1–2 semanas |
| **7 — Evoluções** | Perfil de médico (vê só o próprio repasse), metas e comparação com o ano anterior, glosas por convênio, previsão de caixa. | — | contínuo |

## 8. Tecnologia da versão 0.1

- Python 3 **só com biblioteca padrão** (sem dependências): roda em qualquer servidor Windows/Linux da clínica, sem instalar nada além do Python.
- SQLite como base de relatórios, suficiente para o volume de uma clínica. Migração para PostgreSQL é simples se for preciso.
- Painel em HTML/JS puro, sem CDN externo, então funciona até sem internet.
- Quando for para produção: proxy reverso HTTPS (Caddy), serviço do sistema operacional, backup diário criptografado.
