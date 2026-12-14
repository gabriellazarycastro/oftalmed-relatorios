# Perguntas para a RISC (Clinic)

Levar ao suporte comercial ou técnico da RISC. Nenhum acesso será feito sem autorização do Gabriel.

## API

1. A API que o bot de agendamento usa cobre quais módulos? Pedir a documentação completa.
2. Há endpoints para:
   - produção/atendimentos realizados (data, médico executante, convênio, procedimento, valor)?
   - faltas e cancelamentos da agenda?
   - faturamento de convênio (lote, status, glosa, valor pago)?
   - caixa/recebimentos (forma de pagamento, bandeira, parcelas)?
   - cirurgias com **equipe** (principal, auxiliares, anestesista) e materiais (LIO usada)?
   - exames por setor (consultório, diagnóstico, externo)?
3. Dá para buscar **só o que mudou** desde certa data e hora (filtro por data de alteração)? É isso que permite atualizar a cada 15 minutos.
4. Dá para pedir à API que **não devolva** nome, CPF e telefone (só sexo e data de nascimento ou idade)? Se não der, o conector descarta esses campos dentro do servidor da clínica.
5. Há limite de requisições? Custo adicional?
6. Como funciona a autenticação (token, validade)? Dá para criar um token **só de leitura** separado do token do bot?

## Banco de dados (alternativa)

7. Qual banco o Clinic usa (SQL Server, Firebird, PostgreSQL, MySQL)? Qual versão?
8. A RISC permite criar um **usuário somente leitura**? Isso afeta suporte ou garantia?
9. A RISC pode fornecer *views* prontas para produção, faturamento, caixa e cirurgias (sem colunas de identificação do paciente)?
10. Há dicionário de dados (nomes de tabelas e campos)?

## Geral

11. O Clinic já exporta algum relatório em CSV/Excel (não PDF) que possa servir de ponte enquanto a integração não fica pronta?
12. Existe ambiente de teste/homologação para desenvolver sem tocar na base real?
