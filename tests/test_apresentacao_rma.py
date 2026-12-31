"""Apresentação da RMA no padrão da cronologia ilustrada (Wallace, 31/12/2026).

Gera dezembro/2026 sem o Drive e confere: lâminas sem aviso de layout, nada
desenhado nas margens nem no espaço do rodapé, e o peso de cada avião na MMAM
fechando com 100 − MMAM.
"""
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Contrato 005/Dashboard/05_Scripts/python'))
import cronologia_rma  # noqa: E402
import gerar_apresentacao_rma  # noqa: E402
import slides_editorial as se  # noqa: E402

MES = (2026, 12)
TEM_DADOS = (gerar_apresentacao_rma.DADOS_TRATADOS / 'computo_mensal' / '2026-12_resumo.json').exists()


@unittest.skipUnless(TEM_DADOS, 'cômputo de dezembro/2026 não está no repositório')
class ApresentacaoRmaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.res = gerar_apresentacao_rma.gerar_apresentacao_completa(
            *MES, Path(cls.tmp.name) / 'RMA.pptx', usar_drive=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_arquivos_e_sem_avisos(self):
        self.assertTrue(self.res['pptx'].exists())
        self.assertTrue(self.res['pdf'].exists())
        self.assertGreater(self.res['slides'], 15)
        self.assertEqual(self.res['avisos'], [])
        from pptx import Presentation
        self.assertEqual(len(Presentation(str(self.res['pptx'])).slides), self.res['slides'])

    def test_margens_e_rodape_limpos(self):
        s = se.Slide('', '', '')
        lim = int(s.limite / se.SS) + 2
        topo_rodape = int((s.rodape_base - se.fpt(7.5).getmetrics()[0]) / se.SS) - 2
        x0, x1 = int(s.x0 / se.SS) - 3, int(s.x1 / se.SS) + 3
        for i, dado in enumerate(self.res['pngs'], start=1):
            im = Image.open(BytesIO(dado)).convert('L').point(lambda v: 255 if v < 235 else 0)
            for caixa in ((0, lim, im.width, topo_rodape), (0, 0, x0, im.height), (x1, 0, im.width, im.height)):
                self.assertIsNone(im.crop(caixa).getbbox(), f'lâmina {i}: conteúdo em {caixa}')

    def test_pesos_fecham_com_a_mmam(self):
        c = cronologia_rma.contexto(*MES)
        self.assertAlmostEqual(sum(c['pp_aviao'].values()), 100 - c['mmam_calc'], places=6)
        for a in c['P']:
            emerg = sum(v for (num, mat), v in c['pp_emerg'].items() if mat == a)
            self.assertAlmostEqual(emerg, c['pp_aviao'][a], places=6, msg=a)
            dias = sum(1 for d in c['NEG'][a])
            self.assertLessEqual(dias, c['dias'])


if __name__ == '__main__':
    unittest.main()
