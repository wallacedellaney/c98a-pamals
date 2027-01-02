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

## Emergências numeradas (a diária manda na quantidade)

Regra do Wallace (01/01/2027, substitui "FAB segue a RAC" do mesmo dia): **a diária, que vem do SILOMS, diz quantas emergências param o avião; a planilha de emergências diz quais são, se é VEE ONE ou FAB e como estão; a RAC só confere.** Cálculo em `data/enumeradas.py`, testes em `tests/test_enumeradas.py`.

* **Lista:** AIFP e IPLR abertas no SILOMS, numeradas, VEE ONE primeiro e, em cada dono, as com baixa no fim. A que já tem baixa na planilha entra na lista, porque a diária ainda a conta, mas não soma nas abertas e mostra o comentário sem precisar clicar.
* **Conta:** soma AIFP e IPLR da ocorrência da diária e compara com a lista: "bate com a diária", "falta achar N" ou "N a mais que a diária". Sem número na diária, a ficha avisa. Em 31/12/2026, 2726, 2729, 2730 e 2740 batiam; 2721 tinha 1 a mais e no 2734 faltava 1.
* **Dono:** provedor "VEE ONE" na planilha é VEE ONE; PAMA-SP, PAMA-LS e ATM são FAB; vazio é "Sem provedor definido".
* **ANCE** fica em bloco próprio, porque não para o avião.
* **RAC:** cada emergência diz se a RAC também lista a peça (`montar_faltas` em `data/faltas.py` casa pelo PN, pelo número no SILOMS ou pelo nome, quando o PN é alternado). O que só a RAC lista fica recolhido no fim. Peça da VEE ONE que a planilha baixou e a RAC ainda lista continua em "O que não bate".
* **Movimentos:** abertura, notas da coordenadoria (separadas pela assinatura "Nome dd/mm/aa"), baixa e, na VEE ONE, cada mudança de DPE e o que a empresa escreveu, lidos das abas "Histórico de Atualizações Vee O" e "Atualização Vee One - Atual". A data da VEE ONE é a da planilha em que a informação apareceu.
* **O que a planilha atual perdeu:** quando o texto ou a DPE da VEE ONE some da aba principal, a ficha usa o último do histórico e diz de quando é.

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
