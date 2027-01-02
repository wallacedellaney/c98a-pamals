"""Hélices: cópia da planilha, vencimento com extensão, quem espera e o que ficou para trás."""

from datetime import date, datetime
import json
from pathlib import Path
import sys
import unittest

import openpyxl
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests"), str(RAIZ / "Coordenadoria" / "03_Dashboard"), str(RAIZ / "Coordenadoria" / "05_Scripts" / "python")]

import extrair_helices as extrator  # noqa: E402
from coordenadoria.data import helices  # noqa: E402
from test_painel_frota import diaria, emg  # noqa: E402

HOJE = date(2027, 1, 2)
CABECALHO = ["Prioridade", "PN", "SN", "MATRÍCULA", "DATAVENC", "EXTENSÃO EM MESES", "DATA PREVISTA PARA USO", "Tipo", "Nº Emerg.", "Observação"]


def demanda(mat="", sn="", venc="Anv sem hélice", ext="", emergencia="", prioridade="", obs=""):
    return {"prioridade": prioridade, "pn": "P7036368-01", "sn": sn, "matricula": mat, "vencimento": venc, "extensao": ext, "tipo": "", "emergencia": emergencia, "observacao": obs}


def tmot(mat, sn, venc, nome="PROPELLERASSEMBLY"):
    return {"matricula": mat, "pn": "P7036368-01", "sn": sn, "nomenclatura": nome, "inspecao": "REV.GERAL", "data_vencimento": pd.Timestamp(venc)}


def helice(numero, mat, tipo="AIFP", situacao="Providência tomada", nome="PROPELLER ASSEMBLY"):
    linha = emg(numero=numero, mat=mat, tipo=tipo, item=nome, provedor="PAMA-LS")
    linha[7] = situacao
    return linha


def tela(demandas=(), linhas=(), prazos=(), avioes=("2704", "2729", "2730"), anual=(), anotadas=()):
    dados = {"disp_aeronaves": diaria(*[(m, "2º ETA", "DI" if m == "2704" else "IS", "", None) for m in avioes], dia=HOJE), "venc_tmot": pd.DataFrame(list(prazos))}
    copia = {"copiada_em": "2027-01-02", "alterada_em": "2026-12-04", "demandas": list(demandas), "demanda_anual": list(anual)}
    p = helices.montar(dados, copia, pd.DataFrame(list(linhas), columns=range(23)), {"helices": list(anotadas)}, HOJE)
    json.dumps(p, allow_nan=False)
    return p


class CopiaTest(unittest.TestCase):
    def aba(self, *linhas, cabecalho=CABECALHO):
        ws = openpyxl.Workbook().active
        for linha in (cabecalho, *linhas):
            ws.append(linha)
        return ws

    def test_le_pelo_nome_da_coluna(self):
        l, = extrator.ler_demandas(self.aba([3.0, "P1", 120677.0, 2704.0, datetime(2026, 9, 28), 3.0, None, "TBO", None, None], [None] * 10))
        self.assertEqual((l["prioridade"], l["sn"], l["matricula"], l["vencimento"], l["extensao"], l["emergencia"]), ("3", "120677", "2704", "2026-09-28", "3", ""))

    def test_planilha_diferente_nao_troca_a_copia(self):
        with self.assertRaises(ValueError):
            extrator.ler_demandas(self.aba(cabecalho=CABECALHO[:-1]))

    def test_demanda_sem_o_total(self):
        ws = self.aba(["Vencimentos", 6.0, 2.0, 4.0, "obs"], ["Total", 12, 4, 8, None], cabecalho=[None, "Demanda anual", "Atendido", "Restante", "Obs"])
        self.assertEqual(extrator.ler_demanda_anual(ws), [{"nome": "Vencimentos", "previstas": 6, "atendidas": 2, "obs": "obs"}])


class TelaTest(unittest.TestCase):
    def test_limite_soma_a_extensao_da_mesma_helice(self):
        prazos = [tmot("2704", "120677", "2026-09-28", "PROPELLERDEIC"), tmot("2704", "99", "2026-09-28", "GOVERNORPROPELLER")]
        v, = tela([demanda("2704", "120677", "2026-09-28", "3", prioridade="3")], prazos=prazos)["vencem"]
        self.assertEqual((v["venc"], v["limite"], v["dias"], v["prioridade"], v["voando"]), ("28/09/2026", "28/12/2026", -5, "3", True))
        v, = tela([demanda("2704", "120677", "2026-09-28", "3")], prazos=[tmot("2704", "120677", "2032-09-28")])["vencem"]
        self.assertEqual((v["extensao"], v["limite"]), (0, "28/09/2032"))  # o prazo mudou: a extensão antiga não vale

    def test_prorrogacao_possivel_e_helice_trocada(self):
        cabe = {"aeronave": "2704", "sn": "120677", "prorroga_ate": "2027-03", "origem": "quadro", "data": "2026-12-31"}
        prazos = [tmot("2704", "120677", "2026-09-28")]
        v, = tela(prazos=prazos, anotadas=[cabe])["vencem"]
        self.assertEqual((v["prorroga"], v["notaDe"], v["dias"] < 0), ("03/2027", "quadro, 31/12/2026", True))
        p = tela(prazos=prazos, anotadas=[{"aeronave": "2704", "sn": "120677", "trocada": True, "texto": "Trocada.", "origem": "diária"}])
        self.assertEqual((p["vencem"], p["trocadas"][0]["trocada"], p["semPrazo"][0]["mat"]), ([], "Trocada.", "2729"))
        p = tela(prazos=[tmot("2704", "999", "2030-01-01")], anotadas=[cabe | {"trocada": True}])  # o TMOT já traz outra hélice
        self.assertEqual((len(p["vencem"]), p["vencem"][0]["prorroga"], p["trocadas"]), (1, "", []))

    def test_somar_meses(self):
        self.assertEqual(helices.somar_meses(date(2026, 11, 30), 3), date(2027, 2, 28))
        self.assertEqual(helices.somar_meses(date(2026, 9, 28), 3), date(2026, 12, 28))

    def test_quem_espera_e_a_ordem(self):
        p = tela([demanda("2729", prioridade="1"), demanda("2730", prioridade="*", obs="ANV sem previsão de montagem")],
                 [helice("111111111", "2730"), helice("222222222", "2729"), helice("333333333", "2704", "ANCE")])
        self.assertEqual([(a["mat"], a["longa"], a["prioridade"]) for a in p["esperam"]], [("2729", False, "1"), ("2730", True, "")])
        self.assertEqual((p["naoPara"], [a["mat"] for a in p["semPrazo"]]), ([{"mat": "2704", "numero": "333333333"}], ["2704"]))

    def test_o_que_a_planilha_de_helices_nao_atualizou(self):
        linhas = [helice("111111111", "2732", situacao="Emg concluída"), helice("222222222", "2729"), helice("333333333", "2733"), helice("444444444", "2709", situacao="Emg concluída")]
        p = tela([demanda("2729", emergencia="111111111"), demanda(emergencia="333333333"), demanda(emergencia="444444444"), demanda("2704", "77", "2026-10-01")], linhas)
        self.assertEqual(p["diferencas"], [
            "Na linha do 2729, a emergência 111111111 é do 2732 e já foi concluída. A que está aberta é a 222222222.",
            "A emergência 333333333 está sem avião na planilha; é do 2733 e segue aberta.",
            "A emergência 444444444 é do 2709 e já foi concluída.",
            "A hélice 77, do 2704, não aparece mais no TMOT: pode ter sido trocada."])

    def test_sem_a_copia_a_tela_continua(self):
        dados = {"disp_aeronaves": diaria(("2704", "2º ETA", "DI", "", None), dia=HOJE), "venc_tmot": pd.DataFrame([tmot("2704", "1", "2027-05-01")])}
        p = helices.montar(dados, {}, pd.DataFrame(columns=range(23)), {}, HOJE)
        self.assertEqual((len(p["vencem"]), p["demanda"], p["copia"]), (1, [], ""))


if __name__ == "__main__":
    unittest.main()
