"""Datas da planilha "Devoluções" (pt-BR) — ver carregar_dados._data_planilha_br."""

from datetime import datetime
from pathlib import Path
import sys
import unittest

import pandas as pd

DASHBOARD_ROOT = Path(__file__).resolve().parents[1] / "Contrato 005" / "Dashboard" / "03_Dashboard"
sys.path.insert(0, str(DASHBOARD_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contrato005.data.carregar_dados import converter_datas_planilha_br  # noqa: E402


class DatasDevolucoesTest(unittest.TestCase):
    def test_dia_mes_primeiro_e_formatos_misturados(self):
        serie = pd.Series([
            "07/05/2026",          # 7 de maio (não 5 de julho)
            "30/06/2026",          # antes virava vazio
            "5/28/2025",           # digitado no formato americano
            datetime(2026, 7, 24), # célula de data
            45805,                 # número de série (28/05/2025)
            None, "", "sem data",
        ], dtype=object)
        convertido = converter_datas_planilha_br(serie)
        self.assertEqual(convertido.iloc[0], pd.Timestamp(2026, 5, 7))
        self.assertEqual(convertido.iloc[1], pd.Timestamp(2026, 6, 30))
        self.assertEqual(convertido.iloc[2], pd.Timestamp(2025, 5, 28))
        self.assertEqual(convertido.iloc[3], pd.Timestamp(2026, 7, 24))
        self.assertEqual(convertido.iloc[4], pd.Timestamp(2025, 5, 28))
        self.assertTrue(convertido.iloc[5:].isna().all())


if __name__ == "__main__":
    unittest.main()
