# Oftalmed · Relatórios administrativos (v0.1, protótipo)

Painel de faturamento, repasse, consultas e faltas, exames, cirurgias, recebimentos, lentes de contato e lentes intraoculares da Oftalmed.

> **Esta versão usa somente DADOS DE EXEMPLO (fictícios).** Ela não se conecta ao Clinic, a bancos nem a maquininhas. A integração real só será feita com autorização do Gabriel (ver `docs/ARQUITETURA.md`, etapa 2).

## Como rodar

É preciso apenas Python 3.10 ou mais novo, sem instalar mais nada.

```bash
python3 -m app.seed            # cria dados/relatorios.db com dados de exemplo
python3 -m app.servidor        # abre em http://127.0.0.1:8080
```

### Administrador

Ao rodar `python3 -m app.seed` (ou ao subir o servidor numa base sem administrador), o sistema cria o usuário **`admin`** com uma **senha temporária aleatória mostrada uma única vez no terminal**. No primeiro acesso, o painel exige uma senha pessoal: mínimo de 10 caracteres, com letras e números, e sem conter o login.

O administrador tem uma aba **Usuários** no painel, onde pode:
- criar usuários (o sistema gera a senha temporária, e a pessoa troca no primeiro acesso);
- mudar o perfil de um usuário;
- redefinir senha;
- desbloquear quem errou a senha 5 vezes;
- desativar e reativar.

Tudo fica no registro de acessos. O sistema não permite desativar o próprio usuário nem tirar o perfil do último administrador.

Esqueceu a senha do admin? No servidor: `python3 -m app.usuarios redefinir admin`.

### Usuários de demonstração (senha `demo-oftalmed-2026`)

| Usuário | Perfil | O que vê |
|---|---|---|
| `admin` | Administrador | Tudo, mais a gestão de usuários (senha própria, ver acima) |
| `gabriel`, `silvano`, `mihael` | Diretoria | Tudo, inclusive repasse e registro de acessos |
| `bruna` | Financeiro | Faturamento, repasse, recebimentos (lança e concilia), lentes, LIO |
| `faturista` | Faturamento | Convênios, consultas e exames. Sem repasse. |
| `cirurgias` | Cirurgias | Cirurgias (sem valores), os próprios lançamentos de Pix/cartão, LIO |
| `lentes` | Lentes de contato | Só lentes de contato (estoque, pedidos, pacotes) |

Para gerar os dados de novo: `python3 -m app.seed --recriar`.
Também pela linha de comando: `python3 -m app.usuarios criar|redefinir|desativar|listar`. Antes de usar com dados reais, desative os usuários de demonstração.

## Testes

```bash
python3 -m unittest discover -s tests -t .
```

Os testes cobrem as regras de repasse (50/50, 70/30, cirurgia com auxiliares, vigência), a anonimização (verifica que nome, CPF, prontuário e telefone **não existem** no arquivo da base), as permissões de cada perfil, a proteção contra CSRF, o bloqueio de CPF/telefone em texto livre e o registro de acessos.

## Onde mexer

| Quero mudar… | Arquivo |
|---|---|
| Percentuais de repasse, divisão da cirurgia, alíquotas, taxas das maquininhas | `config/regras.json` |
| O que cada perfil vê ou lança | `app/seguranca.py` → `PERFIS` |
| Ligar no Clinic de verdade | criar `app/conectores/<fonte>.py` herdando de `FonteClinic` (`app/conectores/base.py`) |
| Campos que podem sair do servidor da clínica | `app/conectores/anonimizacao.py` → `CAMPOS_PERMITIDOS` |
| Relatórios (consultas SQL) | `app/relatorios.py` |
| Telas | `app/static/` |

## Documentos

- `docs/ARQUITETURA.md`: arquitetura, perfis, LGPD e plano por etapas.
- `docs/PERGUNTAS_RISC.md`: perguntas para a RISC sobre a API e o banco do Clinic.
