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
* **Sem tratamento** = emergência aberta sem nada na coluna da coordenadoria, na da VEE ONE nem no registro abaixo. Não conta a montagem.

## Visual (01/01/2027, 2ª versão, pedido do Wallace)

* Topo com a frota desenhada, cada avião na cor da situação e clicável; uma linha por avião nas bases.
* Letra **B612** (feita para telas de cabine), só neste painel; carregada do Google Fonts, com a do sistema de reserva.
* Cada caixa da diagonal diz o que é e de onde vem: amarelo e vermelho = diária; azul claro = diagonal; azul tracejado = diagonal que só informa o mês. O texto vai dentro da caixa, ao lado, ou encurtado (`encaixar` em `painel.js`).

## Histórico do avião

Painel rolável na ficha (`data/historico.py`): mudanças na diária, emergências abertas e atendidas, tratamentos e comentários dos grupos, dos últimos 180 dias.
Os comentários vêm de `02_Dados_Tratados/comentarios_grupos.json`, gerado no Mac por `escritorio-fiscalizacao/ferramentas/grupos_site.py` (só os grupos "Demandas C-98", sem nome nem telefone; conversa direta nunca entra).
**Esse arquivo está no `.gitignore` porque o repositório é público.** Só versionar depois que o Wallace tornar o repositório privado.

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
