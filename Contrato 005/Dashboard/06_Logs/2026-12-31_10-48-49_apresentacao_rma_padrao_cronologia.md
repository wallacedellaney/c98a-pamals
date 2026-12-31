# Execução: apresentacao_rma_padrao_cronologia

Data: 2026-12-31 10:48:49

## Arquivos lidos
- 02_Dados_Tratados/computo_mensal/2026-12_*
- 02_Dados_Tratados/historico_completo_emergencias.xlsx
- 02_Dados_Tratados/base_pagamentos_tratada.xlsx
- 02_Dados_Tratados/base_devolucoes_tratada.xlsx
- 02_Dados_Tratados/base_reparaveis_tratada.xlsx
- Coordenadoria/02_Dados_Tratados/base_rac_tratada.xlsx
- Drive: Pré RMA C-98 Dezembro-26.xlsx (aba 1.2)

## Arquivos gerados
- 05_Scripts/python/gerar_apresentacao_rma.py (refeito)
- 05_Scripts/python/slides_editorial.py
- 05_Scripts/python/cronologia_rma.py
- 04_Relatorios/apresentacao_rma/2026-12_momentos.json
- 04_Relatorios/apresentacao_rma/2026-12_notas.json
- shared/fontes/ (Noto Serif, Lato, LICENSE_OFL.txt)
- 03_Dashboard/contrato005/secoes/fechamento_mensal.py (botão: PPTX e PDF)
- tests/test_apresentacao_rma.py
- 00_Instrucoes/apresentacao_rma.md

## Inconsistências encontradas
- Pré RMA C-98 Dezembro-26.xlsx ainda incompleta: MMAM 84,17%, P 101, PMAX 120 contra 744 aeronave-dias no cômputo (92,47%).

## Erros
- Na conferência: datas ISO lidas com dia primeiro (corrigido) e caminho longo passando da margem (corrigido).

## Próximas ações recomendadas
- Wallace confirmar a leitura de 'quanto vai ter cada uma' (pontos da MMAM por emergência, avião e base).
- _baixar_rma_em_andamento não prioriza 'RMA ... Finalizada.xlsx' em mês fechado (ex.: novembro/2026).
