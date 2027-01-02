# Coordenadoria

Área em construção — vamos aos poucos, na conversa. Não presumir escopo, fontes de dados ou indicadores sem perguntar ao Wallace antes.

Segue a mesma estrutura de pastas do Contrato 005 (`00_Instrucoes/`, `01_Bases_Originais/`, `02_Dados_Tratados/`, `03_Dashboard/`, `04_Relatorios/`, `05_Scripts/`, `06_Logs/`, `99_Backup/`).

## Princípio geral: os formatos das fontes vão mudar, sempre

Nenhuma fonte de dado da Coordenadoria (RAC, Disponibilidade Diária, Vencimentos/TMOT, Vencimentos/Operadores) tem formato garantido estável — cada planilha/relatório pode vir escrito diferente do mês anterior, cada operador/base escreve do seu jeito. **Isso é esperado, não uma exceção.** Quando aparecer um formato novo ou diferente do que já foi tratado: adaptar a ferramenta de leitura (ajustar o parser, tratar o caso novo, buscar a lib certa), nunca travar, nunca inventar o dado, e nunca presumir silenciosamente que "deve ser igual a antes". O que não for reconhecido fica de fora e vira inconsistência registrada em `06_Logs/`. Ver `00_Instrucoes/vencimentos.md` para o caso mais detalhado disso na prática.

## Frentes em andamento

* **RAC** (configuração de aeronaves — o que falta para cada uma ficar completa) — ver `00_Instrucoes/rac.md`. Extração pronta (`05_Scripts/python/extrair_rac.py`, atualização automática seg-sex 12h) e dashboard construído (`03_Dashboard/coordenadoria/secoes/rac.py`), incluindo histórico por aeronave (snapshot diário desde 2026-07-06) cruzado com a situação de Disponibilidade do mesmo dia.
* **Montagem de aeronaves** (2026-12-11) — faixa em destaque no topo da RAC: PNs que faltam (todos, consumível e reparável), percentual de montagem, linha de evolução, "o que já tem" (orçamento solicitado, VEE ONE deve) e PDF para enviar. FAB 2728 e 2730. Ver `00_Instrucoes/montagem_aeronaves.md`. Depois: Modernização e a planilha de origem do Ramon.
* **Disponibilidade Diária** — situação operacional do dia a dia (D/M, códigos DI/DO/II/IN/ITR/IS/IP), a partir dos relatórios diários do Drive (busca automática seg-sex 10h). Ver `00_Instrucoes/disponibilidade_diaria.md`. Construído: indicadores, distribuição por situação, previsão semanal, comparação com o relatório anterior, alertas, painel por unidade, histórico/linha do tempo por aeronave (cruzado com pendências do RAC), exportação em CSV. Falta: importação manual com validação dentro do site, comparação entre duas datas quaisquer (hoje só compara com o relatório imediatamente anterior), exportação em PDF, configuração de siglas/cores.
* **Vencimentos** — refeita em 02/01/2027: por base e avião, o que venceu, o que vence logo e o que precisa conferir, juntando o Controle de Vencimentos dos 9 operadores e a planilha do TMOT (C-98U8). Ver `00_Instrucoes/vencimentos.md`.
* **Diagonal de Manutenção** — refeita em 02/01/2027: quem para em cada mês e a linha do tempo de cada avião, um ano à frente, com a mesma conta do Dashboard (`frota.linha_do_tempo`). A leitura das planilhas das bases também foi refeita (ano e colunas saíam errados). Ver `00_Instrucoes/diagonal_manutencao.md`.
* **Motores** (2026-07-14) — situação de motores (SILOMS) e hélices, projeção de TBO/HSI (com os comentários de célula da Diagonal Nova, mostrada também na Diagonal de Manutenção) e ordens de serviço em andamento, a partir da planilha pessoal do Wallace "MOTORES C-98". Compartilhada com a conta de serviço em 2026-07-15 — entrou na automação de 2 em 2h. Ver `00_Instrucoes/motores.md`. A aba Hélices foi refeita em 02/01/2027: ver `00_Instrucoes/helices.md`.
* **Previsão Mensal** — fora do menu desde 01/01/2027, a pedido do Wallace, porque a página estava vazia. O esboço segue em `secoes/previsao_mensal.py`; para voltar, definir com ele o que mostrar e recolocar em `PAGINAS` (`coordenadoria_app.py`).
* **Dashboard (Frota por base)** — refeito em 01/01/2027: todos os aviões por base, diagonal de cada base e ficha completa ao clicar. Ver `00_Instrucoes/painel_frota.md`.

## Visual comum (01/01/2027)

Letra B612, cores e peças de todas as telas ficam em `03_Dashboard/coordenadoria/components/estilo.css` (carregado em `coordenadoria_app.py`) e em `components/paleta.py`. Não usar maiúsculas espaçadas nem letra menor que 13 px. Cor de texto secundário: `SECONDARY` da paleta. Tela nova deve reaproveitar essas classes ou as peças de `components/painel_frota/`.

## Padrão de módulos Python

Como esta pasta compartilha o processo Streamlit com o Contrato 005 (via `C-98A PAMALS/app.py`), qualquer código do dashboard da Coordenadoria deve ficar num pacote próprio (ex.: `03_Dashboard/coordenadoria/`), nunca em módulos soltos `data`/`secoes`/`components` — para não colidir com os mesmos nomes já usados pelo Contrato 005. Ver `C-98A PAMALS/CLAUDE.md`.
