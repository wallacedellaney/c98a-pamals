"""Comentários dos grupos cifrados: o repositório é público e só o site abre."""

import json
from pathlib import Path
import sys
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "Coordenadoria" / "03_Dashboard")]

from coordenadoria.data import cofre  # noqa: E402

DADOS = RAIZ / "Coordenadoria" / "02_Dados_Tratados"


def chave_de_teste():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


class CofreTest(unittest.TestCase):
    def test_so_a_chave_certa_abre(self):
        privada, outra = chave_de_teste(), chave_de_teste()
        dados = {"itens": [{"aeronave": "2733", "texto": "Peça chegou à base"}]}
        fechado = cofre.fechar(dados, cofre.chave_publica(privada))
        self.assertNotIn("2733", fechado)
        self.assertEqual(cofre.abrir(fechado, privada), dados)
        with self.assertRaises(ValueError):
            cofre.abrir(fechado, outra)

    def test_repositorio_nao_tem_a_conversa_aberta(self):
        arquivo = DADOS / "comentarios_grupos.cifrado"
        if arquivo.exists():
            texto = arquivo.read_text(encoding="utf-8")
            self.assertEqual(set(json.loads(texto)), {"chave", "dados"})
            self.assertNotRegex(texto, r"FAB |aeronave|itens")
        self.assertIn("comentarios_grupos.json", (RAIZ / ".gitignore").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
