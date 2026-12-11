# Montagem de aeronaves (RAC)

Criado em 11/12/2026, a pedido do Wallace. Faixa em destaque no topo da tela
**Coordenadoria → RAC**, com um cartão por aeronave do programa. "Abrir
montagem" leva à tela da aeronave. Depois vem uma área irmã de
**Modernização** (ainda não feita).

## Para que serve

- Acompanhar as aeronaves que a intenção é **montar**, dentro ou fora do contrato:
  - **FAB 2728**: dentro do contrato. Estava voando quando acidentou e tem de ser devolvida montada.
  - **FAB 2730**: fora do contrato. Montar para incluir no contrato.
- Mostrar com clareza quanto já andou (%), todos os PNs que faltam e o que já existe sobre cada um:
  - **Orçamento solicitado:** estimativa, que vai evoluindo.
  - **VEE ONE deve:** ela usou material do estoque da FAB e não devolveu. Tem de devolver até o fim do contrato.
- Servir de base para o e-mail de cobrança à VEE ONE e para o "printar e enviar" (PDF).

## Regras (decididas com o Wallace em 11/12/2026, ajustadas no mesmo dia)

1. **Tela simples:** os PNs que faltam, a quantidade, a linha de evolução ao longo do tempo e "o que já tem" de cada item.
2. **Todos os PNs entram** na lista e no percentual, consumíveis e reparáveis. O reparável fica de fora **só da cobrança à VEE ONE** (devolução).
   - Categoria (aba **Pns** da RAC): C = consumível; R e T = reparável.
3. **Percentual de montagem** = PNs já supridos ÷ todos os PNs que já faltaram desde 06/07/2026 (início do histórico da RAC).
   - A lista cresce conforme a aeronave é desmontada ou inspecionada, por isso não se usa só "o que falta hoje".
   - "Suprido" = o PN saiu da RAC.
4. **"O que já tem"** é só registro do que existe: "Orçamento 06/26 solicitado (n un.)" e "VEE ONE deve n un.".
   - **Não** quer dizer que o item vai vir de lá.
   - "—" **não** quer dizer que nada foi feito.
   - Nada de "como vai ser suprido" nem "sem fonte".
5. **VEE ONE deve** = linhas da planilha **Devoluções** do Contrato 005 com situação "Pendente" e categoria C, somadas por PN.
   - Quando o mesmo PN falta em mais de uma aeronave, a dívida vai primeiro para a de menor número em `prioridade` (2728 = 1, 2730 = 2).
   - Uma mesma unidade nunca conta duas vezes.
   - A tela avisa quando um PN com orçamento solicitado também é devido pela VEE ONE. Exemplo: as mangueiras AE3663163K0600 e AE3663161E0113 do Orçamento 06/26.
6. **Referência dos dados:** a tela e o PDF dizem "Informações disponíveis em dd/mm/aaaa (base SILOMS trabalhável)" (`base_referencia` na configuração).
7. **Módulo II:** o Orçamento 06/26 tem a observação de que o saldo do Módulo II não comporta a compra de todo o material faltante por orçamento (campo `observacao`).
8. **Estoque SILOMS:** entra em "O que já tem", sempre com a data do relatório.
   - **Regra do Wallace (11/12/2026):** "só conseguimos coisas do TSAU utilizável; TSAM não está disponível; TSAU2 não sei; ESUP talvez; deixa escrito".
   - "Disponível no TSAU: CLA 79 · PAMA LS 4" mostra o saldo utilizável do setor TSAU por unidade. É o único que conta como disponível (indicador e filtro).
   - "A confirmar (outros setores): BAMN TSAU2 188 · BANT ESUP 1" mostra o utilizável de outros setores (TSAU2, ESUP, SUTI…), escrito com o setor e ainda não confirmado como disponível.
   - A data do estoque aparece uma vez, no título da coluna ("O que já tem · estoque SILOMS dd/mm/aaaa"), no topo da tela e no cabeçalho do PDF.
   - **Situação dos setores:**
     - TSAU2: não se sabe se está disponível.
     - ESUP: talvez esteja.
     - SUTI e os demais: ainda sem posição.
   - TSAM (estoque de reparo, saldo "Reparável") fica de fora. Aparece só na tabela da ficha do PN, como referência.
   - A data é a "Obtido em" do relatório, diferente da data da RAC. O relatório traz essa hora em UTC; o extrator converte para Brasília (UTC-3). O arquivo de 11/12/2026 diz "21:00:42", mas foi baixado às 18h00. A tela e o PDF mostram as duas: "Informações disponíveis em … (base SILOMS trabalhável); estoque SILOMS de …".
   - Na ficha do PN aparece o detalhe por unidade, setor e tipo de saldo.
9. **Preço do SILOMS** (aba Relat. SILOMS) aparece só como referência interna na tela e na ficha do PN. **Não vai para o PDF.**

## Linha do tempo dos PNs faltando (11/12/2026)

Pedido do Wallace: "a quantidade de PNs faltando por linha do tempo, que foi aumentando; o pessoal foi canibalizando".

Abaixo do gráfico de evolução (tela e PDF) há uma tabela por mês com:
- os PNs faltando no fim do mês;
- quantos **passaram a faltar** no mês (canibalizados ou achados na inspeção);
- quantos foram **supridos** (saíram da lista);
- as unidades faltando e o % montado.

O primeiro registro (06/07/2026) é o ponto de partida e não conta como "passou a faltar". A conta é registro a registro do `historico_rac.csv`.

## De onde vem cada dado

| Dado | Fonte | Atualização |
|---|---|---|
| Faltas por aeronave e histórico | `02_Dados_Tratados/base_rac_tratada.xlsx` e `historico_rac.csv` | Automática (RAC) |
| Categoria e emergências SILOMS | `02_Dados_Tratados/base_rac_complementar.xlsx` (abas Categorias e SILOMS), gerado pelo `extrair_rac.py` junto com a RAC a partir das abas Pns e Relat. SILOMS | Automática (RAC) |
| Estoque SILOMS (U8) | `02_Dados_Tratados/estoque_siloms.xlsx` (abas Estoque e Meta). Gerado por `05_Scripts/python/extrair_estoque_siloms.py` a partir do "relatorio-siloms-stock-*" mais recente da pasta Drive `1bW2czO8BixxvW5DTpH_gtvSpf-0R5qGy`. Só os PNs da RAC, porque o repositório é público. A cópia bruta fica fora do Git. | Automática, junto com a RAC (o relatório muda quando sobem um novo no Drive) |
| O que a VEE ONE deve | `Contrato 005/Dashboard/02_Dados_Tratados/base_devolucoes_tratada.xlsx` | Automática (Devoluções) |
| Aeronaves do programa, objetivo, prioridade e orçamentos | `01_Bases_Originais/Montagem/montagem_aeronaves.json` | À mão, a pedido do Wallace |

- **Robustez:** se as abas Pns ou Relat. SILOMS mudarem de formato, o `extrair_rac.py` registra a inconsistência no log e a RAC segue normal. A montagem mostra o que der, sem categoria ou preço.
- **Planilha do Ramon (próximo passo):** o Wallace vai pedir ao Ramon uma planilha com a origem de cada item ("isto está aqui, isto vai vir daqui").
  - Quando ela existir, entra como fonte nova, lida pela conta de serviço e incluída na automação.
  - Ela passa a alimentar a coluna "O que já tem"; o que é calculado hoje fica como apoio.

## Para incluir ou mudar uma aeronave ou um orçamento

Editar `montagem_aeronaves.json`:

- `matricula`, `prioridade`, `contrato`, `objetivo`;
- `orcamentos`: lista de `{numero, descricao, situacao, observacao, valor_total_brl, itens: [{pn, nomenclatura, qtd, valor_total_brl}]}`.
- No topo: `base_referencia` (texto da base dos dados, hoje "base SILOMS trabalhável").

O Orçamento 06/26 (montagem do 2728) entrou com os 17 itens da análise de preço (`~/Claude/orcamentos-005/orc06/dados.json`). Valor por item = US$ da VEE ONE × 1,25 × PTAX 5,05 × qtd. O total do orçamento é R$ 440.315,52.

## PDF ("printar e enviar")

- **Identidade do site** (`Contrato 005/Dashboard/00_Instrucoes/00_BRAND/identidade_visual.md`), pedido do Wallace em 11/12/2026:
  - fundo escuro, âmbar e ciano, fonte monoespaçada (DejaVu Sans Mono, embutida em `shared/fontes/`), cartões no padrão dos painéis;
  - a 1ª página abre com o banner da home (`imagens/hero_hangar.jpg`).

Botão **"🖨️ Gerar PDF para enviar"**:

- na faixa da RAC: todas as aeronaves do programa;
- na tela de cada aeronave: só aquela aeronave.

O cabeçalho é o do site (marca circular "CO", COORDENADORIA, C-98A PAMA-LS, título e data). Ele vem de `shared/relatorio_pdf.py`, feito para ser reaproveitado em qualquer tela do site (pedido do Wallace: "para qualquer coisa do site").

## Código

- Tela e cálculo: `03_Dashboard/coordenadoria/secoes/montagem.py` (`calcular_programa`, `painel`, `detalhe`, `gerar_pdf`).
- Carregamento: `03_Dashboard/coordenadoria/data/carregar_dados.py::carregar_montagem` (cada parte que falta volta vazia e nunca derruba a RAC).
- Testes: `tests/test_montagem_aeronaves.py`.
