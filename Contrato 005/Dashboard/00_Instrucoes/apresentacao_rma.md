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
26 lâminas, cerca de 4 MB cada arquivo, uns 25 segundos para gerar.

## Seções

1. **Capa** (MMAM do cômputo, IFD, aeronave-dias negativados, montadas no
   último dia, aviões negativados com dias e pontos) e **objetivo e pauta**
   (a pauta numera o slide de cada seção; é desenhada por último).
2. **Tabela 1.2**: matriz aeronave × dia agrupada pela base da emergência
   (vermelho: negativado; hachura: AIFP ou IPLR aberta que não contou), com
   os dias e a semana, "negativados no dia" e "montadas no dia (%)". À
   direita, MMAM, P, PMAX e IFD da planilha oficial do mês no Drive
   ("RMA em andamento {MÊS}.xlsx" ou "Pré RMA C-98 {Mês}-26.xlsx", mesma
   leitura da Ata, `extrair_indicadores_rma`), e embaixo o cômputo do site.
   Se o PMAX oficial não bate com os aeronave-dias do cômputo, o slide diz
   que a planilha ainda não foi preenchida até o fim do mês. Sem a planilha
   (credencial, pasta), o slide mostra os números do cômputo e o motivo.
3. **Negativação por base e por avião**:
   - resumo por base: dias, pontos da MMAM, emergências que negativaram e
     "MMAM sem esses dias", com quanto faltou para IFD 1,00;
   - um slide por avião negativado, em blocos por base (a base que mais
     pesou primeiro): ficha (faixa de AIFP/IPLR em aberto, faixa
     negativada, motivo em itálico de cada dia em aberto que não contou,
     com a observação embaixo, trocas e linha do tempo), tabela com
     emergência, PN, item, categoria, tipo, quantidade, DT_EMG, INFO EMG,
     prazo, DPE da VEE ONE, estoque, período negativado, dias, pontos da
     MMAM e atendimento, e a nota do avião (JSON do mês). Se a tabela não
     cabe embaixo da ficha, vai para a lâmina seguinte.
4. **Trocas de peça entre aviões**: momentos da troca (se houver o JSON) e
   as trocas lidas da coluna U, 7 por lâmina.
5. **Pagamentos do Módulo I** (faixa do contrato e uma linha por NF mensal),
   **empréstimos do mês** (pelo pedido de envio) e **devoluções**
   (consumível × reparável, base inteira, com a tabela por destino),
   **reparáveis** (OS em aberto, onde se encontra e condição), **atrasos**
   (em aberto agora, com a mesma regra da aba Atrasos: comentário de
   cancelamento tira da lista) e **entregas do mês**.
6. **Orçamentos dos Módulos II e III**: os em andamento (linhas de orçamento
   sem NF na planilha 005 online, valor da coluna Pendente, andamento da
   coluna Observação sem a assinatura) e os faturados (NF, situação,
   pagamento, empenho).
7. **Como o site faz a conta**, com os motivos e o peso.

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
