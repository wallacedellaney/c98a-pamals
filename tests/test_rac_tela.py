"""RAC por avião: o que falta por VEE ONE e FAB, e a mesma peça em mais de um avião."""

from datetime import date
import json
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests"), str(RAIZ / "Coordenadoria" / "03_Dashboard")]

from coordenadoria.data import rac  # noqa: E402
from test_painel_frota import HOJE, diaria, emg  # noqa: E402


def falta(mat, pn="P1", nome="FUEL PUMP", qtd=1):
    return {"matricula": mat, "unidade": "", "pn": pn, "nomenclatura": nome, "quantidade_faltante": qtd}


def com_pn(pn, **extra):
    linha = emg(**extra)
    linha[3] = pn
    return linha


def tela(pendencias, emergencias=(), avioes=("2709", "2721", "2728")):
    dados = {"disp_aeronaves": diaria(*[(m, "PAMA-LS" if m == "2728" else "6º ETA", "IS", "", None) for m in avioes]),
             "rac_pendencias": pd.DataFrame(pendencias, columns=["matricula", "unidade", "pn", "nomenclatura", "quantidade_faltante"]),
             "rac_aeronaves": pd.DataFrame([{"matricula": m, "contrato": "Fora do contrato" if m == "2701" else "Dentro do contrato"} for m in (*avioes, "2701")])}
    p = rac.montar(dados, pd.DataFrame(list(emergencias), columns=range(23)), {}, HOJE)
    json.dumps(p, allow_nan=False)
    return p, {a["mat"]: a for b in p["bases"] for a in b["avioes"]}


class RacTest(unittest.TestCase):
    def test_separa_dono_baixa_e_o_que_a_rac_nao_lista(self):
        _, a = tela([falta("2709"), falta("2709", "P2", "TRANSMITTER"), falta("2709", "P3", "BATTERY")],
                    [com_pn("P1", numero="111111111", item="FUEL PUMP"), com_pn("P2", numero="222222222", item="TRANSMITTER", provedor="PAMA-SP"),
                     com_pn("P9", numero="333333333", item="STRAP", provedor="PAMA-SP"), com_pn("P8", numero="444444444", item="LAMP", provedor="PAMA-SP", tipo="ANCE")])
        self.assertEqual({i["pn"]: i["dono"] for i in a["2709"]["falta"]}, {"P1": "VEE ONE", "P2": "FAB", "P3": ""})
        self.assertEqual([i["pn"] for i in a["2709"]["fora"]], ["P9"])  # a ANCE não para o avião

    def test_mesma_peca_em_mais_de_um_aviao(self):
        p, _ = tela([falta("2728", "P5", "BRAKE"), falta("2721", "P5", "BRAKE"), falta("2709"), falta("2721"), falta("2709", "P7", "HOSE")])
        self.assertEqual([(r["item"], [x["mat"] for x in r["avioes"]], r["emLinha"]) for r in p["repetidas"]],
                         [("FUEL PUMP", ["2709", "2721"], 2), ("BRAKE", ["2721", "2728"], 1)])

    def test_aviao_que_so_a_rac_traz(self):
        p, a = tela([])
        self.assertEqual((p["soNaRac"], a["2728"]["longa"], a["2709"]["falta"]), (["2701"], True, []))

    def test_sem_diaria(self):
        self.assertIsNone(rac.montar({"disp_aeronaves": pd.DataFrame(), "rac_pendencias": pd.DataFrame()}, pd.DataFrame(), {}, date(2027, 1, 4)))


if __name__ == "__main__":
    unittest.main()
