"""Nome curto de uma inspeção, tirado do texto que a base escreveu na diagonal. Só cálculo."""

import re

RE_ID = re.compile(r"ID ?(?:5-?15-?)?((?:\d[\dA-Z]B?|M[A-Z])(?:[/,] ?(?:\d[\dA-Z]B?|M[A-Z])(?![\dA-Z]))*)", re.IGNORECASE)
# Horas do motor: "3100H (MOT)", "MOT 3100FH", "INSP MOT, 400FH", "1100FH MOTORES", "MOT, MOT1M12, 300 H".
RE_MOTOR = re.compile(r"(\d{2,5}) ?H ?\(MOT\)|\bMOT\b(?: \(CAL\))?[^A-Z\d]*(?:MOT\d\w+[^A-Z\d]*)*(\d{2,5}) ?F?H|(\d{2,5}) ?FH MOTORES", re.IGNORECASE)
RE_BATERIA = re.compile(r"BAT ?\(\d+ ?H\)|\d+ ?H ?\(BAT\)", re.IGNORECASE)


def _unicos(itens):
    return list(dict.fromkeys(itens))


def titulo(motivo):
    """("Inspeção 4400 FH e TBO do motor", "4400"): o nome inteiro e o que cabe em caixa pequena."""
    t = RE_BATERIA.sub("", motivo)
    motor = _unicos(next(h for h in m if h) for m in RE_MOTOR.findall(t))
    # "EXT 10 H" é extensão de prazo, não inspeção: horas abaixo de 50 ficam fora.
    horas = [h for h in _unicos(re.findall(r"(\d{2,5}) ?F?HS?\b", RE_MOTOR.sub("", t), re.IGNORECASE)) if int(h) >= 50]
    ids = _unicos(i.strip().upper() for bloco in RE_ID.findall(t) for i in re.split("[/,]", bloco))
    partes, curto = [], ""
    if horas:
        partes, curto = [f"{' e '.join(horas[:2])} FH"], horas[0]
    elif ids:
        partes, curto = [f"ID {', '.join(ids[:3])}{'…' if len(ids) > 3 else ''}"], f"ID {ids[0]}"
    if motor and not horas:
        partes.append(f"motor {motor[0]} FH")
        curto = curto or motor[0]
    extra = [nome for achar, nome in ((r"TBO MOTOR", "TBO do motor"), (r"\bHSI\b", "HSI")) if re.search(achar, t, re.IGNORECASE)]
    if not partes and not extra:
        puro = re.sub(r"^1\. ", "", motivo)
        return (puro if re.match("insp", puro, re.IGNORECASE) else f"Inspeção {puro}"), ""
    nome = ", ".join(partes) + (" e " if partes and extra else "") + " e ".join(extra)
    return f"Inspeção {nome}" if partes else nome, curto or extra[0].split()[0]
