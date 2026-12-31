"""Leitura da DPE na virada do ano e cruzamento da página "O que não bate"."""

from datetime import date
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "05_Scripts" / "python"),
                str(RAIZ / "Coordenadoria" / "03_Dashboard")]

import extrair_disponibilidade_diaria as extrator  # noqa: E402
from coordenadoria.data import cruzamento as c  # noqa: E402

HOJE = date(2027, 1, 4)  # segunda-feira


def aviao(sit="II", dpe=None, ocorrencia="", condicao=""):
    return {"unidade": "6º ETA", "situacao": sit, "ocorrencia": ocorrencia, "dpe": dpe, "condicao": condicao}


def emg(mat, tipo="AIFP", numero="1", baixa="", dpe=None):
    return {"numero": numero, "item": "PNEU", "aeronave": mat, "tipo": tipo, "prazo": None, "dpe": dpe,
            "siloms_aberta": True, "baixa": baixa, "provedor": "VEE ONE"}


class LeituraDpeTest(unittest.TestCase):
    def test_formatos_e_virada_do_ano(self):
        dez, jan = date(2026, 12, 9), date(2027, 1, 4)
        for texto, ref, esperado in (("15/01/27.", dez, date(2027, 1, 15)), ("10/01", dez, date(2027, 1, 10)),
                                     ("18/12.", dez, date(2026, 12, 18)), ("28/12", jan, date(2026, 12, 28)),
                                     ("26/02/2027", dez, date(2027, 2, 26)), ("05 DIAS após chegada", dez, None),
                                     ("31/02", dez, None)):
            self.assertEqual(extrator._parse_dpe(texto, ref)[0], esperado, texto)


class CruzamentoTest(unittest.TestCase):
    def regras(self, frota, emergencias=(), dia=HOJE, hoje=HOJE):
        return {a["regra"]: a["fato"] for a in c.cruzar({dia: frota}, {}, list(emergencias), hoje)[1]}

    def test_dpe(self):
        self.assertIn("dpe-hoje", self.regras({"2709": aviao(dpe=HOJE)}))
        self.assertIn("dpe-vencida", self.regras({"2709": aviao(dpe=date(2026, 12, 30))}))
        self.assertEqual(self.regras({"2709": aviao(dpe=date(2027, 1, 20))}), {})

    def test_pecas_e_contagem(self):
        dpe = date(2027, 1, 15)
        self.assertIn("peca-depois", self.regras({"2709": aviao(dpe=dpe)}, [emg("2709", dpe=date(2027, 1, 20))]))
        self.assertIn("peca-sem-data", self.regras({"2709": aviao(dpe=dpe)}, [emg("2709")]))
        r = self.regras({"2721": aviao("IS", dpe, "Agd 02 AIFP")},
                        [emg("2721", dpe=dpe), emg("2721", numero="22", baixa="2026-12-18")])
        self.assertIn("22", r["contagem"])
        self.assertIn("voando-com-aifp", self.regras({"2743": aviao("DI")}, [emg("2743")]))

    def test_fim_de_semana_nao_cobra_diaria(self):
        frota, sexta = {"2709": aviao("DI")}, date(2027, 1, 8)
        self.assertEqual(self.regras(frota, dia=sexta, hoje=date(2027, 1, 10)), {})
        self.assertIn("diaria-velha", self.regras(frota, dia=sexta, hoje=date(2027, 1, 11)))

    def test_tabela_lida_do_excel(self):
        linha = ["329", "BABR", 329260019448.0, "PN", "PNEU", "C", 2721.0, "Providência tom", "AIFP", None, None, 1, "EA",
                 "10/12/2026", float("nan"), None, None, None, None, None, None, None, "PAMA-SP"]
        e = c.ler_emergencias(pd.DataFrame([linha, [None] * 23]))
        self.assertEqual([(x["numero"], x["aeronave"], x["prazo"], x["provedor"]) for x in e],
                         [("329260019448", "2721", date(2026, 12, 10), "PAMA-SP")])


if __name__ == "__main__":
    unittest.main()
