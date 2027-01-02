# Instruções: Hélices (aba da tela Motores)

Refeita em 02/01/2027. A aba antiga mostrava a lista de julho/2026, parada desde que a aba "hélice" saiu da planilha MOTORES C-98.

## De onde vem cada coisa

| Informação | Fonte | Atualização |
|---|---|---|
| Vencimento por tempo | TMOT (`venc_tmot`) | workflow do site |
| Emergência de hélice, DPE, situação | planilha de emergências, RAC e SILOMS (`data/faltas.py`) | workflow do site |
| Prioridade, extensão em meses, observação, demanda do ano | cópia da "Diagonal Hélices" (auxiliar da coordenação), em `02_Dados_Tratados/diagonal_helices.json` | à mão |
| Hélice trocada e prorrogação possível | `helices` em `01_Bases_Originais/Tratamento/tratamento_emergencias.json` | à mão |

A conta do site não tem acesso à "Diagonal Hélices" (`16Tg4ssosH4918i37xe0RNH-tK7eUrFnGZB_vIvR3M6A`), conferido em 02/01/2027. Quando o acesso for dado, a leitura pode entrar no workflow.

## Refazer a cópia

1. Ver no Drive a data da última alteração da planilha. Se for a mesma que a tela mostra, não há o que fazer.
2. Exportar em `.xlsx`, fora do repositório.
3. `python Coordenadoria/05_Scripts/python/extrair_helices.py <arquivo.xlsx> <AAAA-MM-DD da última alteração>`.
4. Conferir a tela, rodar `tests/test_helices.py` e publicar.

Se a aba Demandas mudar de colunas, o script para e a cópia anterior fica.

## Regras

* **Limite = vencimento + extensão da cópia**, só enquanto a série e o vencimento forem os mesmos no TMOT.
* **Prorrogação possível** (`prorroga_ate`, AAAA-MM) é o que a coordenação disse que cabe, não o que foi concedido. Prazo vencido sem registro de concessão continua vencido na tela, com o aviso. Quando for concedida, registrar a extensão na "Diagonal Hélices" e refazer a cópia.
* **Hélice trocada** (`trocada: true`): enquanto o TMOT trouxer a série antiga, o avião sai da conta de prazos e a tela diz que falta lançar a nova. Quando a série mudar, a anotação deixa de valer sozinha. Caso de 02/01/2027: 2703, que recebeu a hélice separada para o 2729.
* **Esperam hélice:** emergência AIFP ou IPLR aberta ou falta na RAC. A ANCE aparece só numa nota, porque não para o avião.
* **A planilha de hélices está atrás:** lista automática do que ela ainda traz e as outras fontes já não confirmam (emergência concluída, de outro avião ou sem matrícula).

Cálculo em `data/helices.py`, tela em `components/helices/`, testes em `tests/test_helices.py`.
