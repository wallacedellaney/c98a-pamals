"""Montagem de aeronaves (RAC) — percentual, lista de PNs, "o que já tem".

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
                 {"pn": "ENGINE", "qtd": 1, "valor_total_brl": 1000.0},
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
        for data, pns in (("2026-07-06", ["HOSE-1", "OLD-1", "OLD-R"]),
                          ("2026-08-01", ["HOSE-1", "OLD-1", "CAP-1"]),
                          ("2026-12-11", ["HOSE-1", "CAP-1", "BOLT-1", "ENGINE"])):
            for pn in pns:
                hist.append({"data": data, "matricula": "2728", "unidade": "U", "pn": pn,
                             "nomenclatura": pn, "quantidade_faltante": 1})
        self.historico = pd.DataFrame(hist)
        self.dados = {
            "categorias": pd.DataFrame({"pn": ["HOSE-1", "CAP-1", "BOLT-1", "ENGINE", "OLD-1", "OLD-R"],
                                        "categoria": ["C", "C", "C", "R", "C", "R"]}),
            "siloms": pd.DataFrame({"matricula": ["2728"], "pn": ["CAP-1"], "emergencia": ["304260000001"],
                                    "categoria": ["C"], "valor_unit_usd": [10.0],
                                    "situacao_emergencia": ["Aguardando solução"]}),
            "devolucoes": pd.DataFrame({
                "part_number": ["HOSE-1", "HOSE-1", "BOLT-1", "CAP-1", "ENGINE"],
                "categoria": ["C", "C", "C", "C", "R"],
                "status": ["Pendente", "Pendente", "OK", "Pendente", "Pendente"],
                "quantidade": [1, 1, 9, 0, 1],
                "numero_ordem": [1, 2, 3, 4, 5],
            }),
            "estoque": pd.DataFrame({
                "pn": ["BOLT-1", "BOLT-1", "ENGINE", "OUTRO"],
                "unidade": ["CLA", "BAMN", "PAMA SP", "BABE"],
                "setor": ["TSAU", "TSAU2", "TSAM", "TSAU"],  # TSAU2 não conta como disponível
                "tipo_saldo": ["Utilizável", "Utilizável", "Reparável", "Utilizável"],
                "quantidade": [5, 12, 3, 1],
            }),
            "estoque_meta": {"obtido_em": "18/11/2026 15:14:17"},
        }

    def _calcular(self):
        return montagem.calcular_programa(self.config, self.pendencias, self.historico, self.dados)

    def test_percentual_e_lista_incluem_reparaveis(self):
        r = self._calcular()["2728"]
        # Já faltaram: HOSE-1, OLD-1, OLD-R, CAP-1, BOLT-1, ENGINE (reparável entra).
        self.assertEqual(r["identificados"], 6)
        self.assertEqual(r["faltam"], 4)
        self.assertEqual(r["supridos_n"], 2)
        self.assertAlmostEqual(r["pct"], 100 * 2 / 6)
        self.assertIn("ENGINE", set(r["itens"]["pn"]))
        self.assertEqual((r["consumiveis_faltam"], r["reparaveis_faltam"]), (3, 1))

    def test_divida_vee_so_consumivel_e_pela_prioridade(self):
        prog = self._calcular()
        it28 = prog["2728"]["itens"].set_index("pn")
        it30 = prog["2730"]["itens"].set_index("pn")
        self.assertEqual(it28.loc["HOSE-1", "vee_deve"], 2)
        self.assertEqual(it30.loc["HOSE-1", "vee_deve"], 0)   # a dívida (2) já foi toda para o 2728
        self.assertEqual(it28.loc["ENGINE", "vee_deve"], 0)   # reparável fora da cobrança
        self.assertEqual(it28.loc["BOLT-1", "vee_deve"], 0)   # devolução já OK
        self.assertIn("já deve", it28.loc["HOSE-1", "alerta"])

    def test_o_que_ja_tem_so_registra(self):
        it = self._calcular()["2728"]["itens"].set_index("pn")
        self.assertEqual(it.loc["HOSE-1", "o_que_tem"], "Orçamento 06/26 solicitado (2 un.) · VEE ONE deve 2 un.")
        self.assertTrue(it.loc["ENGINE", "o_que_tem"].startswith("Orçamento 06/26 solicitado (1 un.)"))
        self.assertEqual(it.loc["CAP-1", "o_que_tem"], "Orçamento 06/26 solicitado (4 un.)")
        sem_estoque = dict(self.dados, estoque=pd.DataFrame(), estoque_meta={})
        it2 = montagem.calcular_programa(self.config, self.pendencias, self.historico, sem_estoque)["2728"]["itens"].set_index("pn")
        self.assertEqual(it2.loc["BOLT-1", "o_que_tem"], montagem.SEM_REGISTRO)
        r = self._calcular()["2728"]
        self.assertEqual((r["pns_orcamento"], r["pns_vee"], r["un_vee"]), (3, 1, 2))

    def test_estoque_siloms_com_data(self):
        r = self._calcular()["2728"]
        it = r["itens"].set_index("pn")
        self.assertEqual(r["data_estoque"], "18/11/2026")
        self.assertEqual(it.loc["BOLT-1", "o_que_tem"],
                         "Disponível no TSAU: CLA 5 · A confirmar (outros setores): BAMN TSAU2 12")
        self.assertNotIn("TSAM", it.loc["ENGINE", "o_que_tem"])   # TSAM não está disponível
        self.assertEqual(it.loc["ENGINE", "estoque_rep"], 3)       # mas fica contado para a ficha
        self.assertEqual(r["pns_estoque"], 1)

    def test_linha_do_tempo_mensal(self):
        r = self._calcular()["2728"]
        tempo = montagem.linha_do_tempo_mensal(r["serie"])
        self.assertEqual(list(tempo["mes"]), ["jul/26", "ago/26", "dez/26"])
        self.assertEqual(tempo.iloc[0]["inicio"], ("06/07/2026", 3))  # ponto de partida, não conta como "entrou"
        # ago: entrou CAP-1, saiu OLD-R; dez: entraram BOLT-1 e ENGINE, saiu OLD-1
        self.assertEqual(list(tempo["entraram"]), [0, 1, 2])
        self.assertEqual(list(tempo["sairam"]), [0, 1, 1])
        self.assertEqual(list(tempo["faltando"]), [3, 3, 4])

    def test_pdf_gera(self):
        prog = self._calcular()
        pdf = montagem.gerar_pdf(prog, {"2728": "1º/5º GAV", "2730": "7º ETA"})
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_sem_configuracao_nao_quebra(self):
        self.assertEqual(montagem.calcular_programa(None, self.pendencias, self.historico, self.dados), {})
        self.assertEqual(montagem.calcular_programa({"aeronaves": []}, self.pendencias, None, {}), {})


if __name__ == "__main__":
    unittest.main()
