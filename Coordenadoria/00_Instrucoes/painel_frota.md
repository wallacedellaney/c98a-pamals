# Instruções — Frota por base (Dashboard da Coordenadoria)

Pedido do Wallace em 01/01/2027, para a reunião de análise crítica de segunda e
quinta: todos os aviões à vista, agrupados por base; clicar no avião abre tudo
sobre ele (disponibilidade, emergências e tratamento, previsões, motor/HSI); e a
diagonal dentro de cada base, para saber movimentar entre os aviões.
Substituiu o Dashboard antigo (totais e gráficos sem clique).

## Onde está

* `data/frota.py` — cálculo, sem Streamlit. Testes em `tests/test_painel_frota.py`.
* `components/painel_frota/` — tela (JS/CSS). O clique responde no navegador, sem recarregar.
* `secoes/dashboard_geral.py` — liga os dois; `abrir_ficha(matricula)` abre a ficha a partir de outra tela (a Diagonal usa, ao clicar na barra).

## Regras

* **A diária manda.** Situação, DPE e parada vêm sempre do último relatório. A diagonal (MAPEM) só vale para o que começa depois da DPE; o que começa antes já faz parte da parada. Avião parado sem data fica parado os 90 dias.
* **Nada é guardado.** O painel é refeito das bases a cada abertura: atualizar a diária, as emergências, a diagonal, os motores ou o RAC já muda a tela. O rodapé e as notas mostram a data de cada fonte.
* **Diagonal da base atual.** Se outra base ainda lista o avião, vale a da base em que ele está na diária. Sem nenhum lançamento dela, usa a da outra base e diz qual é.
* **Livres na semana** = aviões em linha menos os parados e os em inspeção. Faixa (ex.: 0–3) quando a diagonal só informa o mês. Cinza quando falta diagonal de algum deles. IP, AD e montagem (2726, 2728, 2730, 2734) ficam fora da conta.
* **Não fecha** = mesmas regras graves da página "O que não bate" (`data/cruzamento.py`).
* **Motor em atenção** = falta motor no RAC, HSI na ocorrência da diária, TBO/HSI previsto em até 90 dias (ou já passado), ou até 100 h disponíveis.
* **Sem registro** (era "sem tratamento" até 01/01/2027; o Wallace lembrou que às vezes alguém tratou e só falta escrever, como no recesso). A tela mostra há quantos dias cada uma está aberta e quantas passam de 60 dias. Definição: emergência aberta sem nada na coluna da coordenadoria, na da VEE ONE, em nota da coordenação no SILOMS (TCTR) nem no registro abaixo, e que o SILOMS não dá como expedida. Não conta a montagem. Observação do SILOMS que só diz quem pediu ("ATD ANV 2740 SOL...") aparece na ficha, mas não é tratamento.

## Visual (01/01/2027, 2ª versão, pedido do Wallace)

* Topo com a frota desenhada, cada avião na cor da situação e clicável; uma linha por avião nas bases.
* Letra **B612** (feita para telas de cabine), só neste painel; carregada do Google Fonts, com a do sistema de reserva.
* Cada caixa da diagonal diz o que é e de onde vem: amarelo e vermelho = diária; azul claro = diagonal; azul tracejado = diagonal que só informa o mês. O texto vai dentro da caixa, ao lado, ou encurtado (`encaixar` em `painel.js`).

O menu das telas fica no topo desde 01/01/2027 (`_menu()` em `coordenadoria_app.py`); antes ficava no fim da página.

## O que falta (RAC), por VEE ONE e FAB

Regra do Wallace (01/01/2027): **peça da VEE ONE segue a planilha de emergências; peça da FAB segue a RAC.** Cálculo em `data/faltas.py`.

* Cada item da RAC procura a emergência nesta ordem: mesmo avião e PN na planilha; número no SILOMS que acompanha a RAC; mesmo nome com **PN alternado**, só quando há uma única peça com esse nome dos dois lados (a ficha avisa qual é o outro PN).
* Dono: provedor "VEE ONE" na planilha é VEE ONE; PAMA-SP, PAMA-LS e ATM são FAB; sem emergência na planilha, "Sem provedor definido".
* Peça da VEE ONE com baixa na planilha e ainda na RAC não conta como falta: vai para "Ainda na RAC, mas já com baixa na planilha" e para a página "O que não bate". Normalmente falta encerrar no SILOMS. Peça da FAB nessa situação continua na falta, com o aviso.
* AIFP ou IPLR da VEE ONE aberta na planilha conta como falta mesmo que a RAC não liste.
* As demais emergências abertas que a RAC não lista vão para o bloco de baixo. ANCE ali é normal (não para o avião); AIFP e IPLR levam aviso.
* Sem nada achado, a ficha diz isso e sugere conferir com a base.

## Histórico do avião

Painel rolável na ficha (`data/historico.py`): mudanças na diária, emergências abertas e atendidas, tratamentos e comentários dos grupos, dos últimos 180 dias.
Na tela, os comentários dos grupos têm aba própria, **WhatsApp**, e no "Tudo" aparecem com a marca WhatsApp e o nome do grupo.
**A conversa nunca passa por este repositório, que é público.** O Mac grava os comentários numa planilha privada do Wallace (`escritorio-fiscalizacao/ferramentas/grupos_site.py`; só os grupos "Demandas C-98", sem nome nem telefone; conversa direta nunca entra) e o site lê dela com a conta de serviço, depois da senha (`carregar_comentarios_grupos()`, atualiza a cada 30 min). A planilha precisa estar compartilhada só com a conta de serviço, como editora.
O arquivo local `comentarios_grupos.json` (`--local`) serve para ver a tela no Mac e está no `.gitignore`.

## Motor trocado que a planilha ainda não mostra

`motores_trocados` no arquivo de tratamento. Vale só enquanto a planilha MOTORES C-98 trouxer o `sn_antigo`; quando ela mudar, o registro deixa de valer sozinho.

## Tratamento informado na conversa

`01_Bases_Originais/Tratamento/tratamento_emergencias.json`. Um item por emergência
(`emergencia`) ou por aeronave (`aeronave`, sem `emergencia`), com `texto`, `data`
(AAAA-MM-DD) e `origem`. Vale o mais recente e tem prioridade sobre a planilha.
A planilha de emergências continua sendo a fonte do que se escreve à empresa.
Nunca registrar o que foi dito em reserva: todos com a senha do site leem.

## Próxima etapa combinada

Faixa de hora, dinheiro e contrato (esforço aéreo, MMAM e saldo do 005), com atalho para o detalhe.
