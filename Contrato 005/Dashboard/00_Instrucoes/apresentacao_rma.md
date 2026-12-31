# Instruções: Apresentação (RMA)

## O que é

Gera a apresentação da RMA (Reunião Mensal de Acompanhamento) de um mês de
referência com os dados da nossa própria plataforma. Botão: aba
"Apresentação (RMA)" em Fechamento Mensal (só no site principal; o site da
empresa, 005CELOG2025, não tem a aba). Sai um PowerPoint com uma imagem por
lâmina (16:9) e um PDF com as mesmas páginas, para baixar. Não sobe para o
Drive sozinho.

**2026-12-31: refeita no padrão da cronologia ilustrada.** O Wallace aprovou
o padrão em 30/12/2026 (aviões desenhados por momento, matriz por base, ficha
de cada avião com em aberto × negativado e o motivo, linha do tempo das
emergências; ver a skill `cronologia-aeronaves`) e pediu a apresentação
inteira da RMA nesse padrão. A versão anterior partia de
`04_Relatorios/RMA_referencia.pptx` (cópia de junho/2026) e trocava slides
nativos; esse arquivo continua no repositório, mas não é mais usado.

## Arquivos

- `05_Scripts/python/gerar_apresentacao_rma.py`: monta as seções e grava o
  PPTX e o PDF (`gerar_apresentacao_completa`; `gerar_apresentacao` mantém a
  assinatura antiga e devolve o caminho do PPTX).
- `05_Scripts/python/slides_editorial.py`: desenho com Pillow (lâmina,
  texto com quebra, faixa de números, legenda com hachura, tabela booktabs
  com paginação, aviões, barras, PPTX e PDF).
- `05_Scripts/python/cronologia_rma.py`: dados e painéis da cronologia
  (matriz por base, ficha do avião, trocas, momentos) e o peso na MMAM.
  Portado de `~/Claude/.agents/skills/cronologia-aeronaves/gerar_cronologia.py`,
  que usa Chrome e só roda no Mac.
- `shared/fontes/`: Noto Serif (no lugar da Charter) e Lato (no lugar da
  Avenir Next), licença OFL (`LICENSE_OFL.txt`). Charter e Avenir Next são
  da Apple e não podem ir para o repositório, que é público.
- `04_Relatorios/apresentacao_rma/AAAA-MM_momentos.json` (opcional): os
  momentos da troca, no formato da skill (`exemplo_momentos_babr_2026-12.json`).
  Só com o que a base informou; não inventar datas.
- `04_Relatorios/apresentacao_rma/AAAA-MM_notas.json` (opcional):
  `{"2721": "texto"}`, nota no slide do avião, só fatos com fonte.
- `04_Relatorios/apresentacao_rma/orcamentos_esta_com.json` (opcional):
  correção da etiqueta "Está com" dos orçamentos.
- `tests/test_apresentacao_rma.py`: gera dezembro/2026 sem o Drive e confere
  avisos de layout, margens e rodapé limpos e os pesos fechando com a MMAM.

## Por que imagem e não slide nativo

O site roda no Streamlit Cloud, sem Chrome e sem as fontes do Mac. Desenhar
cada lâmina com Pillow, com fontes embarcadas, dá o mesmo resultado no site e
no Mac e permite conferir por código que nada passa do rodapé. Os slides do
fechamento de dezembro (`gerar_slides_fechamento.py`), que o Wallace aprovou,
também são uma imagem por lâmina. O desenho é feito no dobro do tamanho
(5120 × 2880) e reduzido para 2560 × 1440; a saída final vai em PNG de 256
cores (cai para menos da metade, sem diferença no texto). Dezembro/2026:
32 lâminas, cerca de 4,5 MB cada arquivo, uns 45 segundos para gerar.

## Seções

Ajustes do Wallace em 31/12/2026, em duas rodadas depois da primeira versão:
- abrir com "RMA do mês" e os quadrados;
- nada de "como ler" nem "como é calculado" nos slides;
- pagamentos por módulo maiores e coloridos, e orçamentos com a etiqueta de com quem está;
- dia da semana em cima dos dias;
- quem deu baixa e com qual texto da coluna U;
- sem a lâmina da virada do mês ("informação inútil");
- total da negativação por base com a MMAM, não 100%;
- devoluções com o acumulado subindo;
- OS com o TAT de 110 dias para cobrar.

1. **Capa "RMA de {mês}"**: MMAM, IFD, MMAM do mês anterior, diferença em
   pontos e aeronave-dias negativados, com a matriz de quadrados (dia e dia
   da semana em cima). Depois, **objetivo e pauta** (a pauta numera o slide
   de cada seção e é desenhada por último).
2. **Tabela 1.2**: matriz aeronave × dia agrupada pela base, com os dias, a
   semana, "negativados no dia" e "montadas no dia (%)". À direita, MMAM, P,
   PMAX e IFD:
   - da planilha oficial do mês no Drive, na ordem RMA finalizada (a que não
     tem "VEE ONE" no nome), RMA em andamento, Pré RMA (`_arquivo_oficial`;
     a Ata continua com `_baixar_rma_em_andamento`);
   - só se ela já cobre o mês (PMAX de pelo menos 85% dos aeronave-dias do
     cômputo, `_oficial_completa`). Senão saem os números do cômputo e uma
     linha diz que a planilha está em preenchimento. Dezembro/2026: a Pré RMA
     tinha PMAX 120 e dava 84,17%, número que o Wallace achou errado;
   - a mesma regra vale para a MMAM da capa e a do mês anterior (novembro/2026:
     RMA finalizada, 85,12%). IFD em branco na finalizada sai pela faixa da MMAM.
3. **Negativação por base e por avião**:
   - resumo: base, avião, dias negativados, emergências que negativaram e
     pontos perdidos, com total por base e "Todas as bases"; à direita, em
     números grandes, a MMAM do mês, os pontos perdidos, o IFD, quanto faltou
     para IFD 1,00 e a MMAM sem os aviões que mais pesaram;
   - um slide por avião negativado, em blocos por base: ficha (número e dia
     da semana em cima de cada dia), tabela com emergência, PN, item,
     categoria, tipo, quantidade, DT_EMG, INFO EMG, prazo, DPE da VEE ONE,
     estoque, período negativado, dias, pontos da MMAM e atendimento, e embaixo
     de cada emergência atendida, em itálico, **o comentário da coluna U que
     registra a baixa**, com quem escreveu (Wallace, Ramon ou Godoy e a data):
     recibo, DANFE, NF ou TR assinado, "atendida via", data de atendimento
     lançada ou corrigida, cancelamento (`_texto_baixa`);
   - se a tabela não cabe embaixo da ficha, vai para a lâmina seguinte.
4. **Trocas de peça entre aviões**: momentos da troca (se houver o JSON) e as
   trocas lidas da coluna U, 7 por lâmina.
5. **Pagamentos por módulo**:
   - faixa do contrato e uma coluna por módulo, com cores próprias (I azul,
     II roxo, III ciano);
   - em cada coluna, o faturado, a barra por situação (pago em verde-petróleo,
     liquidado em verde, aguardando liquidação em âmbar) e o saldo do módulo,
     com a mesma conta da aba Pagamentos (`pagamentos.py::_saldo_por_modulo`);
   - se os orçamentos pedidos passam o saldo, a frase sai em vinho;
   - depois, as NFs mensais do Módulo I.
6. **Empréstimos e devoluções**:
   - empréstimos do mês;
   - devoluções em gráfico mês a mês, consumíveis e reparáveis: retirado e
     devolvido em colunas e, no eixo da direita, a linha do que segue em
     aberto, acumulada pelo mês da retirada (só sobe);
   - a tabela por destino na lâmina seguinte;
   - data de pedido de envio ou de devolução depois do mês (erro de
     digitação na planilha, ex.: ordens 480 e 481 com 18/12/2027 e
     18/12/2028) conta no último mês do gráfico.
7. **Reparáveis e TAT de 110 dias**:
   - faixa: OS em aberto, com a VEE ONE, nas terceirizadas, com a empresa e
     acima de 110 dias, média de dias e há mais de um ano;
   - barras empilhadas por local com as faixas de tempo (até 110, 111 a 180,
     181 a 365, mais de um ano), e onde estão todas as OS;
   - **a lista para cobrar**: OS com a VEE ONE ou com as terceirizadas com
     TAT SILOMS acima de 110 dias, da mais antiga para a mais nova, com dias
     em aberto e dias além dos 110 (regra de `reparaveis.md`: o prazo só conta
     para quem está com a empresa).
8. **Atrasos** (mesma regra da aba Atrasos) e **entregas do mês**, com a
   coluna "Baixa (coluna U)": documento e quem registrou
   (`_baixa_curta`, ex.: "recibo 1129/FAB/26 · Godoy 17/12/26").
9. **Orçamentos dos Módulos II e III**:
   - os em andamento, com a coluna "Está com": quadrado colorido e texto,
     vinho para a Fiscalização, âmbar para a VEE ONE, azul para outros
     setores, cinza para "a confirmar";
   - a ordem é Fiscalização, outros setores, VEE ONE, a confirmar; depois
     vêm os faturados;
   - a etiqueta sai da frase "Aguardando ..." da coluna Observação
     (`_esta_com`): "decisão do Fiscal" ou "em rascunho" é Fiscalização,
     "despacho do Maj X" é o Maj X, "Ten Ariane"/"CDCP" é o CDCP, "aguardando
     orçamento e pesquisa" é VEE ONE e TPLJ, "aguardando itens/ciência/
     entrega" é a VEE ONE;
   - o que a regra não acerta vai em
     `04_Relatorios/apresentacao_rma/orcamentos_esta_com.json`, por número
     do orçamento: `{"06/26": "VEE ONE"}`.

## Peso na MMAM ("quanto pesou cada uma")

Pedido do Wallace (31/12/2026) para mostrar quanto vale cada emergência,
cada avião e cada base. Um aeronave-dia negativado no dia d tira
100 ÷ (dias apurados × aviões pontuados no dia d) pontos percentuais da
MMAM; a soma de todos dá 100 − MMAM (`cronologia_rma.contexto` confere com
`assert`). Quando duas emergências do mesmo avião estão abertas no mesmo
dia, o dia é dividido entre elas. A coluna "Dias" conta só os dias que de
fato negativaram (o período do cômputo menos suspensão ou isenção; ex.:
FAB 2729 em dezembro, período 01 a 15/12, 13 dias porque 01 e 02/12 estavam
suspensos).

## Teste manual (fora do site)

```
cd "05_Scripts/python"
python3 gerar_apresentacao_rma.py 2026 12
```

Grava `02_Dados_Tratados/atas/RMA_Dezembro_2026_TESTE.pptx` e `.pdf` (não
versionar). Opções: `--saida arquivo.pptx`, `--credencial caminho` (conta de
serviço fora de `.secrets/`), `--sem-drive`, `--imagens pasta` (grava cada
lâmina em PNG para conferir). Avisos de layout saem como `AVISO:` no fim.
Depois de mudar o layout, rode `python3 -m unittest discover -s tests` e
abra as lâminas como imagem.

## Bugs já corrigidos (não reintroduzir)

- **Credencial do Google não materializada antes de gerar** (2026-07-16):
  `drive_sync._obter_servico()` só enxerga a credencial como arquivo em
  `.secrets/service_account.json`. O botão chama
  `drive_sync.garantir_credencial_arquivo()` antes de gerar. Mantido.
- **`python-pptx` faltando no `requirements.txt`** (2026-07-14): o gerador é
  importado direto no processo do Streamlit, então precisa das mesmas
  dependências do site. A versão nova usa só python-pptx, Pillow e fpdf2,
  já listados.
- **`motivos.csv` vazio quebrava com `EmptyDataError`** (2026-07-14): mês sem
  negativação grava o arquivo com 0 bytes. `cronologia_rma.carregar` trata
  como "nenhum avião negativou" e a apresentação sai assim mesmo (antes
  dava erro).
- **Módulo antigo em memória depois do deploy** (nota de 27/11/2026 em
  `fechamento_mensal.py`): o botão recarrega `slides_editorial`,
  `cronologia_rma` e `gerar_apresentacao_rma` com `importlib.reload`, nessa
  ordem.
- **Datas ISO lidas com o dia primeiro** (2026-12-31, achado na conferência):
  `pd.to_datetime(..., dayfirst=True)` em "2026-12-02" devolveu 12/02.
  `f_data` só usa `dayfirst` em texto dd/mm/aaaa.
- **Texto passando da margem** (2026-12-31): palavra maior que a linha (um
  caminho de arquivo no motivo da falha do Drive) saía da página. A quebra
  agora corta a palavra por caracteres e o motivo vira frase curta.
- Bugs da versão antiga que deixaram de existir com o modelo novo: nome de
  parte XML duplicado ao inserir/remover slides, tabela sobrepondo a caixa
  de resumo da Tabela 1.2 e título duplicado "JUNHOJUNHO".

## Removido em 2026-07-13 e mantido fora

Conteúdo copiado da apresentação da empresa (Utilização, que vem de PDF
externo, Faturamento e Notas Fiscais em imagem) não entra: "as informações
do slide são todas produzidas pela gente" (Wallace, 2026-07-13).

## Sem "brand" de slide

O fundo escuro com âmbar foi revertido em 2026-07-12 ("ficou péssimo"). O
padrão atual é o editorial da skill `relatorio-editorial-humano`: fundo
branco, grafite, vinho para o que negativa ou falta, verde-petróleo para o
que está com a peça, tabelas booktabs.
