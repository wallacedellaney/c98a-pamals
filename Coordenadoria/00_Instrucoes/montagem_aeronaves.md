# Montagem de aeronaves (RAC)

Criado em 11/12/2026, a pedido do Wallace. Faixa em destaque no topo da tela
**Coordenadoria → RAC**, com um cartão por aeronave do programa. "Abrir
montagem" leva à tela da aeronave. Depois vem uma área irmã de
**Modernização** (ainda não feita).

## Para que serve

- Acompanhar as aeronaves que a intenção é **montar**, dentro ou fora do contrato:
  - **FAB 2728**: dentro do contrato. Estava voando quando acidentou e tem de ser devolvida montada.
  - **FAB 2730**: fora do contrato. Montar para incluir no contrato.
- Mostrar com clareza quanto já andou (%), o que falta e como cada item vai ser suprido:
  - **VEE ONE deve:** ela usou material do estoque da FAB e não devolveu. Tem de devolver até o fim do contrato.
  - **Orçamento:** estimativa, que vai evoluindo.
  - **Sem fonte definida.**
- Servir de base para o e-mail de cobrança à VEE ONE e para o "printar e enviar" (PDF).

## Regras (decididas com o Wallace em 11/12/2026)

1. **Só consumível entra na conta por enquanto.** A categoria vem da aba **Pns** da planilha da RAC:
   - C = consumível;
   - R = reparável;
   - T = reparável (como já é tratado nas devoluções).

   Os reparáveis aparecem listados à parte, "fora da conta".
2. **Percentual de montagem** = consumíveis já supridos ÷ todos os consumíveis que já faltaram desde 06/07/2026 (início do histórico da RAC).
   - A lista cresce conforme a aeronave é desmontada ou inspecionada, por isso não se usa só "o que falta hoje".
   - "Suprido" = o PN saiu da RAC.
3. **VEE ONE deve** = linhas da planilha **Devoluções** do Contrato 005 com situação "Pendente" e categoria C, somadas por PN.
   - Quando o mesmo PN falta em mais de uma aeronave, a dívida vai primeiro para a de menor número em `prioridade` (2728 = 1, 2730 = 2).
   - Uma mesma unidade nunca conta duas vezes.
4. **Orçamento**: a quantidade do item no orçamento cadastrado cobre o que sobra depois da dívida da VEE ONE.
   - Quando um PN está no orçamento **e** a VEE ONE já deve esse PN, a tela dá alerta.
   - Exemplo real: as mangueiras AE3663163K0600 e AE3663161E0113 estão no Orçamento 06/26.
5. **Valores em US$** = preço unitário da aba **Relat. SILOMS** (estimativa). PN com preço 0 ou sem linha no SILOMS conta como "sem preço".

## De onde vem cada dado

| Dado | Fonte | Atualização |
|---|---|---|
| Faltas por aeronave e histórico | `02_Dados_Tratados/base_rac_tratada.xlsx` e `historico_rac.csv` | Automática (RAC) |
| Categoria e emergências SILOMS | `02_Dados_Tratados/base_rac_complementar.xlsx` (abas Categorias e SILOMS), gerado pelo `extrair_rac.py` junto com a RAC a partir das abas Pns e Relat. SILOMS | Automática (RAC) |
| O que a VEE ONE deve | `Contrato 005/Dashboard/02_Dados_Tratados/base_devolucoes_tratada.xlsx` | Automática (Devoluções) |
| Aeronaves do programa, objetivo, prioridade e orçamentos | `01_Bases_Originais/Montagem/montagem_aeronaves.json` | À mão, a pedido do Wallace |

- **Robustez:** se as abas Pns ou Relat. SILOMS mudarem de formato, o `extrair_rac.py` registra a inconsistência no log e a RAC segue normal. A montagem mostra o que der, sem categoria ou preço.
- **Planilha do Ramon (próximo passo):** o Wallace vai pedir ao Ramon uma planilha com a origem de cada item ("isto está aqui, isto vai vir daqui").
  - Quando ela existir, entra como fonte nova, lida pela conta de serviço e incluída na automação.
  - A coluna "Como vai ser suprido" passa a vir dela; o cálculo atual fica só como apoio.

## Para incluir ou mudar uma aeronave ou um orçamento

Editar `montagem_aeronaves.json`:

- `matricula`, `prioridade`, `contrato`, `objetivo`;
- `orcamentos`: lista de `{numero, descricao, situacao, valor_total_brl, itens: [{pn, nomenclatura, qtd, valor_total_brl}]}`.

O Orçamento 06/26 (montagem do 2728) entrou com os 17 itens da análise de preço (`~/Claude/orcamentos-005/orc06/dados.json`). Valor por item = US$ da VEE ONE × 1,25 × PTAX 5,05 × qtd. O total do orçamento é R$ 440.315,52.

## PDF ("printar e enviar")

Botão **"🖨️ Gerar PDF para enviar"**:

- na faixa da RAC: todas as aeronaves do programa;
- na tela de cada aeronave: só aquela aeronave.

O cabeçalho é o do site (marca circular "CO", COORDENADORIA, C-98A PAMA-LS, título e data). Ele vem de `shared/relatorio_pdf.py`, feito para ser reaproveitado em qualquer tela do site (pedido do Wallace: "para qualquer coisa do site").

## Código

- Tela e cálculo: `03_Dashboard/coordenadoria/secoes/montagem.py` (`calcular_programa`, `painel`, `detalhe`, `gerar_pdf`).
- Carregamento: `03_Dashboard/coordenadoria/data/carregar_dados.py::carregar_montagem` (cada parte que falta volta vazia e nunca derruba a RAC).
- Testes: `tests/test_montagem_aeronaves.py`.
