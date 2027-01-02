"""Vencimentos: leitura da planilha do TMOT pelo nome da coluna e o que já venceu hoje."""

from datetime import date, timedelta
from pathlib import Path
import sys
import unittest

import openpyxl
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "03_Dashboard"), str(RAIZ / "Coordenadoria" / "05_Scripts" / "python")]

import extrair_vencimentos as extrator  # noqa: E402
from coordenadoria.data.vencimentos import CONFERIR, situacao  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
