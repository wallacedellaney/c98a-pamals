"""Tela Disponibilidade Diária: relatório do dia, mudanças e aviões por unidade."""

from datetime import date
import json
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "03_Dashboard")]

from coordenadoria.data.diaria import montar_dia  # noqa: E402

ONTEM, DIA, HOJE = date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 6)


def aviao(dia, mat, sit, dpe=None, unidade="6º ETA", ocorrencia=None, condicao=None):
    return {"matricula": mat, "unidade": unidade, "situacao": sit, "ocorrencia": ocorrencia, "dpe_data": pd.Timestamp(dpe) if dpe else pd.NaT,
            "dpe_condicao": condicao, "data_referencia": pd.Timestamp(dia)}


def relatorio(dia, **extra):
    return {"data_referencia": pd.Timestamp(dia), "disponiveis_hoje": 11, "montadas_hoje": 17, "esforco_percentual": 96.76} | extra


class DiariaTest(unittest.TestCase):
    def dia(self, avioes, dia=DIA, anterior=ONTEM, relatorios=None):
        return montar_dia(pd.DataFrame(relatorios or [relatorio(ONTEM), relatorio(DIA, previsao_semana_disponiveis_novas="2731, 2720")]),
                          pd.DataFrame(avioes), dia, anterior, HOJE)

    def test_mudancas_em_ordem_de_importancia(self):
        d = self.dia([aviao(ONTEM, "2709", "II", "2027-01-08"), aviao(DIA, "2709", "II", "2027-01-15"),
                      aviao(ONTEM, "2720", "II"), aviao(DIA, "2720", "DI"), aviao(ONTEM, "2721", "DI"), aviao(DIA, "2721", "IS"),
                      aviao(ONTEM, "2740", "IN"), aviao(DIA, "2740", "IS"), aviao(DIA, "2742", "DI"),
                      aviao(ONTEM, "2703", "DI"), aviao(DIA, "2703", "DO")])
        self.assertEqual([(m["mat"], m["tipo"]) for m in d["mudancas"]], [
            ("2720", "voltou a ficar disponível"), ("2721", "parou"), ("2703", "mudou de situação"), ("2740", "mudou de situação"),
            ("2742", "entrou no relatório"), ("2709", "DPE passou de 08/01 para 15/01")])

    def test_dias_ate_a_dpe_contam_de_hoje_so_no_ultimo(self):
        avioes = [aviao(ONTEM, "2709", "II", "2027-01-05"), aviao(DIA, "2709", "II", "2027-01-05")]
        ultimo, antigo = self.dia(avioes), self.dia(avioes, ONTEM, None)
        self.assertEqual([(d["unidades"][0]["avioes"][0]["dpeDias"], d["unidades"][0]["avioes"][0]["dpeVencida"]) for d in (ultimo, antigo)],
                         [(-1, True), (1, False)])
        self.assertEqual((ultimo["ultimo"], antigo["ultimo"], antigo["mudancas"], antigo["anterior"]), (True, False, [], None))

    def test_unidades_na_ordem_das_bases_e_parada_longa_no_fim(self):
        d = self.dia([aviao(DIA, "2704", "DO", unidade="PAMA-LS"), aviao(DIA, "2706", "IP", unidade="PAMA-LS", condicao="A ser definido."),
                      aviao(DIA, "2726", "IS", unidade="PAMA-LS"), aviao(DIA, "2727", "DI", unidade="1º ETA")])
        self.assertEqual([u["unidade"] for u in d["unidades"]], ["1º ETA", "PAMA-LS"])
        self.assertEqual([a["mat"] for a in d["unidades"][1]["avioes"]], ["2704", "2706", "2726"])
        self.assertEqual(d["resumo"]["entramD"], ["2731", "2720"])

    def test_relatorio_antigo_sem_os_campos_novos_vira_json(self):
        d = self.dia([aviao(DIA, "2709", "DI")], relatorios=[relatorio(ONTEM), relatorio(DIA, motores_disponiveis=float("nan"))])
        self.assertIsNone(json.loads(json.dumps(d, allow_nan=False))["resumo"]["motores"])


if __name__ == "__main__":
    unittest.main()
