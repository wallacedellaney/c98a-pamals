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
        linhas = obs if isinstance(obs, list) else [{
            'numero_emergencia': '685260012993', 'matricula_aeronave': '2729',
            'nomenclatura': 'SPRING ASSY-MAIN GEA',
            'tpemg': 'IPLR', 'data_abertura': '2026-10-16', 'data_info': '2026-10-20',
            'atendido_cancelado': None, 'estoque': 'Não', 'obs_coordenadoria_fiscal': obs,
        }]
        pd.DataFrame(linhas).to_excel(fonte, index=False)
        with patch.object(computo, 'CAMINHO_EMERGENCIAS_HISTORICO', fonte), \
             patch.object(computo, 'PASTA_COMPUTO', pasta), \
             patch.object(computo, '_classificar_aeronaves', return_value=(['2721', '2722', '2729'], [])):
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

    def test_excecao_uma_linha_por_aeronave_com_os_dias_que_negativam(self):
        # Pedido do Wallace (30/12/2026): a lista confundia ("suspenso até tal
        # dia, até tal dia"). Agora é uma linha por aeronave, com o período que
        # negativa no mês e, depois, a troca de aeronave e a suspensão.
        self.calcular(OBS_MOLA, 2026, 11, date(2026, 12, 7))
        self.assertEqual(self.resumo['excecoes_fiscal'], [
            'FAB 2722: SPRING ASSY-MAIN GEA (685260012993), negativa de 01/11 a 09/11. '
            'Passou para o FAB 2729 em 26/11; suspensa de 10/11 a 02/12 por decisão do Fiscal.',
            'FAB 2729: SPRING ASSY-MAIN GEA (685260012993), não negativa neste mês. '
            'Veio do FAB 2722 em 26/11; suspensa de 10/11 a 02/12 por decisão do Fiscal.',
        ])

    def test_excecao_em_aberto_e_origem_sem_dias_fica_de_fora(self):
        self.calcular(OBS_MOLA, 2026, 12, date(2026, 12, 7))
        self.assertEqual(self.resumo['excecoes_fiscal'], [
            'FAB 2729: SPRING ASSY-MAIN GEA (685260012993), negativa desde 03/12, em aberto. '
            'Veio do FAB 2722 em 26/11; suspensa de 10/11 a 02/12 por decisão do Fiscal.',
        ])

    def test_duas_emergencias_da_mesma_aeronave_numa_linha(self):
        obs = 'a negativação por esta emergência fica suspensa a partir de 21/12/26'
        linhas = [
            {'numero_emergencia': n, 'matricula_aeronave': '2721', 'nomenclatura': nome,
             'tpemg': 'AIFP', 'data_abertura': '2026-12-04', 'data_info': '2026-12-04',
             'atendido_cancelado': None, 'estoque': 'Não', 'obs_coordenadoria_fiscal': obs}
            for n, nome in (('329260019450', 'FUEL CONTROL,MAIN,TU'), ('329260019451', 'BOMBA DE COMBUSTÍVEL'))
        ]
        m = self.calcular(linhas, 2026, 12, date(2026, 12, 30))
        dias = self.dias_zerados(m, '2721')
        self.assertEqual(self.resumo['excecoes_fiscal'], [
            f'FAB 2721: FUEL CONTROL,MAIN,TU (329260019450) e BOMBA DE COMBUSTÍVEL (329260019451), '
            f'negativam de {dias[0]:02d}/12 a 20/12. Suspensas a partir de 21/12 por decisão do Fiscal.',
        ])
        self.assertEqual(dias[-1], 20)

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
