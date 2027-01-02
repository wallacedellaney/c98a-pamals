"""Leitura da DPE na virada do ano e cruzamento da página "O que não bate"."""

from datetime import date
import json
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests"), str(RAIZ / "Coordenadoria" / "05_Scripts" / "python"),
                str(RAIZ / "Coordenadoria" / "03_Dashboard")]

import extrair_disponibilidade_diaria as extrator  # noqa: E402
from coordenadoria.data import cruzamento as c, nao_bate  # noqa: E402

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
        self.assertNotIn("contagem", r)  # a que já tem baixa segue aberta no SILOMS, e a diária a conta
        r = self.regras({"2721": aviao("IS", dpe, "Agd 01 AIFP")}, [emg("2721", dpe=dpe), emg("2721", numero="22", baixa="2026-12-18")])
        self.assertEqual(r["contagem"], "A diária diz 1 AIFP; a planilha tem 2: 1 em aberto e 1 já com baixa.")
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


class TelaTest(unittest.TestCase):
    """As diferenças juntas por avião, com quem acerta cada uma."""

    def tela(self, avioes, linhas=(), rac=None, diagonal=None):
        from test_painel_frota import diaria
        dados = {"disp_aeronaves": diaria(*avioes), "disp_relatorios": pd.DataFrame([{"data_referencia": pd.Timestamp(2027, 1, 4)}]), "rac_pendencias": rac}
        p = nao_bate.montar(dados, pd.DataFrame(list(linhas), columns=range(23)), date(2027, 1, 4), diagonal)
        json.dumps(p, allow_nan=False)
        return p, {a["mat"]: a for b in p["bases"] for a in b["avioes"]}

    def linha(self, numero, mat, provedor="VEE ONE", baixa=None, tipo="AIFP"):
        l = [None] * 23
        l[0], l[2], l[3], l[4], l[6], l[7], l[8], l[15], l[22] = "BABR", numero, "A1", "FUEL PUMP", mat, "Providência tomada", tipo, baixa, provedor
        return l

    def test_mesma_peca_vira_um_aviso_so(self):
        rac = pd.DataFrame([{"matricula": "2721", "pn": "A1", "nomenclatura": "FUEL PUMP", "quantidade_faltante": 1}])
        p, a = self.tela([("2721", "6º ETA", "IS", "Agd 01 AIFP", date(2027, 1, 15))], [self.linha("329260019451", "2721", baixa="17/12/2026")], rac)
        i, = a["2721"]["itens"]
        self.assertEqual((i["titulo"], i["fato"], i["lista"][0]["onde"]),
                         ("Já tem baixa na planilha", "1 peça com baixa na planilha de emergências segue aberta no SILOMS e continua na RAC.", "SILOMS e RAC"))
        self.assertEqual((a["2721"]["naoFecha"], p["quem"]), (False, [("SILOMS e RAC", 1)]))

    def test_quem_acerta(self):
        _, a = self.tela([("2733", "1º ETA", "IN", "", None), ("2739", "1º ETA", "II", "", date(2027, 1, 15)), ("2743", "5º ETA", "DI", "", None)],
                         [self.linha("111111111", "2739", "PAMA-SP"), self.linha("222222222", "2743")])
        self.assertEqual([(m, x["itens"][0]["regra"], x["itens"][0]["quem"], x["naoFecha"]) for m, x in sorted(a.items())],
                         [("2733", "sem-dpe", ["1º ETA"], False), ("2739", "peca-sem-data", ["PAMA-SP"], True), ("2743", "voando-com-aifp", ["5º ETA"], True)])

    def test_dpe_que_espera_a_peca_e_de_quem_entrega(self):
        quem, acao = nao_bate._quem("sem-dpe", "2º ETA", {"condicao": "05 DIAS após chegada do item"}, [{"provedor": "PAMA-SP", "dpe": None}])
        self.assertEqual((quem, acao), (["PAMA-SP"], "informar quando a peça chega"))
        self.assertEqual(nao_bate._quem("sem-dpe", "2º ETA", {"condicao": "A ser definido"}, [])[0], ["2º ETA"])

    def test_inspecao_que_era_para_ter_comecado(self):
        atrasada = {"mat": "2722", "quando": "01/01 a 07/03", "titulo": "Inspeção 4400 FH", "confirmada": True}
        voando = [("2722", "2º ETA", "DI", "", None)]
        self.assertEqual(self.tela(voando, diagonal={"atrasadas": [atrasada]})[1]["2722"]["itens"][0]["quem"], ["2º ETA"])
        self.assertEqual(self.tela(voando, diagonal={"atrasadas": [atrasada | {"confirmada": False}]})[1]["2722"]["itens"], [])


if __name__ == "__main__":
    unittest.main()
