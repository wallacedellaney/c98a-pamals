"""Diagonal de Manutenção: mesma conta do Dashboard, um ano à frente."""

from datetime import date
import json
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests"), str(RAIZ / "Coordenadoria" / "03_Dashboard")]

from coordenadoria.data.diagonal import montar_diagonal, tabela  # noqa: E402
from coordenadoria.data.inspecao import titulo  # noqa: E402
from test_painel_frota import HOJE, diagonal, diaria, painel  # noqa: E402


def tela(avioes, eventos=(), fontes=None, **extra):
    return montar_diagonal({"disp_aeronaves": diaria(*avioes), "diagonal": diagonal(*eventos), **extra}, None, HOJE, fontes)


def avioes_de(p):
    return {a["mat"]: a for b in p["bases"] for a in b["avioes"]}


AVIOES = [("2709", "6º ETA", "II", "", date(2027, 1, 8)), ("2720", "6º ETA", "DI", "", None), ("2721", "6º ETA", "IS", "", None),
          ("2722", "2º ETA", "DI", "", None)]
EVENTOS = [("BABR", "2709", "2027-01-06", "2027-01-12", "0A", "exata"), ("BABR", "2709", "2027-03-01", "2027-03-07", "06", "exata"),
           ("BABR", "2720", "2027-01-06", "2027-01-14", "3500 FH", "exata"), ("BABR", "2720", "2027-08-01", "2027-08-31", "0A", "mensal"),
           ("BANT", "2722", "2027-01-01", "2027-03-07", "4400 FH TBO MOTOR", "exata")]


class Diagonal(unittest.TestCase):
    def test_mesma_conta_do_dashboard(self):
        campos = ("sit", "dpe", "voando", "longa", "motor", "semDiagonal", "diagonalDe")
        d = {a["mat"]: a for b in painel(AVIOES, EVENTOS)["bases"] for a in b["avioes"]}
        for mat, a in avioes_de(tela(AVIOES, EVENTOS)).items():
            self.assertEqual([a[c] for c in campos], [d[mat][c] for c in campos])
            self.assertEqual([(e["ini"], e["motivo"]) for e in a["eventos"] if e["ini"] < 90], [(e["ini"], e["motivo"]) for e in d[mat]["eventos"]])

    def test_parado_sem_data_nao_ganha_data(self):
        a = avioes_de(tela(AVIOES, EVENTOS))["2721"]
        self.assertEqual((a["parada"]["semData"], a["parada"]["fim"]), (True, 365))

    def test_proximos_sete_dias(self):
        p = tela(AVIOES, EVENTOS)
        self.assertEqual([d["disponiveis"] for d in p["proximos"]], [2, 2, 1, 1, 2, 2, 2])
        self.assertEqual((p["proximos"][2]["saem"], p["proximos"][4]["voltam"]), (["2720"], ["2709"]))
        self.assertEqual([(x["mat"], x["quando"], x["confirmada"]) for x in p["atrasadas"]], [("2722", "01/01 a 07/03", True)])
        antes = montar_diagonal({"disp_aeronaves": diaria(*AVIOES, dia=date(2026, 12, 31)), "diagonal": diagonal(*EVENTOS)}, None, HOJE)
        self.assertFalse(antes["atrasadas"][0]["confirmada"])

    def test_ate_onde_a_base_lancou(self):
        p = tela(AVIOES, EVENTOS, {"diagonal": {"BABR": "10/2026"}})
        self.assertEqual([(b["sigla"], b["ate"], b["diagonalMes"]) for b in p["bases"]], [("BANT", "07/03/2027", ""), ("BABR", "31/08/2027", "10/2026")])
        self.assertEqual(avioes_de(p)["2722"]["ateDia"], (date(2027, 3, 7) - HOJE).days + 1)
        json.dumps(p, allow_nan=False)

    def test_tabela_na_ordem_em_que_chegam(self):
        self.assertEqual([(t["Avião"], t["Data"]) for t in tabela(tela(AVIOES, EVENTOS))],
                         [("2722", "semana marcada"), ("2720", "semana marcada"), ("2709", "semana marcada"), ("2720", "só o mês")])

    def test_sem_diaria(self):
        self.assertIsNone(montar_diagonal({"disp_aeronaves": pd.DataFrame()}, None, HOJE))

    def test_nome_da_inspecao(self):
        for texto, nome in {
            "ID 01,06,08 09,20 4400 FH TBO MOTOR": ("Inspeção 4400 FH e TBO do motor", "4400"),
            "INSPEÇÃO, 06B/08, 8400HS, INSP MOT, 400FH": ("Inspeção 8400 FH", "8400"),
            "1. ID5-15-0A, 2. 3300H (MOT), 3. MOT1M12, 5. BAT(100H)": ("Inspeção ID 0A, motor 3300 FH", "ID 0A"),
            "ID5-15-0A /-01 (6200FH) E 1100FH MOTORES": ("Inspeção 6200 FH", "6200"),
            "MOT, MOT1M12, 300 H": ("Inspeção motor 300 FH", "300"), "ID5-15-01/09/20": ("Inspeção ID 01, 09, 20", "ID 01"),
            "AT %2243 EXT 10 H CEL": ("Inspeção AT %2243 EXT 10 H CEL", ""), "1. CORR42M": ("Inspeção CORR42M", ""),
            "1. ID5-15-03; HSI": ("Inspeção ID 03 e HSI", "ID 03"), "INSP1-54M": ("INSP1-54M", "")}.items():
            self.assertEqual(titulo(texto), nome, texto)


if __name__ == "__main__":
    unittest.main()
