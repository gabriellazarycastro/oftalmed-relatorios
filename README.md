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

## App no celular (iPhone e Android)

O painel é um **app instalável (PWA)**, sem loja e sem Mac: o mesmo endereço do painel vira um ícone na tela de início, que abre em tela cheia.

- **iPhone/iPad:** abrir o endereço no Safari → botão Compartilhar → **Adicionar à Tela de Início**. O próprio painel mostra esse passo a passo no link "Instalar o app".
- **Android e computador (Chrome/Edge):** botão "Instalar app" no topo do painel.
- **Requisito:** o endereço precisa ser **HTTPS com certificado válido**. No iPhone, sem isso o app não abre em tela cheia. Opções para o servidor da clínica: um domínio (ex.: `relatorios.oftalmed.com.br`) com Caddy e Let's Encrypt, ou VPN com HTTPS (ex.: Tailscale, que emite o certificado sozinho). Ver `docs/ARQUITETURA.md`, etapa 6.
- **Dados no aparelho:** o app guarda só as telas e os ícones, para abrir rápido. As respostas com dados (`/api/`) **nunca** ficam no aparelho; sem conexão, aparece o aviso "Sem conexão com o servidor da clínica".
- **App nativo (App Store/Play Store):** dá para empacotar este mesmo app com Capacitor no futuro. No iOS isso exige Mac com Xcode e conta Apple Developer (US$ 99/ano). Para uso interno da clínica, o PWA atende sem esse custo.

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
