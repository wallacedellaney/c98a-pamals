# Instruções — Diagonal de Manutenção

## O que é

Projeção de indisponibilidade futura por aeronave, montada a partir dos
mesmos arquivos "Diagonal de Manutenção"/"Diagonal de Inspeção" que cada
operador manda na pasta do Drive "MAPEM / DIAGONAL / VENCIMENTOS" (mesma
estrutura ano → mês → operador usada em `vencimentos.md`, mas o arquivo de
Diagonal em vez de Controle de Vencimentos).

**Pedido do Wallace:** uma linha do tempo — eixo X o tempo, eixo Y as
aeronaves, mostrando onde cada uma vai estar indisponível a partir de hoje,
com um resumo somado (aeronaves indisponíveis por mês) embaixo.

## Formato da fonte (confirmado pelo Wallace)

Cada operador desenha a grade do seu jeito, mas o sinal é sempre o mesmo:
cada aeronave tem um bloco de 2 linhas — uma linha "HORAS VOO" (acompanha
horas acumuladas por período) e uma linha "INSP. PROG." / "IMPACTO DIAG."
(ou equivalente). **Quando essa segunda linha tem texto numa coluna de
tempo, a aeronave fica indisponível naquele período por causa do que está
escrito ali** — não é preciso adivinhar duração, o próprio texto (código de
inspeção, "IS", "sem motor" etc.) é o motivo.

`"IS"` = **Indisponível por Suprimento** (falta de peça/material), não é
erro nem "Inspeção de Sistema" — confirmado pelo Wallace.

**"Só inspeção mesmo" (confirmado pelo Wallace):** eventos que são só
status/condição — `"IS"` (sozinho, sem código de inspeção junto) e
`"Aeronave sem motor"`/`"sem motor"` — **não entram** como evento de
indisponibilidade programada, mesmo aparecendo na linha "INSP. PROG.". Só
inspeção programada de verdade (código de inspeção, TBO, COR, HSI etc.) vira
evento. Filtro em `RE_NAO_PROGRAMADO`/`eh_programado()` em `diagonal_parse.py`.

**Movimentação também não entra (01/01/2027):** "RECEBIDO DA EEAR EM...",
"ANV ACIDENTADA", "RECOLHIDA", "EEAR", "CLA" etc. saem quando não há código de
inspeção junto (`RE_SITUACAO` em `diagonal_parse.py`; 11 eventos do BANT).
**Falha de leitura não apaga nada:** se o arquivo de alguma base não abrir, o
script para com aviso e mantém a base tratada anterior. A aba **Fontes** guarda o
mês do arquivo em uso de cada base.

## Leitura refeita em 02/01/2027 (três erros corrigidos)

Até 01/01/2027, das 207 inspeções futuras mostradas no site só cerca de metade existia:

1. **Ano.** As planilhas põem 2026 e 2027 lado a lado, e o programa dava a tudo o último ano da linha: o que já tinha sido feito em 2026 aparecia em 2027. Agora o ano vira quando o mês volta para trás (dezembro → janeiro), e o rótulo "CONTROLE DE INSPEÇÕES 2027" só confere; se não bater, a leitura para e fica a base anterior.
2. **Colunas dos `.ods`** (BANT, DACTA II e BAMN). Células repetidas e mescladas eram puladas, e a inspeção caía em outro mês. Agora cada uma ocupa o seu lugar.
3. **"IMPACTO DIAG." do BANT** ia para o avião de baixo. A matrícula vale da linha dela até o próximo bloco; nunca se olha para baixo.

Como conferir depois de trocar um arquivo: as próprias bases escrevem datas no texto ("FIM: 15/09/26", "DE 14 A 18 DEZ") e as horas sobem em ordem (8.300, 8.400...). Se não casar com o período, a leitura está errada. Testes em `tests/test_diagonal_leitura.py`.

## O que é extraído

`extrair_diagonal_manutencao.py` grava `02_Dados_Tratados/base_diagonal_manutencao.xlsx`, aba **Diagonal**: operador, aeronave, período_início, período_fim, motivo e confiança. A leitura fica em `diagonal_parse.py` (`eventos_da_grade`) e a da BAMN em `eventos_bamn`.

* `exata`: o cabeçalho traz "Semana N" ou os dias ("12 - 18", BANT). `mensal`: só o mês (BAMN). `aproximada`: quatro registros antigos do PAMA-LS.
* Coluna sem semana nem dia (TOTAL, TSN) não é tempo e não entra.
* A mesma inspeção em semanas seguidas vira uma parada só. Na BAMN, não: repetir o texto no mês seguinte não diz que a parada é contínua.
* O BANT escreve os prazos antes de "======" e a inspeção depois; no motivo a inspeção vem na frente e os prazos depois de "| prazos:".
* Cada base tem seu próprio jeito: a matrícula pode estar na linha "HORAS VOO" ou na "INSP. PROG." (BABE), e o cabeçalho pode se repetir a cada bloco (BABE).

## Atualização de outubro/2026

Wallace (09/11/2026): "atualiza vencimentos, diagonal e MAPEM de outubro". Diagonais de outubro incorporadas para **BABE, BACG, BACO, BABR, CLA, DACTA II e BAMN** (setembro não tinha entrado; o sistema estava em agosto, e a BABE em julho). Abas mudaram de nome: BACG agora "DIAGONAL 2026" (era "DIAGONAL 2025"), BACO "DIAGONAL 2026 e 2027", CLA "OUT". **BANT** não mandou outubro e segue em agosto; **PAMA-LS** segue em agosto. Total: 378 eventos de 9 operadores.

## Atualização de agosto/2026

Wallace: "olha vencimentos e diagonais do mes de agosto e atualiza para gente
oq nao foi atualizado ainda". Fontes novas incorporadas para **BANT, DACTA
II, BABR, BACO, BACG, CLA e BAMN**. BABE não tinha pasta de agosto no Drive
ainda — permanece na fonte de julho.

**PAMA-LS ganhou fonte real pela primeira vez** — antes só existiam os
`EVENTOS_APROXIMADOS` (reconstrução manual, texto simplificado, porque o
binário original não transferia íntegro do Drive). A partir de agosto/2026 a
Diagonal real da PAMA-LS chegou em `.xlsx` (mesmo layout de grade dos outros
operadores) e foi registrada em `REGISTRO_GRADE`, lida pelo mesmo
`ler_grade_generica`. **Mas o layout da PAMA-LS tem uma particularidade**: o
texto de evento aparece na própria linha "2704" (equivalente à "HORAS VOO"
dos outros operadores), não numa segunda linha "IMPACTO DIAG." separada como
o padrão — por isso o parser genérico só capturou 1 evento real (out/2026) na
primeira conferência, bem menos do que o texto visível na planilha sugere.
Mantivemos os `EVENTOS_APROXIMADOS` antigos **em paralelo** (não removidos)
pra não perder cobertura histórica enquanto isso não for investigado a
fundo — se precisar de um parser dedicado pra PAMA-LS (como o `_ler_bamn`),
é só pedir.

## Atualização de julho/2026

Fontes novas incorporadas para BANT, DACTA II, BABR, BABE, BACO, BAMN e
BACG. O BACG passou de aproximado para leitura direta da planilha. CLA foi
mantido na fonte de junho (ela já cobre até outubro) e PAMA-LS permaneceu na
última fonte aproximada, pois esses dois operadores não tinham arquivo novo na
pasta mensal consultada em 14/07/2026. A consolidação também passou a remover
duplicatas exatas de operador/aeronave/período/motivo/confiança, necessárias
porque a grade do BANT repete alguns textos em células mescladas.

## Tela (refeita em 02/01/2027)

Pedido do Wallace: a Diagonal tem que dizer a mesma coisa que o Dashboard na reunião. As duas usam `frota.linha_do_tempo()`; muda só o alcance (90 dias lá, um ano aqui). Cálculo em `data/diagonal.py`, desenho em `components/diagonal/`, nome curto das inspeções em `data/inspecao.py`, testes em `tests/test_diagonal_tela.py`.

* **A diária manda.** A diagonal só vale para o que começa depois da DPE. Avião sem data ou com DPE vencida continua parado até o fim da linha; acabou o "+14 dias" que a tela antiga inventava.
* **Próximos sete dias:** disponíveis no fim de cada dia, quem volta (DPE) e quem para (inspeção com semana marcada). Inspeção que já deveria ter começado e o avião segue voando na diária não tira o avião da conta; aparece escrita embaixo.
* **Quem para em cada mês:** quantos e quais aviões, com o TBO/HSI previsto na planilha de motores. Tracejado quando a base só informou o mês.
* **Linha de cada avião**, por base, até o fim do 3º, 6º ou 12º mês. Listrado = a base ainda não lançou nada ali; não quer dizer avião livre.
* **Clique no avião:** texto completo de cada inspeção e a simulação "se voar X horas por mês", que divide as horas disponíveis do motor e não grava nada. Motor trocado (2733) só simula quando a planilha trouxer as horas dele.
* Parada longa e montagem ficam numa linha só, no pé da base.
* A tabela com todas as inspeções está no fim da tela.
