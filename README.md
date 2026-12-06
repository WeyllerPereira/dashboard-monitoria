# Dashboard de Monitoria

Ferramenta em Python e SQL que junta as dúvidas que os atendentes levam à monitoria de um contact center e mostra **onde treinar**: quais processos geram mais dúvida, qual equipe tem dificuldade num processo específico, quem pergunta muito acima da própria equipe e quem volta a perguntar a mesma coisa.

> **Contexto real:** fiz a primeira versão deste dashboard no Google Sheets, quando eu trabalhava numa operação de contact center. A monitoria respondia as dúvidas caso a caso; o dashboard mostrou o conjunto, por equipe, por atendente e por processo, para a escolha do que reciclar sair dos números.
>
> Este repositório é uma reconstrução em código, com banco SQLite, testes e **dados fictícios** gerados por um script. Nenhum nome, processo ou número veio da empresa.

![Dashboard com os dados de exemplo](docs/dashboard.png)

## O problema

A monitoria responde dúvida o dia inteiro e cada resposta resolve um caso. Mas as perguntas que importam são outras:

- **Quais processos concentram as dúvidas?** É ali que o material de treinamento está falhando.
- **A dificuldade é da operação inteira ou de uma equipe?** Reciclagem geral para um problema de uma equipe só desperdiça horas de atendimento.
- **Quem pergunta muito acima da média da própria equipe?** Comparar com a operação inteira é injusto: cada equipe atende processos diferentes.
- **Quem pergunta a mesma coisa de novo?** Sinal de que a explicação não fixou e precisa virar acompanhamento num caso real.
- **O que chega já como erro?** Quando o atendente erra antes de perguntar, o procedimento está confuso ou a mudança foi mal comunicada.

## Como funciona

```mermaid
flowchart LR
    A[Planilha do formulário<br>CSV] --> B[Importação<br>limpa e valida]
    B --> C[(SQLite<br>equipes, atendentes,<br>processos, dúvidas)]
    C --> D[Consultas SQL<br>Pareto, média da equipe,<br>reincidência]
    D --> E[Regras de ação]
    C --> F[Dashboard HTML<br>filtros no navegador]
    E --> F
```

1. **Importa o CSV** exportado da planilha (vírgula ou ponto e vírgula, data no formato brasileiro, "Dúvida" com acento). Linha ruim é rejeitada **com o número da linha e o motivo**, nunca descartada em silêncio. Reimportar a mesma exportação não duplica nada.
2. **Guarda em SQLite** num modelo simples: `equipes`, `atendentes`, `processos` e `duvidas`, mais uma visão `v_duvidas` que já traz a semana (segunda-feira) de cada registro.
3. **Consulta com SQL**, usando funções de janela:

   | Pergunta | Como é calculado |
   |---|---|
   | Processos que mais geram dúvida | contagem, % e % acumulado (curva de Pareto) |
   | Atendente acima da equipe | registros do atendente ÷ média por atendente **da própria equipe**, contando quem registrou zero |
   | Processo que pesa mais numa equipe | participação do processo na equipe ÷ participação no geral |
   | Dúvida repetida | mesmo atendente e mesmo processo 4 vezes ou mais nos últimos 30 dias |
   | Novato | admitido há menos de 90 dias: perguntar mais é esperado |

4. **Transforma os números em ações**, com limites ajustáveis em `Regras` e um mínimo de registros para não alarmar por causa de amostra pequena.
5. **Gera o dashboard** num único arquivo HTML, sem servidor e sem biblioteca externa. Filtros de período, equipe e processo (clicando na barra) recalculam tudo no navegador.

## Rodando

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -e ".[dev]"

dashboard-monitoria exemplo                 # 13 semanas de dados fictícios
dashboard-monitoria relatorio               # resumo e ações no terminal
dashboard-monitoria dashboard               # gera saida/dashboard.html
```

Com a planilha da monitoria:

```bash
dashboard-monitoria importar exemplo/planilha_monitoria.csv
```

```
40 inseridas, 0 já existiam, 1 rejeitadas
  linha 42: data inválida: '31/02/2025 10:00'
```

Colunas esperadas: `data_hora`, `atendente`, `equipe`, `processo`, `tipo` (dúvida ou erro), `canal` e `minutos_resposta` (vazio = ainda sem resposta). Opcionais: `supervisor`, `admissao`, `area`.

### O que sai com os dados de exemplo

```
1160 registros · 18,5% já como erro · mediana de 8 min até a resposta · 1 sem resposta

Ações sugeridas:
  [1] Revisar o material de 4 processo(s): 59% das dúvidas
  [1] Retenção de pagamento: 36% dos registros já são erro
  [2] Treinar a equipe Pós-venda em Cancelamento após faturamento
      Na equipe, o processo pesa 2,1x mais que no geral (62 registros).
  [2] Mateus Sales (Reputação 2): 63 registros, 1,7x a média da equipe
      Não é novato: vale um feedback individual para entender a causa.
  [2] 17 caso(s) de dúvida repetida nos últimos 30 dias
  [3] Caio Almeida (Reputação 2): 70 registros, 1,9x a média da equipe
      Está em ambientação: acompanhar de perto, é esperado perguntar mais.
```

Leitura: em vez de uma reciclagem geral, a monitoria leva 4 processos para revisão de material, uma reciclagem só para a equipe Pós-venda e conversas individuais com quem está acima da equipe sem ser novato.

## Estrutura

```
src/dashboard_monitoria/
├── sql/esquema.sql   # tabelas, índices e a visão v_duvidas
├── banco.py          # conexão e cadastro de equipe, atendente e processo
├── importacao.py     # CSV da planilha -> banco, com validação linha a linha
├── consultas.py      # as perguntas da monitoria em SQL
├── acoes.py          # regras que transformam os números em ações
├── dashboard.py      # monta os dados e gera o HTML
├── modelo.html       # dashboard (HTML, CSS e JavaScript puros, gráficos em SVG)
├── exemplo.py        # gerador de dados fictícios com semente fixa
└── cli.py            # linha de comando
```

## Testes

```bash
pytest
```

27 testes: limpeza e validação da planilha, reimportação sem duplicar, cada consulta conferida contra um cenário montado à mão, cada regra de ação, o dashboard com os dados embutidos e a linha de comando de ponta a ponta.

## Tecnologias

Python 3.10+ (só biblioteca padrão), SQLite, SQL com funções de janela, HTML, CSS, JavaScript e SVG, pytest.

---

Francisco Weyller Pereira Maia · Engenheiro de Produção · [LinkedIn](https://www.linkedin.com/in/francisco-weyller-pereira-4b78a0139/)
