"""
Carrega a matriz aeronave x material da planilha "Análise crítica de emergências
C-98 2026" (aba 'Rac') e gera 02_Dados_Tratados/base_rac_tratada.xlsx.

Estrutura da aba (ver 00_Instrucoes/rac.md):
* Linha 1: matrícula da aeronave, por coluna (a partir da coluna G). A cor de
  fundo real vem de formatação CONDICIONAL do Google Sheets baseada na linha 3
  (contagem de pendências daquela aeronave) — não é uma cor estática na célula:
  - Fundo estático coral (#E06666)     -> Sem condições (fora do contrato)
  - Sem fundo estático, linha 3 = 0    -> Montada
  - Sem fundo estático, linha 3 > 0    -> Desmontada
  - Fonte vermelha (#FF0000) -> fora do contrato (independente da disponibilidade)
  - Fonte padrão (preta)     -> dentro do contrato
* Linha 2: unidade/esquadrão da aeronave.
* Linha 3: contagem de pendências por aeronave (usada só para decidir
  Montada/Desmontada — recalculamos o nosso próprio total a partir da matriz).
* Linha 5 em diante: uma linha por PN (Núm, PN, Nomenclatura, Sum, Cont nas
  colunas A-E); da coluna G em diante, o valor é a quantidade que falta
  daquele PN para aquela aeronave (vazio/zero = não falta).
"""


import openpyxl
import pandas as pd

from common import BASES_ORIGINAIS, DADOS_TRATADOS, ESTADO_ATUALIZACOES, registrar_log
from shared import drive_sync, estado, horario
from shared.escrita_atomica import caminho_temporario

FONTE = BASES_ORIGINAIS / "RAC" / "Analise critica de emergencias C-98 2026 (Google Sheets).xlsx"
ABA = "Rac"

# Ver 00_Instrucoes/atualizacoes.md — planilha Google nativa "Análise crítica
# de emergências C-98 2026", aba "Rac".
DRIVE_FILE_ID = "1o8supQLcHkC1WZZCZDAtuRKGB_VUlQ8qBlYj7racsGQ"

# Um snapshot por dia (item a item) das pendências, acumulado desde
# 2026-07-06 — não existe histórico anterior a essa data, pois o RAC sempre
# sobrescreveu a cópia local até então. Ver 00_Instrucoes/rac.md.
HISTORICO_RAC = DADOS_TRATADOS / "historico_rac.csv"

PRIMEIRA_COLUNA_AERONAVE = 7  # coluna G
LINHA_CONTAGEM_PENDENCIAS = 3
PRIMEIRA_LINHA_PN = 5

FUNDO_INDISPONIVEL = "FFE06666"
FONTE_FORA_CONTRATO = "FFFF0000"


def _cor(color):
    if color is None:
        return None
    if color.type == "rgb":
        return color.rgb
    return None  # cor por tema (ex.: preto padrão) — tratada como "dentro do contrato"


def extrair():
    inconsistencias = []
    wb = openpyxl.load_workbook(FONTE, data_only=True)
    ws = wb[ABA]

    # --- Aeronaves (cabeçalho, colunas G em diante) ---
    aeronaves = []
    col = PRIMEIRA_COLUNA_AERONAVE
    while ws.cell(row=1, column=col).value is not None:
        cel_matricula = ws.cell(row=1, column=col)
        matricula = str(cel_matricula.value)
        unidade = ws.cell(row=2, column=col).value

        fundo = _cor(cel_matricula.fill.fgColor) if cel_matricula.fill else None
        if fundo == FUNDO_INDISPONIVEL:
            disponibilidade = "Sem condições"
        else:
            contagem_pendencias = ws.cell(row=LINHA_CONTAGEM_PENDENCIAS, column=col).value or 0
            disponibilidade = "Montada" if contagem_pendencias == 0 else "Desmontada"

        fonte = _cor(cel_matricula.font.color) if cel_matricula.font and cel_matricula.font.color else None
        # Fundo vermelho/coral (indisponível) é sempre fora do contrato, mesmo
        # com fonte preta; fonte vermelha também marca fora do contrato mesmo
        # com fundo verde (ver rac.md).
        if fonte == FONTE_FORA_CONTRATO or fundo == FUNDO_INDISPONIVEL:
            contrato = "Fora do contrato"
        else:
            contrato = "Dentro do contrato"

        aeronaves.append({
            "coluna": col,
            "matricula": matricula,
            "unidade": unidade,
            "disponibilidade": disponibilidade,
            "contrato": contrato,
        })
        col += 1

    # --- Pendências (uma linha por PN x aeronave com falta > 0) ---
    pendencias = []
    linha = PRIMEIRA_LINHA_PN
    while True:
        pn = ws.cell(row=linha, column=2).value
        if pn is None:
            # tolera até 3 linhas em branco seguidas antes de parar (planilha pode ter espaços)
            if all(ws.cell(row=r, column=2).value is None for r in range(linha, linha + 3)):
                break
            linha += 1
            continue

        nomenclatura = ws.cell(row=linha, column=3).value
        for aeronave in aeronaves:
            valor = ws.cell(row=linha, column=aeronave["coluna"]).value
            if valor:
                pendencias.append({
                    "matricula": aeronave["matricula"],
                    "unidade": aeronave["unidade"],
                    "pn": pn,
                    "nomenclatura": nomenclatura,
                    "quantidade_faltante": valor,
                })
        linha += 1

    df_aeronaves = pd.DataFrame(aeronaves).drop(columns=["coluna"])
    df_pendencias = pd.DataFrame(pendencias)

    resumo = df_pendencias.groupby("matricula").agg(
        total_pendencias=("pn", "count"),
        soma_unidades_faltantes=("quantidade_faltante", "sum"),
    ).reset_index()
    df_aeronaves = df_aeronaves.merge(resumo, on="matricula", how="left")
    df_aeronaves["total_pendencias"] = df_aeronaves["total_pendencias"].fillna(0).astype(int)
    df_aeronaves["soma_unidades_faltantes"] = df_aeronaves["soma_unidades_faltantes"].fillna(0).astype(int)

    return df_aeronaves, df_pendencias, inconsistencias


def _normalizar_pn(valor):
    return str(valor).strip().upper().replace(" ", "")


def extrair_complementos():
    """Montagem de aeronaves (2026-12-11, pedido do Wallace): categoria de
    cada PN (aba "Pns": C = consumível, R/T = reparável) e as emergências do
    SILOMS ligadas à RAC (aba "Relat. SILOMS": número, situação, valor
    unitário em US$). Ver 00_Instrucoes/montagem_aeronaves.md.

    Gera um arquivo À PARTE (base_rac_complementar.xlsx) para não mexer no
    formato da base_rac_tratada.xlsx que as outras telas já usam."""
    with pd.ExcelFile(FONTE, engine="openpyxl") as arquivo:
        abas = {nome: arquivo.parse(nome) for nome in ("Pns", "Relat. SILOMS") if nome in arquivo.sheet_names}

    pns = abas.get("Pns")
    if pns is None:
        raise ValueError('aba "Pns" não encontrada')
    pns = pns.rename(columns=lambda c: str(c).strip())
    if not {"PN", "Cat"} <= set(pns.columns):
        raise ValueError(f'aba "Pns" sem as colunas PN/Cat: {list(pns.columns)}')
    categorias = pns[["PN", "Nomenclatura", "Cat"]].dropna(subset=["PN"]).copy()
    categorias.columns = ["pn", "nomenclatura", "categoria"]
    categorias["pn_chave"] = categorias["pn"].map(_normalizar_pn)
    categorias["categoria"] = categorias["categoria"].astype(str).str.strip().str.upper()
    categorias = categorias.drop_duplicates("pn_chave")

    siloms = abas.get("Relat. SILOMS")
    if siloms is None:
        raise ValueError('aba "Relat. SILOMS" não encontrada')
    siloms = siloms.rename(columns=lambda c: str(c).strip())
    mapa = {
        "MATR": "matricula", "PN": "pn", "NOMENCLATURA": "nomenclatura", "EMERGÊNCIA": "emergencia",
        "CAT": "categoria", "VALOR_UNIT_US$": "valor_unit_usd", "ST_EMG": "situacao_emergencia",
        "TPEMG": "tipo_emergencia", "DT_EMG": "data_emergencia", "QT_EMG": "qtd_emergencia",
        "QT_ATEN": "qtd_atendida", "OBSERVAÇÃO DA EMERGÊNCIA": "observacao",
    }
    faltando = [c for c in ("MATR", "PN", "EMERGÊNCIA") if c not in siloms.columns]
    if faltando:
        raise ValueError(f'aba "Relat. SILOMS" sem as colunas {faltando}')
    siloms = siloms[[c for c in mapa if c in siloms.columns]].rename(columns=mapa)
    siloms = siloms.dropna(subset=["matricula", "pn"]).copy()
    siloms["matricula"] = pd.to_numeric(siloms["matricula"], errors="coerce").astype("Int64").astype(str)
    siloms["emergencia"] = siloms["emergencia"].astype(str).str.replace(r"\.0$", "", regex=True)
    siloms["pn_chave"] = siloms["pn"].map(_normalizar_pn)
    if "situacao_emergencia" in siloms:
        # O relatório do SILOMS corta o texto em 15 caracteres.
        completo = {"Providência tom": "Providência tomada", "Aguardando solu": "Aguardando solução",
                    "Expedido parcia": "Expedido parcial", "Atendido parcia": "Atendido parcial"}
        siloms["situacao_emergencia"] = siloms["situacao_emergencia"].replace(completo)
    if "valor_unit_usd" in siloms:
        siloms["valor_unit_usd"] = pd.to_numeric(siloms["valor_unit_usd"], errors="coerce")
    return categorias, siloms


def main():
    DADOS_TRATADOS.mkdir(parents=True, exist_ok=True)
    df_aeronaves, df_pendencias, inconsistencias = extrair()

    destino = DADOS_TRATADOS / "base_rac_tratada.xlsx"
    with caminho_temporario(destino) as tmp:
        with pd.ExcelWriter(tmp) as writer:
            df_aeronaves.to_excel(writer, index=False, sheet_name="Aeronaves")
            df_pendencias.to_excel(writer, index=False, sheet_name="Pendencias")

    # Complementos da Montagem de aeronaves: nunca derrubam a RAC — se a
    # planilha mudar de formato, fica registrado no log e a tela de
    # montagem mostra o que der (sem categoria/valor).
    destino_complementar = DADOS_TRATADOS / "base_rac_complementar.xlsx"
    gerados = [str(destino)]
    try:
        categorias, siloms = extrair_complementos()
        with caminho_temporario(destino_complementar) as tmp:
            with pd.ExcelWriter(tmp) as writer:
                categorias.to_excel(writer, index=False, sheet_name="Categorias")
                siloms.to_excel(writer, index=False, sheet_name="SILOMS")
        gerados.append(str(destino_complementar))
    except Exception as e:  # noqa: BLE001 — complemento opcional
        inconsistencias.append(f"Complementos da montagem (Pns/Relat. SILOMS) não extraídos: {e}")

    # Estoque SILOMS (U8) para a Montagem — mesmo princípio: nunca derruba a RAC.
    try:
        import extrair_estoque_siloms
        resultado = extrair_estoque_siloms.processar_local(df_pendencias["pn"].tolist())
        if resultado is not None:
            gerados.append(str(extrair_estoque_siloms.DESTINO))
    except Exception as e:  # noqa: BLE001 — complemento opcional
        inconsistencias.append(f"Estoque SILOMS da montagem não processado: {e}")

    registrar_log(
        nome_execucao="extrair_rac",
        arquivos_lidos=[str(FONTE)],
        arquivos_gerados=gerados,
        inconsistencias=inconsistencias,
    )

    print(f"{len(df_aeronaves)} aeronaves, {len(df_pendencias)} pendências -> {destino}")
    if inconsistencias:
        print(f"{len(inconsistencias)} inconsistência(s) encontrada(s), ver log em 06_Logs/.")

    return df_aeronaves, df_pendencias


def _registrar_historico(df_pendencias):
    """Acrescenta o snapshot de hoje ao histórico item a item — se já rodou
    hoje antes, substitui só as linhas de hoje (não duplica)."""
    hoje = horario.hoje_br().isoformat()
    novo = df_pendencias[["matricula", "unidade", "pn", "nomenclatura", "quantidade_faltante"]].copy()
    novo.insert(0, "data", hoje)

    if HISTORICO_RAC.exists():
        historico = pd.read_csv(HISTORICO_RAC, dtype={"matricula": str})
        historico = historico[historico["data"] != hoje]
        historico = pd.concat([historico, novo], ignore_index=True)
    else:
        historico = novo
    historico.to_csv(HISTORICO_RAC, index=False)


def atualizar_do_drive():
    """Busca a versão mais recente direto do Google Drive, sobrescreve a
    cópia local e reprocessa. Ver 00_Instrucoes/atualizacoes.md."""
    try:
        metadados = drive_sync.obter_metadados(DRIVE_FILE_ID)
        conteudo = drive_sync.baixar_arquivo(DRIVE_FILE_ID, exportar_como=drive_sync.XLSX_MIME)
        FONTE.parent.mkdir(parents=True, exist_ok=True)
        FONTE.write_bytes(conteudo)
        try:  # estoque SILOMS da montagem: opcional, nunca derruba a RAC
            import extrair_estoque_siloms
            extrair_estoque_siloms.baixar_mais_recente()
        except Exception as e:  # noqa: BLE001
            print(f"Estoque SILOMS não baixado: {e}")
        df_aeronaves, df_pendencias = main()
        _registrar_historico(df_pendencias)
        estado.atualizar_estado(
            ESTADO_ATUALIZACOES, "rac",
            remote_modified_time=metadados["modifiedTime"],
            local_updated_at=horario.agora_br().isoformat(),
            status="atualizado",
            record_count=len(df_aeronaves),
            last_error=None,
        )
    except Exception as e:
        estado.atualizar_estado(ESTADO_ATUALIZACOES, "rac", status="erro", last_error=str(e))
        raise
    return estado.obter_entrada(ESTADO_ATUALIZACOES, "rac")


if __name__ == "__main__":
    import sys
    if "--atualizar-do-drive" in sys.argv:
        atualizar_do_drive()
    else:
        main()
