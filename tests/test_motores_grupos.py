"""Tela Motores: o que está voando separado do que está em oficina ou recolhido."""

from datetime import date
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "03_Dashboard")]

from coordenadoria.data.motores_grupos import separar  # noqa: E402

HOJE = date(2027, 1, 4)


def linha(sn, mat, condicao="APL", tso=1000.0, pct=25.0, doc=None, dia=None, om="PAMASP"):
    return {"om": om, "sn": sn, "matricula": mat, "condicao": condicao, "parcial_tso": tso, "pct_tbo_voada": pct, "tbo": 4000.0,
            "numero_doc": doc, "data_doc": pd.Timestamp(dia) if dia else pd.NaT}


def grupos(linhas, avioes, meta=(), rac=(), registro=None):
    return separar({
        "motores_situacao": pd.DataFrame(linhas),
        "motores_diagonal_meta": pd.DataFrame([{"serial": s, "anv": a, "tso": 1.0, "hr_disp": h} for s, a, h in meta]),
        "motores_diagonal": pd.DataFrame(),
        "rac_pendencias": pd.DataFrame([{"matricula": m, "pn": "3044000", "nomenclatura": "ENGINE PT6A-114A", "quantidade_faltante": 1} for m in rac]),
        "disp_aeronaves": pd.DataFrame([{"matricula": m, "unidade": "2º ETA", "situacao": "DI", "ocorrencia": None, "dpe_data": None,
                                         "dpe_condicao": None, "data_referencia": pd.Timestamp(HOJE)} for m in avioes])}, registro, HOJE)


class SepararTest(unittest.TestCase):
    def test_oficina_nao_aparece_entre_os_dos_avioes(self):
        g = grupos([linha("A1", "2703", pct=110.0), linha("B2", "2704"), linha("C3", "2727", "OS", pct=130.0, doc="381", dia="2026-09-10")],
                   ["2703", "2704", "2727"], meta=[("A1", 2703.0, 172.0), ("B2", 2704.0, 90.0)])
        self.assertEqual([(m["mat"], m["saldo"]) for m in g["avioes"]], [("2704", 90.0), ("2703", 172.0)])
        self.assertEqual([m["atencao"] for m in g["avioes"]], [True, False])
        self.assertEqual([(m["sn"], m["condicao"], m["dias"]) for m in g["fora"]], [("C3", "OS", 116)])
        self.assertEqual([m["mat"] for m in g["sem_motor"]], ["2727"])

    def test_motor_novo_entra_e_o_antigo_sai(self):
        registro = {"motores_trocados": [{"aeronave": "2733", "sn_antigo": "V1", "sn_novo": "N2", "texto": "Revisado", "data": "2027-01-01", "origem": "PAMA-SP"}]}
        g = grupos([linha("V1", "2733", pct=86.0), linha("N2", "2742", "OS", tso=0.0, pct=None)], ["2733"], meta=[("V1", 2733.0, 172.0)], registro=registro)
        self.assertEqual([(m["mat"], m["sn"], m["saldo"], m["pct"]) for m in g["avioes"]], [("2733", "N2", None, None)])
        antigo, = g["fora"]
        self.assertEqual((antigo["sn"], antigo["condicao"], "Saiu do 2733" in antigo["nota"]), ("V1", "FORA", True))

    def test_rac_sem_motor_tira_do_aviao(self):
        g = grupos([linha("A1", "2719")], ["2719"], meta=[("A1", 2719.0, 126.0)], rac=["2719"])
        self.assertEqual((g["avioes"], g["sem_motor"][0]["motivo"]), ([], "falta motor, segundo a RAC"))
        self.assertIn("RAC diz que falta motor", g["fora"][0]["nota"])

    def test_nenhum_motor_some_nem_repete(self):
        linhas = [linha("A1", "2703"), linha("B2", "2704", "REPARA"), linha("C3", "2708", "RECOLH"), linha("D4", "9999")]
        g = grupos(linhas, ["2703", "2704"])
        self.assertEqual(sorted(m["sn"] for m in g["avioes"] + g["fora"]), ["A1", "B2", "C3", "D4"])

    def test_sem_dados(self):
        self.assertIsNone(separar({"motores_situacao": pd.DataFrame()}, None, HOJE))


if __name__ == "__main__":
    unittest.main()
