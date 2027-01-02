"""Situação de cada item de Vencimentos na data de hoje. Só cálculo.

O arquivo da base vale para o mês em que foi enviado. Nos itens por calendário,
a data continua correndo depois disso: um item com "2 meses" em outubro já
venceu em janeiro, mesmo que o arquivo não diga. Hora e pouso não correm
sozinhos, e a data deles é só previsão, então valem como vieram.
Ver 00_Instrucoes/vencimentos.md.
"""

import pandas as pd

# Antecedência do aviso de "próximo", definida pelo Wallace: 100 h, 50 pousos, 3 meses.
LIMITE_ALERTA = {"Hora": 100, "Pouso": 50, "Calendário": 90}
# Diferença aceita entre a data e o prazo escritos no mesmo item. Acima disso, um dos dois está errado na fonte.
TOLERANCIA = 90
CONFERIR = "Conferir data"


def situacao(item, hoje):
    """Vencido, Próximo, Ok, Conferir data, ou o próprio tipo quando não há prazo contado."""
    hoje, tipo, prazo = pd.Timestamp(hoje), item["tipo_vencimento"], item["disponibilidade_valor"]
    # Célula vazia volta do Excel como NaN, e bool(NaN) é True.
    if pd.notna(item["vencido"]) and bool(item["vencido"]):
        return "Vencido"
    if tipo not in LIMITE_ALERTA:
        return tipo
    data = pd.to_datetime(item.get("data_vencimento"), errors="coerce")
    if tipo == "Calendário" and pd.notna(data) and pd.notna(prazo):
        mes = item.get("mes_fonte")
        referencia = pd.Timestamp(f"{mes}-01") if isinstance(mes, str) and mes else hoje
        confere = abs((data - referencia).days - prazo) <= TOLERANCIA
        if data < hoje:
            return "Vencido" if confere else CONFERIR
        if confere:
            prazo = (data - hoje).days
    return "Próximo" if prazo <= LIMITE_ALERTA[tipo] else "Ok"
