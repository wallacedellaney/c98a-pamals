"""Guarda no repositório, que é público, um arquivo que só o site consegue abrir.
Usado nos comentários dos grupos do WhatsApp (ver 00_Instrucoes/painel_frota.md).

O Mac cifra com a chave pública da conta de serviço (`chave_publica.pem`, que
pode ser vista por qualquer um); só a chave privada dela abre, e essa fica nas
Secrets do Streamlit, nunca no código."""

import base64
import gzip
import json

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

_OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def chave_publica(privada_pem):
    """PEM público correspondente à chave privada da conta de serviço."""
    return serialization.load_pem_private_key(privada_pem.encode(), None).public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def fechar(dados, publica_pem):
    """Texto JSON cifrado. Cada gravação usa uma chave nova, que vai junto, cifrada para a conta de serviço."""
    chave = Fernet.generate_key()
    publica = serialization.load_pem_public_key(publica_pem.encode())
    return json.dumps({"chave": base64.b64encode(publica.encrypt(chave, _OAEP)).decode(),
                       "dados": Fernet(chave).encrypt(gzip.compress(json.dumps(dados, ensure_ascii=False).encode())).decode()})


def abrir(texto, privada_pem):
    pacote = json.loads(texto)
    privada = serialization.load_pem_private_key(privada_pem.encode(), None)
    chave = privada.decrypt(base64.b64decode(pacote["chave"]), _OAEP)
    return json.loads(gzip.decompress(Fernet(chave).decrypt(pacote["dados"].encode())))
