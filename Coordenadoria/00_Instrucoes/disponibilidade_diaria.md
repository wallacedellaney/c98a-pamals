# Instruções — Disponibilidade Diária

## Fonte

Google Drive, pasta **"Atualização de Disponibilidade"** (id `1JLrUGunWo5ABsR3WuYo88b2WD4QWoxNH`) → ano (ex.: pasta "2026", id `1GUcW8HrIedJKfwNO68nPHaOO1zIn1MeM`) → mês (ex.: "07 Julho", id `10IxiLjPonqd2zw6Vm0pVeAf1CUF1gsRw` — nome do mês muda todo mês, tem que buscar de novo) → um Google Doc por dia, nomeado "Disponibilidade DD/MM". Cada doc é o texto que vira a mensagem de WhatsApp diária de disponibilidade da frota C-98.

**Confirmado pelo Wallace: só sai relatório de segunda a sexta** (sem fim de
semana). Isso é esperado, não é uma falha — ao buscar "o mais recente", não
existir relatório de sábado/domingo é normal. A comparação "mudanças desde
[data anterior]" (na seção own do site) deve sempre comparar com o **último
relatório realmente existente**, seja ele de ontem ou de sexta-feira (se hoje
for segunda) — nunca pular ou tentar inventar um relatório de fim de semana
que não existe.

**Desatualizado — a partir de 2026-07-09 esta fonte tem credencial própria e
busca automática** (parágrafo antigo mantido por contexto histórico: já
existiu um tempo em que só o Claude buscava manualmente na conversa). Ver
`C-98A PAMALS/00_Instrucoes/atualizacoes.md` pra arquitetura completa (roda
de 2 em 2h, seg-sex, via GitHub Actions + Mac). O botão "🔄 Atualizar dados"
do site continua só reprocessando os `.txt` já salvos localmente (não busca
nada novo sozinho) — ver seção "Sempre busca o dia de hoje" abaixo pra como
o site passou a se garantir sem depender só desse ciclo de 2h.

Isso é o mesmo padrão já usado no RAC e no Contrato 005 (ver `CLAUDE.md` da Coordenadoria).

Cada relatório processado fica salvo como um arquivo próprio — nunca sobrescrever relatórios antigos, para manter o histórico.

## "Sempre busca o dia de hoje" + aviso de desatualizado (2026-07-23)

Pedido do Wallace: "a disp diarai, sempre busca o dia de hj e atualiza, se
tiver desatualizdo se encomode, e sempre ta seleiconado o no dia de
referencia o dia correto, se tiver errado avisar , deixar escrito la
quando buscou a ultima atualizacao". Motivo: a automação de 2 em 2h (ver
`atualizacoes.md`) já se mostrou não 100% confiável (GitHub Actions
atrasando/pulando horários, `launchd` do Mac travado por dias — ver seção
"Achado e corrigido em 2026-07-23" nesse arquivo) — em vez de só esperar
o próximo ciclo, a própria página de Disponibilidade Diária agora se
garante sozinha:

- Ao abrir a página, `_garantir_relatorio_hoje()`
  (`coordenadoria/secoes/disponibilidade_diaria.py`) checa o Drive **na
  hora** (não só reprocessa local) — se hoje for dia útil (seg-sex) e
  ainda não tiver relatório de hoje salvo, busca de verdade. Cacheado por
  30 minutos (`st.cache_data(ttl=1800)`, compartilhado entre todo mundo
  que abrir a página) — não bate no Drive a cada acesso, só no máximo uma
  vez a cada meia hora.
- Se achar um relatório novo, a página recarrega sozinha (`st.rerun()`) e
  volta o seletor pro mais recente (`disp_idx = 0`) — sempre a data
  correta selecionada por padrão.
- Mostra sempre uma linha de status logo no topo: "✅ Relatório em dia.
  Última verificação no Drive: HH:MM" — ou, se o relatório mais recente
  não for o de hoje (mesmo depois de tentar buscar), um aviso visível
  (`st.warning`) dizendo há quantos dias está desatualizado. Qualquer erro
  ao falar com o Drive (credencial, rede) também vira aviso visível, nunca
  quebra a página.
- Import em processo (`import extrair_disponibilidade_diaria`, não
  subprocesso) — precisa de `Coordenadoria/05_Scripts/python` no
  `sys.path` (mesmo padrão de `fechamento_mensal.py` no Contrato 005) e de
  `drive_sync.garantir_credencial_arquivo()` antes de chamar
  `atualizar_do_drive()`, pra funcionar tanto local quanto no Streamlit
  Cloud (credencial vem do secret `GOOGLE_SERVICE_ACCOUNT_JSON` se o
  arquivo `.secrets/service_account.json` ainda não existir).

## Aba "Evolução e histórico" (2026-07-23)

Pedido do Wallace: "historico de disponibidade, vamos criar tb, sei que
posso selecionar o dia, mas historicos semanais, e comparacoes diarias,
mensais, tudo ali dentro da disponiblidade diaria mesmo" — tudo dentro da
mesma página (não uma tela separada). A comparação diária (com o
relatório imediatamente anterior) e a seleção de data já existiam; o que
faltava era a visão de **semana** e **mês**, agora numa 2ª aba
("Situação do dia" continua com tudo que já existia — cards, previsão,
comparação diária, alertas, painel por unidade):

- **Histórico da semana** (segunda a sexta, mesmo critério já usado em
  Empréstimos): seletor de semana, tabela com D/M/% disponibilidade/
  Indisponíveis por dia útil. Dia sem relatório salvo (ex.: não saiu
  relatório naquele dia, ou é uma sexta que ainda não chegou) aparece
  como "—".
- **Comparação mensal**: gráfico de linha com a **média de D e de M por
  mês** (decisão confirmada com o Wallace — média simples dos relatórios
  daquele mês, não pondera por dias úteis restantes).

## Gráfico "Evolução no mês" (2026-07-31)

Pedido do Wallace: "coloca um grafico igual o da media mensal, que tem um
grafico do mes inteiro, pode ser naquele padrao, na aba de grafico e
historico, ai vc vai mostrando a evolucao no mes, coloca selecionavel o mes
tb, julho agost. importante o tanto de aeronave montada e o tanto de
aeronave disponivel(di+do)" — diferente da "Comparação mensal" (1 ponto =
média do mês inteiro, comparando vários meses lado a lado), este novo
gráfico (`_grafico_evolucao_mes`, logo acima da Comparação mensal na aba
"Evolução e histórico") mostra **1 ponto por dia**, dentro de um único mês
selecionável (seletor "Mês", igual ao padrão do Cômputo Mensal no Contrato
005) — 2 linhas: Disponíveis (D = DI+DO) e Montadas (M), em quantidade real
de aeronaves (não %). Sem ponto nos dias sem relatório salvo (fim de
semana).

## Bug corrigido em 2026-07-27 — DPE nunca era reconhecida (ponto final quebrava o regex)

Wallace, sobre a Diagonal de Manutenção: "previsao de disponibilidade ta
tudo igual 27 ate dia 02/08". Investigando, achei que **todas** as 14
aeronaves indisponíveis do relatório do dia tinham `dpe_data` vazio — mesmo
o relatório trazendo a data escrita (ex.: "2733 - II - ... - DPE: 28/07.").

**Causa real**: `RE_DATA_CURTA = re.compile(r"^(\d{2})/(\d{2})$")` exige
que a string termine (`$`) logo depois dos dígitos — mas o relatório
sempre fecha a linha da aeronave com **ponto final** ("DPE: 28/07."), então
o texto chegava em `_parse_dpe()` como `"28/07."`, com o ponto sobrando, e
o regex nunca batia. Resultado: `dpe_data` ficava `None` pra praticamente
toda aeronave indisponível, e `_previsao_situacao_7dias()` (Diagonal de
Manutenção) caía sempre no fallback "+14 dias" em vez da DPE real — como
14 dias é maior que a janela de 7 dias mostrada, a previsão inteira parecia
travada/idêntica a semana toda (a única variação vinha de inspeções
programadas da Diagonal terminando no meio da semana, não da DPE).

**Corrigido**: `_parse_dpe()` agora tira um ponto final (`.rstrip(".")`) do
texto antes de tentar casar com os regex de data. Testado com o relatório
de 27/07: as 14 aeronaves indisponíveis passaram a ter DPE de verdade
(28/07, 31/07, 27/07, 03/08, 30/09 etc., além dos casos de texto livre tipo
"A ser definido"/"Aguarda DPE do PAMASP" que continuam sem data, como
esperado) — a previsão de 7 dias na Diagonal de Manutenção passou a variar
dia a dia de verdade.

## Bug corrigido em 2026-07-23 — a verificação só rodava dentro da própria página

Wallace, sobre a Diagonal de Manutenção ("Previsão de situação — próximos 7
dias"): "nao ta batendo com a disp diaria, tem que ir atualizando ne". Causa
real: `_garantir_relatorio_hoje()` (a busca automática "na hora" descrita
acima) só rodava dentro do `render()` da própria página Disponibilidade
Diária — se o Wallace abrisse direto "Diagonal de Manutenção" (ou
"Dashboard") sem visitar Disponibilidade Diária antes na mesma sessão, essa
verificação nunca disparava, e `disp_aeronaves`/`disp_relatorios` ficavam
com o que já estava em disco (só a automação de 2 em 2h atualizava).

**Corrigido**: a função foi promovida pra `coordenadoria/utils.py`
(`garantir_disponibilidade_atualizada()`) e passou a ser chamada em
`coordenadoria_app.py::render()`, **antes** de `carregar_tudo()` — ou seja,
roda uma vez por acesso à Coordenadoria, **qualquer** que seja a página
escolhida, e os dados já chegam frescos na primeira renderização (não
precisa mais de `st.rerun()` como no design original). O resultado fica
disponível em `dados["disp_status_atualizacao"]` pra quem quiser mostrar
status (hoje só a própria Disponibilidade Diária mostra).

## Bug corrigido em 2026-07-07 — BOM quebrava o parser na busca automática

Na primeira vez que a busca automática (`atualizar_do_drive()`, GitHub
Actions) efetivamente baixou um relatório novo direto do Drive (07/07/2026,
já que os relatórios anteriores tinham sido salvos manualmente por mim,
Claude, nunca pelo caminho automático de verdade), o parser quebrou com
`KeyError: 'data_referencia'`. Causa: o Google Docs exporta texto puro
(`text/plain`) com um **BOM** (`﻿`) no início do arquivo — isso fazia a
1ª linha não bater com `RE_TITULO` (`^\*C-98...`), então `data_referencia`
nunca era preenchido. Corrigido lendo/decodificando com `utf-8-sig` (que
descarta o BOM se existir, e não faz diferença se não existir) em vez de
`utf-8`, tanto na gravação (`atualizar_do_drive`) quanto na leitura
(`parse_relatorio`). Também descobrimos, ao investigar isso, que o
agendamento do GitHub Actions das 10h simplesmente não disparou nesse dia
(nenhuma execução registrada, nem erro) — falha conhecida do GitHub Actions
em disparar a 1ª ocorrência de um `schedule` recém-criado; resolvido rodando
manualmente. Ver `00_Instrucoes/atualizacoes.md`.

## Formato do relatório (texto)

```
*C-98 - DD/MM/AAAA*
*RESUMO:*
*Disponibilidade*
XX D / XX M
(XX DI / XX DO / XX II / XX IN / XX ITR / XX IS / XX IP)

*Previsão até o final do dia: XX D / XX M*

*Previsão de disponibilidade semanal*
*Disponíveis:* XX
- matricula, matricula, ...
*Montadas:* XX
- matricula, matricula, ...

*Esforço Aéreo*
Anual: HH:MM:SS / HH:MM:SS / XX,XX%

*Motores disponíveis: XX*

*NOME DA UNIDADE*
[ ] matricula - SITUACAO - ocorrência (opcional) - DPE: condição (opcional)
```

## Definições confirmadas (documento "TIPOS_DE_DISPONIBILIDADE_E_EMERGENCIAS", DIRMAB)

* **D — Disponível** = DI + DO.
* **M — Montada** = aeronaves sem AIFP e sem IPLR pendente (independente da situação operacional). **D e M são indicadores independentes — não somam o total da frota.** O relatório só informa o total M da frota, não por aeronave (só sabemos quais aeronaves vão *virar* montadas essa semana, pela lista da "Previsão de disponibilidade semanal").

| Código | Significado |
|---|---|
| DI | Disponível — aeronave e equipamentos de missão totalmente operacionais. |
| DO | Disponível não completamente operacional — pode voar, mas com restrição (ex.: rádio, farol de pouso). |
| II | Indisponível por manutenção **programada** (inspeção prevista). |
| IN | Indisponível por manutenção **não programada** (pane, achado de inspeção). |
| IS | Indisponível por **suprimento** — falta de material (IPLR = paralisa linha de revisão; AIFP = impede o voo). |
| ITR | Indisponível por **transporte** — aguardando material em trânsito. |
| IP | Aparece nos relatórios reais (ex.: "estocada", "acidentada") mas não está definido no documento oficial revisado — tratar como indisponibilidade de longo prazo/permanente até confirmação do Wallace. |
| IE (não visto nos relatórios de 2026) | Indisponível por estocagem — sem previsão de retorno ao projeto. |
| IT (não visto nos relatórios de 2026) | Indisponível por instrumentação (atividade do IPEV). |

**DPE** = Data Prevista de Entrega/liberação. Pode ser uma data (`DD/MM` ou `DD/MM/AAAA`) ou uma condição em texto livre (ex.: "Aguarda DPE do PAMASP", "A ser definido", "02 dias após chegada do item") — quando não há data concreta, **não inventamos uma data**, guardamos a condição como texto.

## Cobertura da frota

O relatório diário lista tipicamente **29 das 30 aeronaves** da frota RAC — falta a **2701** (Sem condições / acidentada no RAC), que aparentemente não entra no acompanhamento operacional diário. Confirmar com o Wallace se isso é sempre assim.

## O que extrair

`extrair_disponibilidade_diaria.py` lê todos os `.txt` de `01_Bases_Originais/Disponibilidade_Diaria/` e gera `02_Dados_Tratados/base_disponibilidade_diaria.xlsx` com duas abas:

1. **Relatorios** — uma linha por dia: contagens (D, M, DI, DO, II, IN, ITR, IS, IP), previsão até o final do dia, previsão semanal (quantidade + matrículas que devem transicionar), esforço aéreo anual (previsto/realizado/%), motores disponíveis.
2. **Aeronaves** — uma linha por aeronave x relatório: matrícula, unidade, situação, ocorrência (texto livre), DPE (data, se identificada, ou condição em texto).

Checagem de consistência automática: soma dos códigos (DI+DO+II+IN+ITR+IS+IP) do resumo deve bater com a quantidade de aeronaves listadas naquele relatório — se não bater, entra como inconsistência no log.

## Escopo da primeira versão do site (definido pelo Wallace)

Wallace pediu uma especificação bastante ampla (34 seções: importação manual de relatório com tela de validação, comparação entre datas quaisquer, histórico/linha do tempo por aeronave, exportação em PDF/Excel, configuração de siglas/cores, etc.). Construímos em fases:

**Fase 1 (feita)**: cabeçalho com data de referência, indicadores principais (D, M, % disponibilidade, previsão do dia, motores, esforço aéreo), distribuição por situação (DI/DO/II/IN/ITR/IS/IP), previsão semanal, comparação simples com o relatório imediatamente anterior (variação de D/M e mudanças de situação por aeronave), alertas classificados (crítico/atenção/programado), painel por unidade com aeronaves (cards clicáveis), busca e filtros.

**Feito em 2026-07-06**: página de detalhe por aeronave (clicar no card, no painel por unidade) com 2 abas — "Situação atual" (situação/ocorrência/DPE do relatório mais recente) e "Histórico" (linha do tempo de situação por relatório + tabela completa, exportável em CSV). Ver seção "Histórico por aeronave" abaixo.

**Próximas fases (não feitas ainda)**: importação manual de novo relatório com tela de validação dentro do site (por ora a entrada é sempre via Claude, ver acima), comparação entre duas datas quaisquer, exportação em PDF, tela de configuração de siglas e cores.

## Histórico por aeronave (a partir de 2026-07-06)

Diferente do RAC, aqui o histórico **já existia sem querer**: cada relatório
vira um `.txt` próprio (nunca sobrescreve o anterior), e
`extrair_disponibilidade_diaria.py` já lia todos os arquivos salvos e montava
uma linha por aeronave x relatório na aba "Aeronaves" — só faltava uma tela
pra mostrar isso, que foi construída agora (ver acima).

O histórico só cobre os relatórios que já foram efetivamente salvos
localmente (ver seção "Fonte") — não há relatório de fim de semana, então a
linha do tempo pula sábados/domingos normalmente, e isso é esperado.

### Cruzamento com o RAC (a partir de 2026-07-06)

A tabela de histórico ganha uma coluna extra, "Pendências RAC (mesmo dia)",
com o total de PNs distintos faltantes daquela aeronave no RAC, na mesma
data do relatório de Disponibilidade — mostra "—" quando o RAC não tem
snapshot daquele dia (histórico do RAC só começa em 2026-07-06, ver
`rac.md`) ou quando a aeronave não tinha nenhuma pendência registrada.

Identidade visual: reaproveita os mesmos componentes/cores/tipografia já usados no RAC e no restante do site (ver `Contrato 005/Dashboard/00_Instrucoes/00_BRAND/identidade_visual.md`).

## Página "O que não bate" (2026-12-31, refeita em 02/01/2027)

Pedido do Wallace: cruzar a diária mais recente com a planilha de emergências **inteira** (todos os provedores; a base tratada do Contrato 005 só guarda VEE ONE). A tela só mostra o fato, não altera nada.

* `data/cruzamento.py`: regras da diária e das emergências (DPE vencida, de hoje, adiada ou sem data; quantidade de AIFP/IPLR; peça depois da DPE ou sem data; disponível com AIFP aberta; resumo que não fecha). As aeronaves em montagem (2726, 2728, 2730 e 2734) ficam fora das regras de DPE adiada e de peça.
* `data/nao_bate.py`: junta tudo por avião e diz **quem acerta** (`ACERTO`). DPE que só espera a peça ("05 dias após chegada do item") é de quem entrega a peça. `components/nao_bate/`: tela, com filtro por quem acerta; clicar no avião abre a ficha.
* **Contagem igual à do Dashboard:** a diária conta o que está aberto no SILOMS, inclusive o que já tem baixa na planilha. Só não bate quando a soma dos dois difere.
* **Baixa num aviso só:** a peça com baixa na planilha e ainda no SILOMS ou na RAC aparecia em até três avisos.
* **Diagonal:** avisa quando a inspeção já era para ter começado e a diária, posterior a essa data, mostra o avião voando.
* "Não fecha" (vermelho) é o mesmo número do quadro do Dashboard. DPE adiada é só para acompanhar.

**Leitura da DPE (mesma data):** `15/01/27` passou a ser reconhecida, e a data
sem ano usa o ano mais próximo do relatório (`10/01` em dezembro é do ano
seguinte).

## Tela "Situação do dia" (01/01/2027, pedido do Wallace)

Mesmo visual do painel da frota: cores, letra B612 e aviões clicáveis, que abrem a ficha no Dashboard (`abrir_ficha`).

* `data/diaria.py` — dados do relatório, mudanças desde o anterior e aviões por unidade. Testes em `tests/test_diaria_tela.py`.
* `components/diaria/` — tela. Usa a folha de estilo e as peças comuns do painel (`components/painel_frota/painel.css` e `comum.js`); mexer nelas muda as duas telas.
* **Cor = situação na diária** (DI verde, DO azul claro, II amarelo, IN vermelho, IS/ITR/IT lilás, IP/AD cinza). No painel da frota a cor é a da volta ao voo; por isso o nome da situação vem sempre escrito.
* **O que mudou** inclui a DPE: além de trocar de situação, entrar ou sair, mostra DPE que mudou, apareceu ou sumiu.
* Dias até a DPE contam de hoje no último relatório e da data do relatório nos antigos.
* Clicar no nome da situação ou buscar destaca os aviões e apaga os outros, sem esconder.
* Os botões Anterior e Próximo mudam o próprio seletor de data, pelo `on_click`.

A aba "Evolução e histórico" não mudou.
