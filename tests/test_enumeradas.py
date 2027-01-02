"""Emergências numeradas na ficha: a diária diz quantas são, a planilha diz
quais, de quem e como estão, e a da VEE ONE traz os movimentos por data."""

from datetime import date
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "03_Dashboard")]

from coordenadoria.data import enumeradas as n  # noqa: E402

HOJE = date(2027, 1, 4)


def emg(numero, tipo="AIFP", provedor="VEE ONE", baixa="", **extra):
    return {"numero": numero, "pn": f"PN{numero}", "item": f"PECA {numero}", "aeronave": "2721", "tipo": tipo, "provedor": provedor,
            "abertura": date(2026, 12, 4), "prazo": date(2026, 12, 11), "dpe": None, "siloms_aberta": True, "baixa": baixa,
            "situacao": "Providência tomada", "coord": "", "empresa": ""} | extra


def lista(ocorrencia, emergencias, rac=(), **extra):
    return n.enumerar("2721", ocorrencia, emergencias, list(rac), lambda e: e, HOJE, **extra)


class QuantidadeTest(unittest.TestCase):
    def test_le_o_que_a_diaria_escreve(self):
        for texto, esperado in (("Agd atendimento de 07 AIFP", [(7, "AIFP")]), ("SEM MOTOR - 12 AIFP E 30 IPLR", [(12, "AIFP"), (30, "IPLR")]),
                                ("Realizando inspeções ID5-15-06 - AIFP de hélice", []), ("", [])):
            self.assertEqual(n.quantidade(texto), esperado, texto)


class ContaTest(unittest.TestCase):
    def conta(self, *args, **extra):
        c = lista(*args, **extra)["conta"]
        return c["diz"], c["abertas"], c["baixas"], c["resultado"]

    def test_baixa_ainda_aberta_no_siloms_entra_na_conta_da_diaria(self):
        es = [emg("1"), emg("2", baixa="2026-12-18 00:00:00")]
        self.assertEqual(self.conta("Agd 02 AIFP", es), ("2 AIFP", 1, 1, "bate com a diária"))

    def test_diz_quantas_faltam_ou_sobram(self):
        self.assertEqual(self.conta("03 AIFP", [emg("1")])[3], "falta achar 2")
        self.assertEqual(self.conta("01 AIFP", [emg("1"), emg("2")])[3], "1 a mais que a diária")

    def test_soma_aifp_e_iplr_e_avisa_o_tipo_trocado(self):
        r = lista("02 IPLR", [emg("1", "IPLR"), emg("2", "AIFP")])["conta"]
        self.assertEqual((r["resultado"], r["detalhe"]), ("bate com a diária", "Na planilha são 1 AIFP e 1 IPLR."))

    def test_falta_que_pode_estar_nas_ance(self):
        r = lista("02 IPLR", [emg("1", "IPLR"), emg("2", "ANCE")])["conta"]
        self.assertEqual((r["resultado"], r["detalhe"]), ("falta achar 1", "Pode ser a ANCE aberta, listada abaixo."))

    def test_diaria_sem_quantidade(self):
        self.assertEqual(self.conta("Realizando HSI do motor", [emg("1")]), ("", 1, 0, "a diária não diz quantas"))
        self.assertEqual(self.conta("", [])[3], "")

    def test_disponivel_nao_cobra_quantidade_da_diaria(self):
        self.assertEqual(self.conta("", [emg("1")], voando=True)[3], "")

    def test_concluida_no_siloms_e_de_outro_aviao_ficam_fora(self):
        es = [emg("1", siloms_aberta=False, baixa="2026-12-18"), emg("2", aeronave="2709")]
        self.assertEqual(self.conta("", es)[1:3], (0, 0))


class ListaTest(unittest.TestCase):
    def test_numera_vee_one_primeiro_e_baixa_depois_das_abertas(self):
        r = lista("04 AIFP", [emg("1", provedor="PAMA-SP"), emg("2", baixa="2026-12-18"), emg("3"), emg("4", provedor="PAMA-LS")])
        self.assertEqual([(i["n"], i["emgs"][0]["numero"], i["dono"], i["baixa"]) for i in r["itens"]],
                         [(1, "3", "VEE ONE", False), (2, "2", "VEE ONE", True), (3, "1", "FAB", False), (4, "4", "FAB", False)])

    def test_ance_fica_em_outras(self):
        r = lista("", [emg("1", "ANCE")])
        self.assertEqual((r["itens"], [i["emgs"][0]["numero"] for i in r["outras"]]), ([], ["1"]))

    def test_rac_so_confere(self):
        """Diz se a RAC também lista a peça e mostra à parte o que só a RAC tem."""
        es = [emg("1"), emg("2")]
        rac = [{"item": "A", "qtd": 1, "emgs": [es[0]]}, {"item": "B", "qtd": 2, "emgs": []}, {"item": "C", "qtd": 0, "emgs": [es[1]]}]
        r = lista("02 AIFP", es, rac)
        self.assertEqual([i["naRac"] for i in r["itens"]], [True, False])
        self.assertEqual([i["item"] for i in r["soRac"]], ["B"])


CAB = ["EMERGÊNCIA", "PN", "MATR", "PRAZO DE ENTREGA", "DPE VEE ONE", "OBSERVAÇÃO COORDENADORIA / FISCAL", "OBSERVAÇÃO VEE ONE", "Provedor"]


def planilha(*blocos):
    linhas = []
    for dia, *registros in blocos:
        linhas += [[dia], CAB] + [[num, "P1", 2721.0, None, dpe, "", texto, "VEE ONE"] for num, dpe, texto in registros]
    return pd.DataFrame(linhas, columns=range(len(CAB)))


class MovimentosTest(unittest.TestCase):
    def historico(self, *blocos):
        return n.ler_atualizacoes(planilha(*blocos))

    def movimentos(self, historico, **extra):
        return [(m["data"], m["quem"], m["texto"]) for m in n.movimentos(emg("1", **extra), historico)]

    def test_le_cada_atualizacao_com_a_data_do_bloco(self):
        h = self.historico(("09/12/2026", ("1", pd.Timestamp(2026, 12, 15), "Enviado")), ("10/12/2026", ("2", None, "")))
        self.assertEqual(h, {"1": [(date(2026, 12, 9), "15/12/2026", "Enviado")], "2": [(date(2026, 12, 10), "", "")]})

    def test_mudanca_de_dpe_e_so_o_texto_novo(self):
        h = self.historico(("09/12/2026", ("1", pd.Timestamp(2026, 12, 15), "Peça na oficina")),
                           ("10/12/2026", ("1", pd.Timestamp(2026, 12, 15), "Peça na oficina")),
                           ("17/12/2026", ("1", pd.Timestamp(2026, 12, 17), "Peça na oficina - Enviada na AWB 127")))
        self.assertEqual(self.movimentos(h), [
            ("17/12/2026", "VEE ONE", "DPE passou de 15/12/2026 para 17/12/2026"), ("17/12/2026", "VEE ONE", "Enviada na AWB 127"),
            ("09/12/2026", "VEE ONE", "DPE informada: 15/12/2026"), ("09/12/2026", "VEE ONE", "Peça na oficina"),
            ("04/12/2026", "SILOMS", "Emergência aberta")])

    def test_texto_corrigido_no_meio_mostra_a_partir_da_mudanca(self):
        antes = "Serial 3614 enviado para a oficina no dia 03/12 - Material sendo enviado - DPE 16/12/2026"
        depois = antes.replace("DPE 16", "DPE 17")
        h = self.historico(("15/12/2026", ("1", None, antes)), ("17/12/2026", ("1", None, depois)))
        self.assertEqual(self.movimentos(h)[0], ("17/12/2026", "VEE ONE", "DPE 17/12/2026"))

    def test_notas_da_coordenadoria_separadas_pela_assinatura(self):
        nota = "Recibo não consta. Godoy 07/12/26. Em 29/12/26 a VEE ONE informou pane. Wallace 30/12/26."
        self.assertEqual(self.movimentos({}, coord=nota), [
            ("30/12/2026", "Wallace", "Em 29/12/26 a VEE ONE informou pane."), ("07/12/2026", "Godoy", "Recibo não consta."),
            ("04/12/2026", "SILOMS", "Emergência aberta")])

    def test_nota_sem_assinatura_e_texto_sem_data_nao_somem(self):
        m = self.movimentos({}, coord="Item em cotação", empresa="AWB 127")
        self.assertEqual(m[:2], [("", "VEE ONE", "AWB 127"), ("", "Coordenadoria", "Item em cotação")])

    def test_baixa_aparece_no_dia_dela(self):
        self.assertEqual(self.movimentos({}, baixa="2026-12-18 00:00:00")[0], ("18/12/2026", "Planilha", "Baixa na planilha"))

    def test_comentario_que_a_planilha_atual_perdeu_volta_do_historico(self):
        h = self.historico(("17/12/2026", ("1", None, "Enviada na AWB 127")))
        recuperada, igual = n.completar([emg("1"), emg("2", empresa="X")], h)
        self.assertEqual((recuperada["empresa"], recuperada["empresaDe"], igual.get("empresaDe")), ("Enviada na AWB 127", "17/12/2026", None))

    def test_ultima_dpe_que_a_planilha_atual_perdeu(self):
        h = self.historico(("09/12/2026", ("1", pd.Timestamp(2026, 12, 17), "")), ("10/12/2026", ("1", None, "")))
        sem, com = n.completar([emg("1"), emg("1", dpe=date(2026, 12, 20))], h)
        self.assertEqual((sem["dpeAntes"], com.get("dpeAntes")), ("17/12/2026", None))

    def test_dpe_escrita_como_texto(self):
        h = self.historico(("07/12/2026", ("1", "11/30/26", "")), ("09/12/2026", ("1", "15/12/2026 ( 02 ea)", "")))
        self.assertEqual([d for _, d, _ in h["1"]], ["30/11/2026", "15/12/2026 ( 02 ea)"])


if __name__ == "__main__":
    unittest.main()
