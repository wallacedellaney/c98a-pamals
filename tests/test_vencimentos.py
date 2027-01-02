"""Vencimentos: leitura da planilha do TMOT pelo nome da coluna e o que já venceu hoje."""

from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys
import unittest

import openpyxl
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests"), str(RAIZ / "Coordenadoria" / "03_Dashboard"), str(RAIZ / "Coordenadoria" / "05_Scripts" / "python")]

import extrair_vencimentos as extrator  # noqa: E402
import extrair_vencimentos_operadores as operadores  # noqa: E402
from coordenadoria.data.vencimentos import CONFERIR, montar, por_aviao, situacao  # noqa: E402
from vencimentos_parse import codigo, valor_da_celula  # noqa: E402

HOJE = date(2027, 1, 1)


def aba(*linhas):
    ws = openpyxl.Workbook().active
    for linha in linhas:
        ws.append(linha)
    return ws


class LeituraTmotTest(unittest.TestCase):
    def test_coluna_codemp_no_meio_nao_desloca_as_outras(self):
        df, _ = extrator.ler_aba(aba(
            ["ATUALIZADO 08/12/2026"],
            ["DISPONIBILIDADE", "DATAVENC", "INSPEÇÃO", "PN", "CODEMP", "SN", "MATRÍCULA", "OPERADOR", "NOMENCLATURADOITEM", "INTERVALO", "PN", "SN"],
            [timedelta(hours=-965), None, "100H", 3044000.0, 198, "PCE-PC1868", 2704.0, "PAMALS", "ENGINE PT6A-114A", None, "OUTRO", "20800167"]))
        linha = df.iloc[0]
        self.assertEqual((linha["pn"], linha["sn"], linha["matricula"], linha["operador"], linha["nomenclatura"], bool(linha["vencido"])),
                         ("3044000", "PCE-PC1868", "2704", "PAMALS", "ENGINE PT6A-114A", True))

    def test_copia_antiga_so_com_as_colunas_usadas(self):
        df, _ = extrator.ler_aba(aba(extrator.CABECALHO, ["5m", None, "TBO", "P1", "S1", 2719, "5ETA", "KIT"]))
        self.assertEqual((df.iloc[0]["matricula"], df.iloc[0]["disponibilidade_valor"]), ("2719", 150))

    def test_planilha_sem_o_cabecalho_nao_troca_a_base(self):
        with self.assertRaises(ValueError):
            extrator.ler_aba(aba(["A", "B"], [1, 2]))


class SituacaoTest(unittest.TestCase):
    def item(self, tipo, prazo, data=None, mes="2026-10", vencido=False):
        return situacao({"tipo_vencimento": tipo, "disponibilidade_valor": prazo, "data_vencimento": pd.Timestamp(data) if data else pd.NaT,
                         "mes_fonte": mes, "vencido": vencido}, HOJE)

    def test_calendario_continua_correndo_depois_do_arquivo(self):
        self.assertEqual(self.item("Calendário", 60, "2026-11-30"), "Vencido")
        self.assertEqual(self.item("Calendário", 150, "2027-02-28"), "Próximo")
        self.assertEqual(self.item("Calendário", 300, "2027-07-28"), "Ok")

    def test_data_e_prazo_que_nao_batem_pedem_conferencia(self):
        self.assertEqual(self.item("Calendário", 360, "2026-10-01"), CONFERIR)

    def test_hora_e_pouso_valem_como_vieram(self):
        self.assertEqual(self.item("Hora", 128, "2026-03-15"), "Ok")
        self.assertEqual(self.item("Pouso", 21, "2026-07-01"), "Próximo")
        self.assertEqual(self.item("Hora", -90, vencido=True), "Vencido")

    def test_sem_prazo_contado_usa_o_proprio_tipo(self):
        self.assertEqual(self.item("Condição", float("nan"), vencido=float("nan")), "Condição")


class CelulaTest(unittest.TestCase):
    def celula(self, valor, formato="General", coluna=6):
        c = openpyxl.Workbook().active.cell(row=1, column=coluna, value=valor)
        c.number_format = formato
        return c

    def test_horas_escritas_com_formato_de_minutos(self):
        # BACO: "78:30" horas guardado como 78 minutos e 30 segundos.
        v = valor_da_celula(self.celula(timedelta(minutes=78, seconds=30), "[mm]:ss"))
        self.assertEqual(v, timedelta(hours=78, minutes=30))
        self.assertEqual(valor_da_celula(self.celula(timedelta(hours=78), "[hh]:mm")), timedelta(hours=78))

    def test_serie_que_o_excel_virou_data(self):
        self.assertEqual(valor_da_celula(self.celula(datetime(2685, 5, 1), coluna=4)), "2685-5")
        self.assertEqual((codigo(2704.0), codigo(" A1 "), codigo(None)), ("2704", "A1", None))

    def test_bamn_herda_o_nome_e_ignora_a_lista_numerada(self):
        linhas = [["MOTOR", "3044000", "PCE-PC2358", "MOTORES", "2736", "-91:10", "09/11/2026", None, None], ["1", "3013411", "X1", None, "2736", "-149:45", "20/03/2025", None, None]]
        self.assertEqual([i["nomenclatura"] for i in operadores._processar_linhas_bamn(linhas, "BAMN", "2026-10", "a", [])], ["MOTOR"])


class PorAviaoTest(unittest.TestCase):
    """Uma linha por prazo, juntando a lista da base com o TMOT."""

    def item(self, mat="2709", nome="EXTINTOR PORTÁTIL", pn="C352TS", sn="A-24022576", tipo="Calendário", valor=60.0, data="2027-02-01", operador="BABR", vencido=False, mes="2026-12"):
        return {"matricula": mat, "operador": operador, "nomenclatura": nome, "pn": pn, "sn": sn, "tipo_vencimento": tipo, "disponibilidade_valor": valor,
                "disponibilidade_texto": None, "data_vencimento": pd.Timestamp(data) if data else pd.NaT, "vencido": vencido, "mes_fonte": mes}

    def aviao(self, da_base=(), tmot=(), mat="2709", unidade="6º ETA", sit="DI", **dados):
        from test_painel_frota import diaria
        dados = {"disp_aeronaves": diaria((mat, unidade, sit, "", None), dia=HOJE), "venc_operadores": pd.DataFrame(list(da_base)),
                 "venc_tmot": pd.DataFrame([{k: v for k, v in i.items() if k != "mes_fonte"} | {"operador": "6ETA", "inspecao": "TLV"} for i in tmot])} | dados
        json.dumps(montar(dados, HOJE), allow_nan=False)
        return por_aviao(dados, HOJE)[mat]

    def test_base_e_tmot_na_mesma_linha(self):
        v = self.aviao([self.item()], [self.item(nome="EXTINGUISHER,FIRE", data="2027-02-05", valor=35.0)])
        self.assertEqual([(i["nome"], i["situacao"], i["inspecao"], [(f["fonte"], f["prazo"]) for f in i["fontes"]]) for i in v["itens"]],
                         [("Extintor portátil", "Próximo", "TLV", [("BABR", "01/02/2027"), ("TMOT", "05/02/2027")])])

    def test_fontes_que_discordam_pedem_conferencia(self):
        bomba = dict(nome="FUEL PUMP", pn="P1", sn="2223", tipo="Hora", data="2026-12-02")
        i, = self.aviao([self.item(**bomba, valor=454.0)], [self.item(**bomba, valor=-9.4, vencido=True)])["itens"]
        self.assertEqual((i["situacao"], i["motivo"]), (CONFERIR, "uma fonte diz vencido e a outra diz em dia"))

    def test_data_errada_na_base_vale_a_do_tmot(self):
        i, = self.aviao([self.item(valor=150.0, data="2026-03-24")], [self.item(valor=90.0, data="2027-03-24")])["itens"]
        self.assertEqual((i["situacao"], i["motivo"]), ("Próximo", ""))

    def test_vencido_ha_mais_de_um_ano_e_falta_de_baixa(self):
        antigo = self.item(tipo="Hora", valor=-900.0, data="2011-05-06", vencido=True)
        self.assertEqual(self.aviao([], [antigo])["itens"][0]["situacao"], CONFERIR)
        self.assertEqual(self.aviao([], [antigo], sit="IP")["itens"][0]["situacao"], "Vencido")  # parada longa: venceu mesmo

    def test_motor_que_ja_saiu_do_aviao(self):
        meta = pd.DataFrame([{"serial": "PCE-PC1860", "anv": 2709, "hr_disp": 800.0, "tso": 1.0}])
        i, = self.aviao([self.item(nome="MOTOR", pn="3044000", sn="PCE-PC2358", tipo="Hora", valor=-91.0, data="2026-11-09", vencido=True)], motores_diagonal_meta=meta)["itens"]
        self.assertEqual((i["situacao"], i["motivo"], i["motor"]), (CONFERIR, "é do motor PCE-PC2358, mas o avião está com o PCE-PC1860", True))

    def test_vale_a_lista_da_base_atual(self):
        da_atual, de_outra = self.item(sn="B2222"), self.item(sn="C3333", operador="BANT")
        self.assertEqual([i["sn"] for i in self.aviao([da_atual, de_outra])["itens"]], ["B2222"])
        v = self.aviao([de_outra])
        self.assertEqual((v["outraBase"], v["donos"]), (True, ["BANT de 12/2026"]))


if __name__ == "__main__":
    unittest.main()
