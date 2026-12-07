"""Transferência de matrícula e suspensão parcial da negativação (Wallace, 07/12/2026)."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Contrato 005/Dashboard/05_Scripts/python'))
import calcular_computo_mensal as computo

OBS_MOLA = (
    "Negativação: a emergência foi aberta para o FAB 2722 e, em 26/11/26, transferida para o "
    "FAB 2729, que cedeu a mola. Revisão: a negativação por esta emergência fica suspensa de "
    "10/11/26 a 02/12/26 (em novembro, FAB 2722 de 10 a 30/11; em dezembro, FAB 2729 nos dias 1 e 2)."
)


class TransferenciaSuspensaoTest(unittest.TestCase):
    def calcular(self, obs, ano, mes, hoje):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pasta = Path(tmp.name)
        fonte = pasta / 'emergencias.xlsx'
        pd.DataFrame([{
            'numero_emergencia': '685260012993', 'matricula_aeronave': '2729',
            'tpemg': 'IPLR', 'data_abertura': '2026-10-16', 'data_info': '2026-10-20',
            'atendido_cancelado': None, 'estoque': 'Não', 'obs_coordenadoria_fiscal': obs,
        }]).to_excel(fonte, index=False)
        with patch.object(computo, 'CAMINHO_EMERGENCIAS_HISTORICO', fonte), \
             patch.object(computo, 'PASTA_COMPUTO', pasta), \
             patch.object(computo, '_classificar_aeronaves', return_value=(['2722', '2729'], [])):
            matriz, motivos, resumo = computo.calcular_mes(ano, mes, hoje=hoje)
        self.resumo = resumo
        return matriz

    def dias_zerados(self, matriz, mat):
        sel = matriz[(matriz.matricula == mat) & (matriz.montada == 0)]
        return sorted(int(d) for d in sel.dia)

    def test_novembro_origem_ate_o_dia_9_e_suspensao_depois(self):
        m = self.calcular(OBS_MOLA, 2026, 11, date(2026, 12, 7))
        self.assertEqual(self.dias_zerados(m, '2722'), list(range(1, 10)))
        self.assertEqual(self.dias_zerados(m, '2729'), [])

    def test_dezembro_destino_volta_no_dia_3(self):
        m = self.calcular(OBS_MOLA, 2026, 12, date(2026, 12, 7))
        self.assertEqual(self.dias_zerados(m, '2729'), [3, 4, 5, 6, 7])
        self.assertEqual(self.dias_zerados(m, '2722'), [])

    def test_excecao_aparece_no_resumo(self):
        self.calcular(OBS_MOLA, 2026, 11, date(2026, 12, 7))
        self.assertEqual(len(self.resumo['excecoes_fiscal']), 1)
        texto = self.resumo['excecoes_fiscal'][0]
        self.assertIn('685260012993', texto)
        self.assertIn('FAB 2722 até 25/11/2026', texto)
        self.assertIn('suspensa de 10/11/2026 a 02/12/2026', texto)

    def test_sem_frases_negativa_a_matricula_da_planilha_o_mes_todo(self):
        m = self.calcular('Sem observação especial.', 2026, 11, date(2026, 12, 7))
        self.assertEqual(self.dias_zerados(m, '2729'), list(range(1, 31)))
        self.assertEqual(self.dias_zerados(m, '2722'), [])

    def test_so_transferencia(self):
        obs = "aberta para o FAB 2722 e, em 26/11/26, transferida para o FAB 2729"
        m = self.calcular(obs, 2026, 11, date(2026, 12, 7))
        self.assertEqual(self.dias_zerados(m, '2722'), list(range(1, 26)))
        self.assertEqual(self.dias_zerados(m, '2729'), list(range(26, 31)))


if __name__ == '__main__':
    unittest.main()
