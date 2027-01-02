"""Leitura das diagonais das bases: cada inspeção no ano, na semana e no avião certos.
Até 01/01/2027 o que era de 2026 saía em 2027 e os .ods caíam em outro mês."""

from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "Coordenadoria" / "05_Scripts" / "python"))

from diagonal_parse import eventos_da_grade, juntar_seguidos, ler_matriz, limpar  # noqa: E402
from extrair_diagonal_manutencao import eventos_bamn  # noqa: E402


def grade(*linhas):
    """Cada célula é o valor ou (valor, largura)."""
    return [{c: v if isinstance(v, tuple) else (v, 1) for c, v in linha.items()} for linha in linhas]


def semanas(*inicios):
    return {c + i: f"Semana {i + 1}" for c in inicios for i in range(4)}


class Grade(unittest.TestCase):
    def test_dois_anos_lado_a_lado(self):
        m = grade({1: "ANV", 6: "CONTROLE DE INSPEÇÕES 2026", 15: "CONTROLE DE INSPEÇÕES 2027"},
                  {6: "NOVEMBRO", 10: "DEZEMBRO", 14: "TOTAL", 15: "JANEIRO"}, {**semanas(6, 10, 15), 14: "TSN"},
                  {1: "FAB 2743", 5: "HORAS VOO"}, {5: "INSP. PROG.", 7: "06B 8200HS", 14: "TBO MOTOR", 16: "0A 8300HS"})
        self.assertEqual(eventos_da_grade(m), [
            ("2743", date(2026, 11, 8), date(2026, 11, 14), "06B 8200HS", "exata"),
            ("2743", date(2027, 1, 8), date(2027, 1, 14), "0A 8300HS", "exata")])

    def test_rotulo_do_ano_fora_de_lugar_para_a_leitura(self):
        m = grade({6: "CONTROLE 2025", 10: "CONTROLE 2027"}, {6: "DEZEMBRO", 10: "JANEIRO"}, semanas(6, 10))
        with self.assertRaises(ValueError):
            eventos_da_grade(m)

    def test_dias_no_cabecalho_e_impacto_fica_no_aviao_de_cima(self):
        m = grade({6: "INSPEÇÕES 2026"}, {6: ("JULHO", 4)}, {6: ("1 - 5", 2), 8: ("6 - 31", 2)},
                  {1: "2719", 5: "HORAS VOO"}, {5: "INSP. PROG.", 6: ("06 4300 FH", 2)}, {5: "IMPACTO DIAG.", 6: ("CT DISK, FCU", 4)},
                  {1: "2722", 5: "HORAS VOO"}, {5: "INSP. PROG.", 8: ("INSP-XXX", 2)})
        self.assertEqual(eventos_da_grade(m), [
            ("2719", date(2026, 7, 1), date(2026, 7, 5), "06 4300 FH", "exata"),
            ("2719", date(2026, 7, 1), date(2026, 7, 31), "CT DISK, FCU", "exata")])

    def test_cabecalho_repetido_por_bloco_mantem_o_ano(self):
        bloco = [{6: "DEZEMBRO", 10: "JANEIRO"}, semanas(6, 10)]
        m = grade({6: "CONTROLE 2026"}, *bloco, {5: "HORAS VOO"}, {1: "FAB 2731", 5: "INSP. PROG.", 10: "0A"},
                  *bloco, {5: "HORAS VOO"}, {1: "FAB 2733", 5: "INSP. PROG.", 6: "ID5-15-06"})
        self.assertEqual([(e[0], e[1]) for e in eventos_da_grade(m)], [("2731", date(2027, 1, 1)), ("2733", date(2026, 12, 1))])

    def test_semanas_seguidas_viram_uma_parada(self):
        def e(ini, fim, texto, confianca="exata"):
            return ("2722", date(2027, 1, ini), date(2027, 1, fim), texto, confianca)
        self.assertEqual(juntar_seguidos([e(1, 10, "0A 800 FH | prazos: COR 60 M"), e(11, 17, "ID 0A 800 FH"), e(25, 31, "0A 800 FH")]),
                         [e(1, 17, "0A 800 FH | prazos: COR 60 M"), e(25, 31, "0A 800 FH")])
        mes = [("2738", date(2027, m, 1), date(2027, m, 28), "0A", "mensal") for m in (1, 2)]
        self.assertEqual(juntar_seguidos(mes), mes)

    def test_texto_poe_a_inspecao_antes_dos_prazos(self):
        self.assertEqual(limpar("ID 01   VENC 21/10\n\n======\nID 0A,01     4500 FH"), "ID 0A,01 4500 FH | prazos: ID 01 VENC 21/10")
        self.assertEqual(limpar("ID 5-15-0A\nID 5-15-06\n\n2900 FH\n"), "ID 5-15-0A, ID 5-15-06, 2900 FH")

    def test_bamn_le_o_mes_pelo_cabecalho(self):
        m = grade({5: ("DEZ – 26", 4), 9: ("MAIO – 27", 4)},
                  {1: "2738", 5: "Aeronave\nsem motor", 6: "06 400H", 7: "06 400H", 8: "HSI", 10: "ANV SERÁ TRANFERIDA PARA BABE", 11: "0A"}, {5: ("12:30", 4)})
        self.assertEqual(eventos_bamn(m), [
            ("2738", date(2026, 12, 1), date(2026, 12, 31), "06 400H; HSI", "mensal"),
            ("2738", date(2027, 5, 1), date(2027, 5, 31), "0A", "mensal")])

    def test_ods_conta_celula_repetida_e_coberta(self):
        from odf.opendocument import OpenDocumentSpreadsheet
        from odf.table import CoveredTableCell, Table, TableCell, TableRow
        from odf.text import P
        linha = TableRow()
        for cel, texto in ((TableCell(numbercolumnsrepeated=4), ""), (TableCell(numbercolumnsspanned=3, numberrowsspanned=1), "MARÇO"),
                           (CoveredTableCell(numbercolumnsrepeated=2), ""), (TableCell(), "ABRIL")):
            if texto:
                cel.addElement(P(text=texto))
            linha.addElement(cel)
        doc, tabela = OpenDocumentSpreadsheet(), Table(name="DIAGONAL")
        tabela.addElement(linha)
        doc.spreadsheet.addElement(tabela)
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "d.ods"
            doc.save(str(caminho))
            self.assertEqual(ler_matriz(caminho, "DIAGONAL"), [{5: ("MARÇO", 3), 8: ("ABRIL", 1)}])


if __name__ == "__main__":
    unittest.main()
