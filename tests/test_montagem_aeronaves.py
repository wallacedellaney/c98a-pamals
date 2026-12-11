"""Montagem de aeronaves (RAC) — percentual, dívida da VEE ONE e orçamento.

Ver Coordenadoria/00_Instrucoes/montagem_aeronaves.md."""

from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "Coordenadoria" / "03_Dashboard"))
sys.path.insert(0, str(RAIZ))

from coordenadoria.secoes import montagem  # noqa: E402


def _pend(linhas):
    return pd.DataFrame(linhas, columns=["matricula", "unidade", "pn", "nomenclatura", "quantidade_faltante"])


class MontagemTest(unittest.TestCase):
    def setUp(self):
        self.config = {"aeronaves": [
            {"matricula": "2728", "prioridade": 1, "contrato": "Dentro do contrato", "objetivo": "x",
             "orcamentos": [{"numero": "06/26", "itens": [
                 {"pn": "HOSE-1", "qtd": 2, "valor_total_brl": 100.0},
                 {"pn": "CAP-1", "qtd": 4, "valor_total_brl": 400.0},
             ]}]},
            {"matricula": "2730", "prioridade": 2, "contrato": "Fora do contrato", "objetivo": "y", "orcamentos": []},
        ]}
        self.pendencias = _pend([
            (2728, "U", "HOSE-1", "HOSE", 2),
            (2728, "U", "CAP-1", "CAP", 4),
            (2728, "U", "BOLT-1", "BOLT", 9),
            (2728, "U", "ENGINE", "ENGINE", 1),
            (2730, "U", "HOSE-1", "HOSE", 3),
        ])
        hist = []
        for data, pns in (("2026-07-06", ["HOSE-1", "OLD-1", "OLD-2"]),
                          ("2026-08-01", ["HOSE-1", "OLD-1", "CAP-1"]),
                          ("2026-12-11", ["HOSE-1", "CAP-1", "BOLT-1", "ENGINE"])):
            for pn in pns:
                hist.append({"data": data, "matricula": "2728", "unidade": "U", "pn": pn,
                             "nomenclatura": pn, "quantidade_faltante": 1})
        self.historico = pd.DataFrame(hist)
        self.dados = {
            "categorias": pd.DataFrame({"pn": ["HOSE-1", "CAP-1", "BOLT-1", "ENGINE", "OLD-1", "OLD-2"],
                                        "categoria": ["C", "C", "C", "R", "C", "C"]}),
            "siloms": pd.DataFrame({"matricula": ["2728"], "pn": ["CAP-1"], "emergencia": ["304260000001"],
                                    "categoria": ["C"], "valor_unit_usd": [10.0],
                                    "situacao_emergencia": ["Aguardando solução"]}),
            "devolucoes": pd.DataFrame({
                "part_number": ["HOSE-1", "HOSE-1", "BOLT-1", "CAP-1"],
                "categoria": ["C", "C", "C", "C"],
                "status": ["Pendente", "Pendente", "OK", "Pendente"],
                "quantidade": [1, 1, 9, 0],
                "numero_ordem": [1, 2, 3, 4],
            }),
        }

    def _calcular(self):
        return montagem.calcular_programa(self.config, self.pendencias, self.historico, self.dados)

    def test_percentual_usa_todos_os_consumiveis_que_ja_faltaram(self):
        r = self._calcular()["2728"]
        # Já faltaram: HOSE-1, OLD-1, OLD-2, CAP-1, BOLT-1 (ENGINE é reparável, fora).
        self.assertEqual(r["identificados"], 5)
        self.assertEqual(r["faltam"], 3)
        self.assertEqual(r["supridos_n"], 2)
        self.assertAlmostEqual(r["pct"], 40.0)
        self.assertEqual(len(r["nao_consumiveis"]), 1)

    def test_divida_vee_vai_primeiro_para_a_prioridade_e_nao_duplica(self):
        prog = self._calcular()
        hose_2728 = prog["2728"]["consumiveis"].set_index("pn").loc["HOSE-1"]
        hose_2730 = prog["2730"]["consumiveis"].set_index("pn").loc["HOSE-1"]
        self.assertEqual(hose_2728["vee_deve"], 2)
        self.assertEqual(hose_2730["vee_deve"], 0)  # a dívida (2) já foi toda para o 2728
        self.assertIn("já deve", hose_2728["alerta"])  # está no orçamento e a VEE ONE deve

    def test_fontes_somam_as_unidades_faltantes(self):
        r = self._calcular()["2728"]
        u = r["unidades"]
        self.assertEqual(u[montagem.FONTE_VEE], 2)   # HOSE-1
        self.assertEqual(u[montagem.FONTE_ORC], 4)   # CAP-1 (o HOSE-1 já está coberto pela dívida)
        self.assertEqual(u[montagem.FONTE_SEM], 9)   # BOLT-1 (devolução já OK, não conta)
        self.assertEqual(sum(u.values()), r["unidades_faltam"])
        self.assertAlmostEqual(r["estimativa_usd"], 40.0)  # só CAP-1 tem preço

    def test_sem_configuracao_nao_quebra(self):
        self.assertEqual(montagem.calcular_programa(None, self.pendencias, self.historico, self.dados), {})
        self.assertEqual(montagem.calcular_programa({"aeronaves": []}, self.pendencias, None, {}), {})


if __name__ == "__main__":
    unittest.main()
