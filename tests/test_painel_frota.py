"""Painel da frota por base (Dashboard da Coordenadoria): a diária manda, a
diagonal completa o que vem depois e cada avião recebe tudo num lugar só."""

from datetime import date
import json
from pathlib import Path
import sys
import unittest

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "03_Dashboard"),
                str(RAIZ / "Coordenadoria" / "05_Scripts" / "python")]

from coordenadoria.data import cruzamento, faltas, frota as f  # noqa: E402
from diagonal_parse import eh_programado  # noqa: E402

HOJE = date(2027, 1, 4)


def diaria(*avioes, dia=HOJE):
    return pd.DataFrame([{
        "matricula": m, "unidade": u, "situacao": s, "ocorrencia": o, "dpe_data": dpe, "dpe_condicao": None,
        "dpe_texto_original": None, "data_referencia": pd.Timestamp(dia)} for m, u, s, o, dpe in avioes])


def diagonal(*eventos):
    return pd.DataFrame([{
        "operador": op, "aeronave": m, "periodo_inicio": pd.Timestamp(i), "periodo_fim": pd.Timestamp(fim),
        "motivo": mot, "confianca": conf} for op, m, i, fim, mot, conf in eventos],
        columns=["operador", "aeronave", "periodo_inicio", "periodo_fim", "motivo", "confianca"])


def emg(numero="329260019486", mat="2709", tipo="AIFP", dpe=None, nota="", empresa="", provedor="VEE ONE", item="TRANSMITTER"):
    linha = [None] * 23
    linha[0], linha[2], linha[4], linha[6], linha[7], linha[8] = "BABR", numero, item, mat, "Providência tomada", tipo
    linha[13], linha[14], linha[20], linha[21], linha[22] = pd.Timestamp(2026, 12, 31), dpe, nota, empresa, provedor
    return linha


def painel(avioes, eventos=(), emergencias=(), hoje=HOJE, **extra):
    aer = diaria(*avioes)
    dados = {"disp_aeronaves": aer, "diagonal": diagonal(*eventos),
             "disp_relatorios": pd.DataFrame([{"data_referencia": pd.Timestamp(HOJE), "disponiveis_hoje": 1,
                                               "montadas_hoje": 2, "esforco_percentual": 96.76}])} | extra
    return f.montar_painel(dados, pd.DataFrame(list(emergencias), columns=range(23)), {}, hoje)


def aviao(p, mat):
    return next(a for b in p["bases"] for a in b["avioes"] if a["mat"] == mat)


def emergencias(a):
    return {e["numero"]: e for parte in ("itens", "outras", "soRac") for i in a["lista"][parte] for e in i["emgs"]}


class FaltaTest(unittest.TestCase):
    """A RAC diz o que falta; a planilha e o SILOMS dizem quem entrega e como está."""

    def falta(self, rac, linhas=(), siloms=()):
        dados = {"disp_aeronaves": diaria(("2709", "6º ETA", "II", "HSI", pd.Timestamp(2027, 1, 8))), "disp_relatorios": pd.DataFrame(),
                 "rac_pendencias": pd.DataFrame([{"matricula": "2709", "unidade": "6º ETA", "pn": pn, "nomenclatura": pn, "quantidade_faltante": 1}
                                                 for pn in rac], columns=["matricula", "unidade", "pn", "nomenclatura", "quantidade_faltante"]),
                 "montagem": {"siloms": pd.DataFrame(list(siloms))}}
        tabela = pd.DataFrame(list(linhas), columns=range(23))
        a = aviao(f.montar_painel(dados, tabela, {}, HOJE), "2709")
        es, doc = cruzamento.ler_emergencias(tabela), faltas.ler_siloms(dados["montagem"]["siloms"])
        r = a["rac"] = faltas.montar_faltas("2709", dados["rac_pendencias"].to_dict("records"), es, {e["numero"]: e for e in es}, doc,
                                            lambda e: f._emergencia(e, {}, {s["numero"]: s["obs"] for s in doc}, HOJE), HOJE)
        return {i["pn"]: i for i in r["falta"]}, {i["pn"]: i for i in r["fora"]}, a

    def linha(self, numero, pn, situacao="Providência tom", baixa=None, **extra):
        r = emg(numero, **extra)
        r[3], r[7], r[15] = pn, situacao, baixa
        return r

    def test_separa_vee_one_fab_e_sem_emergencia(self):
        rac, fora, _ = self.falta(["AN960-416", "303 4792", "3044000"], [
            self.linha("111111111", "3034792", dpe=pd.Timestamp(2027, 1, 20)), self.linha("222222222", "3044000", provedor="PAMA-SP"),
            self.linha("333333333", "9910", tipo="ANCE"), self.linha("444444444", "7777", provedor="PAMA-SP")])
        self.assertEqual([(rac[k]["dono"], rac[k]["rotulo"]) for k in ("303 4792", "3044000", "AN960-416")],
                         [("VEE ONE", "DPE 20/01"), ("FAB", "sem data"), ("", "sem emergência")])
        self.assertIn("Não achei", rac["AN960-416"]["nota"])
        self.assertEqual((fora["9910"]["nota"], "RAC não lista" in fora["7777"]["nota"]), ("", True))

    def test_baixa_na_planilha_e_ainda_na_rac(self):
        """Da VEE ONE, a planilha manda: sai do que falta. Da FAB, a RAC manda: continua."""
        falta, _, a = self.falta(["A1", "B2", "C3"], [
            self.linha("111111111", "A1", baixa=pd.Timestamp(2026, 12, 29)),
            self.linha("222222222", "B2", situacao="Emg concluída", baixa=pd.Timestamp(2025, 1, 10)),
            self.linha("333333333", "C3", baixa=pd.Timestamp(2026, 12, 30), provedor="PAMA-LS")])
        baixada, = a["rac"]["baixadas"]
        self.assertEqual((baixada["pn"], baixada["rotulo"], "segue aberta no SILOMS" in baixada["nota"]), ("A1", "baixa em 29/12", True))
        self.assertEqual({k: i["rotulo"] for k, i in falta.items()}, {"B2": "sem emergência", "C3": "baixa em 30/12"})

    def test_vee_one_fora_da_rac_conta_como_falta(self):
        falta, fora, _ = self.falta([], [self.linha("111111111", "3004073"), self.linha("222222222", "X", tipo="ANCE")])
        self.assertEqual((list(falta), list(fora), "vale a planilha" in falta["3004073"]["nota"]), (["3004073"], ["X"], True))

    def test_discrepancia_vai_para_o_que_nao_bate(self):
        rac = pd.DataFrame([{"matricula": "2709", "pn": "A1", "nomenclatura": "FUEL PUMP", "quantidade_faltante": 1}])
        es = cruzamento.ler_emergencias(pd.DataFrame([self.linha("111111111", "A1", baixa=pd.Timestamp(2026, 12, 28))], columns=range(23)))
        achado, = faltas.achados_rac(rac, es, [], {"2709": "6º ETA"}, HOJE)
        self.assertEqual((achado["aeronave"], achado["unidade"]), ("2709", "6º ETA"))
        self.assertIn("1 peça da VEE ONE que já tem baixa na planilha de emergências: FUEL PUMP (111111111, baixa em 28/12)", achado["fato"])

    def test_pn_alternado_acha_pelo_nome_so_sem_duvida(self):
        def com_nome(pares, linhas):
            dados = {"rac_pendencias": pd.DataFrame([{"matricula": "2709", "unidade": "", "pn": pn, "nomenclatura": n, "quantidade_faltante": 1} for pn, n in pares])}
            es = cruzamento.ler_emergencias(pd.DataFrame(linhas, columns=range(23)))
            return faltas.montar_faltas("2709", dados["rac_pendencias"].to_dict("records"), es, {}, [], lambda e: e, HOJE)
        fcu = self.linha("111111111", "3244809-1", item="FUEL CONTROL,MAIN,TU")
        rac = com_nome([("3122678-04", "FUEL CONTROL UNIT")], [fcu])
        self.assertEqual((rac["falta"][0]["dono"], "3244809-1" in rac["falta"][0]["nota"], rac["fora"]), ("VEE ONE", True, []))
        parafusos = [self.linha("111111111", "P1", item="BOLT,MACHINE"), self.linha("222222222", "P2", item="BOLT,MACHINE")]
        self.assertEqual(com_nome([("P9", "BOLT,MACHINE")], parafusos)["falta"][0]["rotulo"], "sem emergência")

    def test_acha_pelo_siloms(self):
        s = {"matricula": "2709", "nomenclatura": "X", "categoria": "C", "tipo_emergencia": "AIFP", "data_emergencia": pd.Timestamp(2026, 6, 30)}
        rac, _, _ = self.falta(["A1", "B2"], [self.linha("111111111", "OUTRO", mat="2732", provedor="PAMA-LS")], [
            s | {"pn": "A1", "emergencia": "111111111", "situacao_emergencia": "Providência tomada", "observacao": None},
            s | {"pn": "B2", "emergencia": "999999999", "situacao_emergencia": "Expedido total", "observacao": "TCTR em cotação"}])
        self.assertEqual((rac["A1"]["dono"], rac["A1"]["nota"]), ("FAB", "Na planilha, esta emergência está no FAB 2732."))
        self.assertEqual((rac["B2"]["dono"], rac["B2"]["rotulo"], rac["B2"]["emgs"][0]["tratamento"]), ("", "expedido", "TCTR em cotação"))

    def test_dias_em_aberto_da_mais_antiga_para_a_mais_nova(self):
        linhas = [self.linha("111111111", "A1"), self.linha("222222222", "B2"), self.linha("333333333", "C3", baixa=pd.Timestamp(2026, 12, 29))]
        for linha, dia in zip(linhas, (pd.Timestamp(2026, 12, 25), pd.Timestamp(2026, 9, 18), pd.Timestamp(2026, 9, 1))):
            linha[9] = dia
        _, _, a = self.falta(["C3"], linhas)
        self.assertEqual(a["semRegistro"], [108, 10])
        self.assertIsNone(emergencias(a)["333333333"]["dias"])

    def test_expedido_no_siloms_nao_conta_como_sem_tratamento(self):
        _, _, a = self.falta([], [self.linha("111111111", "A1", situacao="Expedido total"), self.linha("222222222", "B2")])
        self.assertEqual((a["nEmergencias"], len(a["semRegistro"])), (2, 1))


class ListaNaFichaTest(unittest.TestCase):
    """A diária diz quantas são; a planilha enumera; o que a VEE ONE escreveu volta do histórico."""

    def test_ficha_junta_diaria_planilha_rac_e_historico(self):
        linhas = [emg("111111111", mat="2721"), emg("222222222", mat="2721", provedor="PAMA-SP"), emg("333333333", mat="2721", tipo="ANCE")]
        for linha, pn in zip(linhas, ("A1", "B2", "C3")):
            linha[3] = pn
        rac = pd.DataFrame([{"matricula": "2721", "unidade": "", "pn": pn, "nomenclatura": pn, "quantidade_faltante": 1} for pn in ("A1", "Z9")])
        a = aviao(f.montar_painel({"disp_aeronaves": diaria(("2721", "6º ETA", "IS", "Agd 03 AIFP", None)), "disp_relatorios": pd.DataFrame(),
                                   "rac_pendencias": rac}, pd.DataFrame(linhas, columns=range(23)), {}, HOJE,
                                  atualizacoes={"111111111": [(date(2026, 12, 17), "20/12/2026", "Enviada na AWB 127")]}), "2721")
        lista = a["lista"]
        self.assertEqual((lista["conta"]["diz"], lista["conta"]["donos"], lista["conta"]["resultado"]),
                         ("3 AIFP", {"VEE ONE": 1, "FAB": 1, "": 0}, "falta achar 1"))
        self.assertEqual([(i["n"], i["naRac"]) for i in lista["itens"]], [(1, True), (2, False)])
        self.assertEqual([i["pn"] for i in lista["soRac"]], ["Z9"])
        e = lista["itens"][0]["emgs"][0]
        self.assertEqual((e["tratamento"], e["fonte"]), ("Enviada na AWB 127", "VEE ONE, planilha de 17/12/2026"))
        self.assertEqual([m["texto"] for m in e["movimentos"]], ["DPE informada: 20/12/2026", "Enviada na AWB 127"])
        self.assertEqual(len(a["semRegistro"]), 2)

    def test_contagem_sai_dos_avisos_porque_a_lista_ja_mostra(self):
        a = aviao(painel([("2721", "6º ETA", "IS", "Agd 03 AIFP", pd.Timestamp(2027, 1, 20))], emergencias=[emg(mat="2721", dpe=pd.Timestamp(2027, 1, 8))]), "2721")
        self.assertEqual((a["fatos"], a["naoFecha"]), ([], True))


class PainelTest(unittest.TestCase):
    def test_agrupa_por_base_e_poe_parada_longa_no_fim(self):
        p = painel([("2704", "PAMA-LS", "DO", None, None), ("2726", "PAMA-LS", "IS", "88 AIFP", None),
                    ("2709", "6º ETA", "DI", None, None), ("9999", "GLOG-XX", "DI", None, None)])
        self.assertEqual([b["unidade"] for b in p["bases"]], ["6º ETA", "PAMA-LS", "GLOG-XX"])
        self.assertEqual(p["bases"][0]["cidade"], "Brasília")
        self.assertEqual([a["mat"] for a in p["bases"][1]["avioes"]], ["2704", "2726"])
        self.assertTrue(aviao(p, "2726")["longa"])

    def test_diaria_manda_sobre_a_diagonal(self):
        p = painel([("2720", "6º ETA", "II", "3500FH", pd.Timestamp(2027, 1, 8))],
                   [("BABR", "2720", "2027-01-01", "2027-01-07", "0A", "exata"),
                    ("BABR", "2720", "2027-01-08", "2027-01-14", "3500 FH", "exata"),
                    ("BABR", "2720", "2027-03-15", "2027-03-21", "3600 FH", "exata")])
        a = aviao(p, "2720")
        self.assertEqual(a["parada"], {"ini": 0, "fim": 5, "semData": False})
        self.assertEqual([e["motivo"] for e in a["eventos"]], ["3600 FH"])

    def test_diagonal_da_base_atual_e_aviso_quando_e_de_outra(self):
        p = painel([("2721", "6º ETA", "DI", None, None), ("2702", "5º ETA", "DI", None, None),
                    ("2731", "1º ETA", "DI", None, None)],
                   [("BANT", "2721", "2027-02-01", "2027-02-28", "velha", "mensal"),
                    ("BABR", "2721", "2027-02-01", "2027-02-07", "nova", "exata"),
                    ("BANT", "2702", "2027-02-01", "2027-02-28", "0A", "mensal"),
                    ("BABE", "2731", "2026-12-01", "2026-12-07", "passada", "exata")])
        self.assertEqual([e["motivo"] for e in aviao(p, "2721")["eventos"]], ["nova"])
        self.assertEqual(aviao(p, "2721")["diagonalDe"], "")
        self.assertEqual(aviao(p, "2702")["diagonalDe"], "BANT")
        self.assertTrue(aviao(p, "2731")["semDiagonal"])

    def test_semanas_da_base_separam_o_certo_do_possivel(self):
        p = painel([("2703", "2º ETA", "DI", None, None), ("2708", "2º ETA", "DI", None, None),
                    ("2729", "2º ETA", "IS", "06 IPLR", None)],
                   [("BANT", "2703", "2027-02-01", "2027-02-28", "0A", "mensal"),
                    ("BANT", "2708", "2027-01-11", "2027-01-17", "0A", "exata")])
        semanas = p["bases"][0]["semanas"]
        self.assertEqual(semanas[0], {"min": 2, "max": 2, "cego": 0})
        self.assertEqual(semanas[1], {"min": 1, "max": 1, "cego": 0})
        self.assertEqual(semanas[5], {"min": 1, "max": 2, "cego": 0})
        self.assertEqual(painel([("2731", "1º ETA", "DI", None, None)])["bases"][0]["semanas"][0], {"min": 1, "max": 1, "cego": 1})

    def test_dpe_vencida_vira_parada_sem_data(self):
        a = aviao(painel([("2709", "6º ETA", "II", "HSI", pd.Timestamp(2026, 12, 30))]), "2709")
        self.assertTrue(a["parada"]["semData"])
        self.assertTrue(a["dpeVencida"])
        self.assertTrue(a["naoFecha"])

    def test_tratamento_na_ordem_certa(self):
        nota = "Recibo não consta. Godoy 07/12/26. Entrega na BABR em 06/01/2027. Wallace 31/12/26."
        linhas = [emg("111111111", nota=nota, empresa="AWB 1"), emg("222222222", empresa="Em desembaraço"),
                  emg("333333333", provedor="PAMA-SP")]
        aer = diaria(("2709", "6º ETA", "II", "HSI", pd.Timestamp(2027, 1, 8)))
        tabela = pd.DataFrame(linhas, columns=range(23))
        base = {"disp_aeronaves": aer, "disp_relatorios": pd.DataFrame()}
        es = emergencias(aviao(f.montar_painel(base, tabela, {}, HOJE), "2709"))
        self.assertEqual(es["111111111"]["tratamento"], "Entrega na BABR em 06/01/2027. Wallace 31/12/26.")
        self.assertEqual(es["222222222"]["fonte"], "VEE ONE")
        self.assertEqual(es["333333333"]["tratamento"], "")
        registro = {"itens": [{"emergencia": "333333333", "texto": "Motor em OS no PAMA-SP", "data": "2027-01-04", "origem": "Wallace"}]}
        e = emergencias(aviao(f.montar_painel(base, tabela, registro, HOJE), "2709"))["333333333"]
        self.assertEqual((e["tratamento"], e["fonte"]), ("Motor em OS no PAMA-SP", "Wallace, 04/01/2027"))

    def test_data_no_meio_da_frase_nao_e_assinatura(self):
        texto = "Em 29/12/26 a VEE ONE informou pane. VEE ONE: informar a DPE. Wallace 30/12/26."
        self.assertEqual(f.ultima_nota(texto), texto)
        self.assertEqual(f.ultima_nota("Pedido feito. Ramon 22/10. " + texto), texto)
        self.assertEqual(f.ultima_nota("Sem assinatura"), "Sem assinatura")

    def test_motor_em_atencao(self):
        motores = {"motores_diagonal_meta": pd.DataFrame([{"serial": "PC1", "anv": 2703.0, "tso": 4427.0, "hr_disp": 172.75},
                                                          {"serial": "PC2", "anv": 2704.0, "tso": 4909.0, "hr_disp": 90.0},
                                                          {"serial": "PC3", "anv": 2702.0, "tso": 743.0, "hr_disp": 756.5}]),
                   "motores_diagonal": pd.DataFrame([{"serial": "PC1", "anv": 2703, "ano": 2027, "mes": 5, "evento": "TBO", "comentario": None},
                                                     {"serial": "PC2", "anv": 2704, "ano": 2027, "mes": 1, "evento": "HSI", "comentario": "AT 1"}]),
                   "rac_pendencias": pd.DataFrame([{"matricula": "2702", "unidade": "5º ETA", "pn": "3044000",
                                                    "nomenclatura": "ENGINE PT6A-114A", "quantidade_faltante": 1}])}
        p = painel([("2703", "2º ETA", "DI", None, None), ("2704", "PAMA-LS", "DO", None, None),
                    ("2702", "5º ETA", "II", "800FH", pd.Timestamp(2027, 1, 15))], **motores)
        self.assertEqual([aviao(p, m)["motorAtencao"] for m in ("2703", "2704", "2702")], [False, True, True])
        self.assertTrue(aviao(p, "2702")["motor"]["falta"])
        self.assertEqual(aviao(p, "2704")["motor"]["evento"], "HSI em 01/2027")

    def test_sem_nenhuma_fonte_extra_ainda_monta_e_vira_json(self):
        p = painel([("2709", "6º ETA", "DI", None, None)])
        self.assertEqual(json.loads(json.dumps(p, allow_nan=False))["diaria"], "04/01/2027")
        self.assertIsNone(f.montar_painel({"disp_aeronaves": pd.DataFrame()}, pd.DataFrame(), {}, HOJE))

    def test_motor_trocado_vale_ate_a_planilha_mudar(self):
        def motor(sn):
            base = {"disp_aeronaves": diaria(("2733", "1º ETA", "DI", None, None)), "disp_relatorios": pd.DataFrame(),
                    "motores_diagonal_meta": pd.DataFrame([{"serial": sn, "anv": 2733.0, "tso": 4327.0, "hr_disp": 99.0}]),
                    "motores_diagonal": pd.DataFrame([{"serial": sn, "anv": 2733, "ano": 2027, "mes": 1, "evento": "TBO", "comentario": None}])}
            registro = {"motores_trocados": [{"aeronave": "2733", "sn_antigo": "PC0797", "sn_novo": "PC2042", "texto": "Revisado",
                                              "data": "2027-01-01", "origem": "PAMA-SP"}]}
            return aviao(f.montar_painel(base, pd.DataFrame(), registro, HOJE), "2733")
        novo = motor("PC0797")
        self.assertEqual((novo["motor"]["sn"], novo["motor"]["trocado"]["antigo"], novo["motorAtencao"]), ("PC2042", "PC0797", False))
        self.assertEqual((novo["motor"]["evento"], novo["motor"]["marcos"]), ("", []))
        self.assertIsNone(motor("PC9999")["motor"]["trocado"])

    def test_parada_com_buraco_na_diaria_avisa(self):
        aer = pd.concat([diaria(("2733", "1º ETA", "IN", "x", None), dia=d) for d in (date(2026, 12, 17), date(2026, 12, 18), HOJE)])
        a = aviao(f.montar_painel({"disp_aeronaves": aer}, pd.DataFrame(), {}, HOJE), "2733")
        self.assertEqual((a["desde"], a["semDiaria"]), ("17/12/2026", "18/12 a 04/01"))

    def test_historico_junta_as_fontes_do_mais_novo_para_o_mais_antigo(self):
        aer = pd.concat([diaria(("2709", "6º ETA", "DI", None, None), dia=date(2026, 12, 16)),
                         diaria(("2709", "6º ETA", "II", "HSI", pd.Timestamp(2026, 12, 22)), dia=date(2026, 12, 17)),
                         diaria(("2709", "6º ETA", "II", "HSI", pd.Timestamp(2026, 12, 22)), dia=date(2026, 12, 18))])
        linha = emg("111111111")
        linha[9], linha[15] = pd.Timestamp(2026, 12, 20), pd.Timestamp(2026, 12, 28)
        grupos = {"itens": [{"aeronave": "2709", "data": "2026-12-30", "grupo": "BABR", "texto": "Peça chegou"},
                            {"aeronave": "2709", "data": "2025-01-01", "grupo": "BABR", "texto": "velho"}]}
        h = aviao(f.montar_painel({"disp_aeronaves": aer}, pd.DataFrame([linha], columns=range(23)), {}, HOJE, grupos=grupos), "2709")["historico"]
        self.assertEqual([(i["data"][:5], i["fonte"]) for i in h],
                         [("30/12", "whatsapp"), ("28/12", "emergencia"), ("20/12", "emergencia"), ("17/12", "diaria")])
        self.assertEqual((h[0]["texto"], h[0]["marca"], h[3]["texto"], h[3]["marca"]), ("Peça chegou", "BABR", "HSI; DPE 22/12/2026", "II"))

    def test_movimentacao_nao_e_inspecao(self):
        for texto in ("RECEBIDO DA EEAR EM 09/04/26", "ANV ACIDENTADA", "RECOLHIDA", "CLA", "0.15", "IS"):
            self.assertIsNone(eh_programado(texto), texto)
        for texto in ("01,06,07 08,09,10", "ANV SERÁ ENTREGUE BABR INSP COR 07/04", "CT DISK, FCU", "MOT MOT1M12 300 H", "60M"):
            self.assertEqual(eh_programado(texto), texto)
        self.assertEqual(eh_programado("1. CJ SOBRE SELV (MONT); ANV SERÁ TRANFERIDA PARA BABE"), "1. CJ SOBRE SELV (MONT)")

    def test_feriado_nao_cobra_diaria(self):
        self.assertEqual(cruzamento.ultimo_dia_util(date(2027, 1, 1)), date(2026, 12, 31))


if __name__ == "__main__":
    unittest.main()
