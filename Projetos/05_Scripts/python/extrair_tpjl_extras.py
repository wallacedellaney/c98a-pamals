"""
Carrega as 3 planilhas da pasta Drive "Planilhas TPLJ" — Consumo, Estoque e
Solicitações — e gera 02_Dados_Tratados/base_tpjl_extras.xlsx (3 abas:
Consumo/Estoque/Solicitacoes). Ver 00_Instrucoes/tpjl.md, seção "Consumo /
Estoque / Solicitações" (pedido do Wallace em 2026-07-14).

As 3 fontes já vêm filtradas em Projeto = "U8" (confirmado 100% na análise
inicial) — filtramos de novo aqui mesmo assim, defensivamente, porque nenhuma
fonte da Coordenadoria/Projetos tem formato garantido estável de um mês pro
outro (mesmo princípio de Coordenadoria/CLAUDE.md).
"""

from datetime import datetime, timedelta

import pandas as pd

from common import BASES_ORIGINAIS, DADOS_TRATADOS, ESTADO_ATUALIZACOES, RAIZ_PROJETO, registrar_log
from shared import drive_sync, estado, horario
from shared.escrita_atomica import caminho_temporario

from projetos.config import tpjl_config as cfg

PJT_FILTRO = cfg.PJT_FILTRO

ARQUIVOS_FONTE = {
    "consumo": BASES_ORIGINAIS / "TPJL_Consumo" / "relatorio_consumo.xlsx",
    "estoque": BASES_ORIGINAIS / "TPJL_Estoque" / "relatorio_estoque.xlsx",
    "solicitacoes": BASES_ORIGINAIS / "TPJL_Solicitacoes" / "relatorio_solicitacoes.xlsx",
}

# Nome do arquivo do Drive que gerou cada cópia local (gravado no download,
# lido no processamento) — vai para a aba "Meta" do tratado.
def _arquivo_origem(chave):
    return ARQUIVOS_FONTE[chave].with_name("arquivo_origem.txt")


# Categoria (C/R/T) por PN. Os relatórios novos do SILOMS (desde 11/2026) não
# trazem a coluna Categoria; ela vem da RAC (aba Pns, oficial) e, para os
# demais PNs, dos relatórios antigos (07/2026), guardados neste arquivo.
CATEGORIAS_PN = DADOS_TRATADOS / "categorias_pn_tpjl.csv"
RAC_CATEGORIAS = RAIZ_PROJETO / "Coordenadoria" / "02_Dados_Tratados" / "base_rac_complementar.xlsx"
SEM_CATEGORIA = "Sem categoria"

HISTORICO_SOLICITACOES = DADOS_TRATADOS / "historico_tpjl_solicitacoes.csv"
COLUNAS_HISTORICO_SOLICITACOES = [
    "numero_solicitacao", "pn", "categoria", "quantidade", "tipo", "status",
    "solicitante", "data_criacao", "ultima_atualizacao",
]

# Formato antigo (relatorio_*.xlsx, 07/2026) e novo ("Relatório SILOMS",
# relatorio-siloms-*.xlsx, 11/2026): os dois nomes de coluna levam ao mesmo campo.
COLUNAS_CONSUMO = {
    "Part Number": "pn", "PN": "pn", "CFF": "cff", "Projeto": "projeto",
    "Descrição": "descricao", "Nomenclatura": "descricao",
    "Categoria": "categoria", "Mês Competência": "mes", "Ano Competência": "ano",
    "Competência": "competencia", "Qtd Consumo": "qtd_consumo", "Consumo": "qtd_consumo",
    "Unidade": "unidade",
}
CAMPOS_CONSUMO = ["pn", "cff", "projeto", "descricao", "categoria", "mes", "ano", "qtd_consumo", "unidade"]
COLUNAS_ESTOQUE = {
    "Part Number": "pn", "PN": "pn", "CFF": "cff", "Projeto": "projeto",
    "Descrição": "descricao", "Nomenclatura": "descricao",
    "Categoria": "categoria", "Qtd em Estoque": "qtd_estoque", "Quantidade": "qtd_estoque",
    "Setor": "setor", "Unidade": "unidade", "Tipo de saldo": "tipo_saldo",
}
CAMPOS_ESTOQUE = ["pn", "cff", "projeto", "descricao", "categoria", "qtd_estoque", "setor", "unidade", "tipo_saldo"]
COLUNAS_SOLICITACOES = {
    "Nº Solicitação": "numero_solicitacao", "Projeto": "projeto", "Part Number": "pn", "CFF": "cff",
    "Nomenclatura": "nomenclatura", "Categoria": "categoria", "Quantidade": "quantidade",
    "Tipo": "tipo", "Status": "status", "Unidade de Estocagem": "unidade_estocagem",
    "Solicitante": "solicitante", "Data de Criação": "data_criacao", "Última Atualização": "ultima_atualizacao",
    "PN": "pn",
}
CAMPOS_SOLICITACOES = list(dict.fromkeys(COLUNAS_SOLICITACOES.values()))


def _filtrar_u8(df, contexto, inconsistencias):
    fora = df[df["projeto"] != PJT_FILTRO]
    if len(fora):
        inconsistencias.append(f"{contexto}: {len(fora)} linha(s) fora de Projeto={PJT_FILTRO} — excluídas.")
    return df[df["projeto"] == PJT_FILTRO].copy()


def obtido_em_brasilia(texto):
    """'Obtido em' do relatório SILOMS vem em UTC (o nome do arquivo e o
    modifiedTime do Drive batem com ele); devolve o horário de Brasília."""
    try:
        return (datetime.strptime(str(texto).strip(), "%d/%m/%Y %H:%M:%S") - timedelta(hours=3)).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(texto).strip() if texto else ""


def ler_relatorio(caminho, aba_preferida, aliases):
    """Lê o relatório nos dois formatos. Acha o cabeçalho pelo conteúdo (linha
    com "Projeto" e um nome de PN), não por posição fixa, e guarda "Obtido em"
    e "Filtros" quando o relatório traz. Retorna (df com colunas renomeadas,
    meta)."""
    abas = pd.read_excel(caminho, sheet_name=None, header=None, dtype=object)
    nome_aba = aba_preferida if aba_preferida in abas else next(iter(abas))
    bruto = abas[nome_aba]
    meta = {"aba": nome_aba, "obtido_em": "", "obtido_em_utc": "", "filtros": "", "formato": "antigo"}
    cabecalho = None
    for i, linha in bruto.iterrows():
        valores = [str(v).strip() for v in linha.tolist() if pd.notna(v)]
        if not valores:
            continue
        if valores[0] == "Obtido em" and len(valores) > 1:
            meta["obtido_em_utc"] = valores[1]
            meta["obtido_em"] = obtido_em_brasilia(valores[1])
        elif valores[0] == "Filtros" and len(valores) > 1:
            meta["filtros"] = valores[1]
        elif valores[0].startswith("Relatório SILOMS"):
            meta["formato"] = "SILOMS"
        elif "Projeto" in valores and ("PN" in valores or "Part Number" in valores):
            cabecalho = i
            break
    if cabecalho is None:
        raise ValueError(f"{caminho.name}: cabeçalho (Projeto + PN) não encontrado na aba {nome_aba!r}.")
    nomes = [str(v).strip() if pd.notna(v) else f"_vazia_{j}" for j, v in enumerate(bruto.iloc[cabecalho])]
    df = bruto.iloc[cabecalho + 1:].copy()
    df.columns = nomes
    df = df.dropna(how="all").reset_index(drop=True)
    df = df.rename(columns={k: v for k, v in aliases.items() if k in df.columns})
    df = df.loc[:, ~df.columns.duplicated()]
    return df, meta


def carregar_mapa_categorias():
    """PN (maiúsculo, sem espaços nas pontas) -> categoria. RAC primeiro
    (oficial), depois o arquivo guardado dos relatórios antigos."""
    mapa = {}
    if CATEGORIAS_PN.exists():
        guardado = pd.read_csv(CATEGORIAS_PN, dtype=str).dropna()
        mapa.update(dict(zip(guardado["pn"], guardado["categoria"])))
    if RAC_CATEGORIAS.exists():
        try:
            rac = pd.read_excel(RAC_CATEGORIAS, sheet_name="Categorias", dtype=str).dropna(subset=["pn", "categoria"])
            mapa.update(dict(zip(rac["pn"].str.strip().str.upper(), rac["categoria"].str.strip())))
        except Exception:
            pass
    return mapa


def _chave_pn(serie):
    return serie.astype(str).str.strip().str.upper()


def _completar_categoria(df, mapa, contexto, inconsistencias):
    if "categoria" not in df.columns:
        df["categoria"] = pd.NA
    vazia = df["categoria"].isna() | (df["categoria"].astype(str).str.strip() == "")
    df.loc[vazia, "categoria"] = _chave_pn(df.loc[vazia, "pn"]).map(mapa)
    sem = df["categoria"].isna()
    if sem.any():
        inconsistencias.append(
            f"{contexto}: {int(sem.sum())} linha(s) ({df.loc[sem, 'pn'].nunique()} PN) sem categoria "
            f"conhecida (nem na RAC nem nos relatórios antigos) — marcadas \"{SEM_CATEGORIA}\"."
        )
        df.loc[sem, "categoria"] = SEM_CATEGORIA
    return df


def _padronizar(df, campos, contexto, obrigatorios, inconsistencias):
    faltando = [c for c in obrigatorios if c not in df.columns]
    if faltando:
        raise ValueError(f"{contexto}: coluna(s) {faltando} não encontrada(s) — formato não reconhecido.")
    for c in campos:
        if c not in df.columns:
            df[c] = pd.NA
    df = df[campos].copy()
    df["pn"] = df["pn"].astype(str).str.strip()
    df["projeto"] = df["projeto"].astype(str).str.strip()
    return _filtrar_u8(df, contexto, inconsistencias)


def _extrair_consumo(inconsistencias, mapa):
    config = cfg.FONTES_EXTRAS["consumo"]
    df, meta = ler_relatorio(ARQUIVOS_FONTE["consumo"], config["aba"], COLUNAS_CONSUMO)
    if "competencia" in df.columns and ("ano" not in df.columns or "mes" not in df.columns):
        comp = df["competencia"].astype(str).str.extract(r"(\d{4})\D(\d{1,2})")
        df["ano"] = pd.to_numeric(comp[0], errors="coerce")
        df["mes"] = pd.to_numeric(comp[1], errors="coerce")
    df = _padronizar(df, CAMPOS_CONSUMO, config["planilha"], ["pn", "projeto", "qtd_consumo", "ano", "mes"], inconsistencias)
    for c in ("ano", "mes", "qtd_consumo"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = _completar_categoria(df, mapa, config["planilha"], inconsistencias)

    duplicadas = df.duplicated().sum()
    if duplicadas:
        inconsistencias.append(
            f"{config['planilha']}: {duplicadas} linha(s) completamente duplicada(s) — removidas "
            "(mesma regra de 'só remover se idêntica' já usada no TPJL, ver tpjl.md)."
        )
        df = df.drop_duplicates().reset_index(drop=True)
    periodo = df.assign(_p=df["ano"] * 100 + df["mes"])["_p"].dropna()
    if len(periodo):
        ini, fim = int(periodo.min()), int(periodo.max())
        meta["periodo"] = f"{ini % 100:02d}/{ini // 100} a {fim % 100:02d}/{fim // 100}"
    return df, meta


def _extrair_estoque(inconsistencias, mapa):
    config = cfg.FONTES_EXTRAS["estoque"]
    df, meta = ler_relatorio(ARQUIVOS_FONTE["estoque"], config["aba"], COLUNAS_ESTOQUE)
    df = _padronizar(df, CAMPOS_ESTOQUE, config["planilha"], ["pn", "projeto", "qtd_estoque"], inconsistencias)
    df["qtd_estoque"] = pd.to_numeric(df["qtd_estoque"], errors="coerce")
    df = _completar_categoria(df, mapa, config["planilha"], inconsistencias)
    return df, meta


def _extrair_solicitacoes(inconsistencias, mapa):
    config = cfg.FONTES_EXTRAS["solicitacoes"]
    df, meta = ler_relatorio(ARQUIVOS_FONTE["solicitacoes"], config["aba"], COLUNAS_SOLICITACOES)
    df = _padronizar(df, CAMPOS_SOLICITACOES, config["planilha"], ["numero_solicitacao", "pn", "projeto", "status"], inconsistencias)
    df["quantidade"] = pd.to_numeric(df["quantidade"], errors="coerce")
    df = _completar_categoria(df, mapa, config["planilha"], inconsistencias)

    for campo in ("data_criacao", "ultima_atualizacao"):
        original = df[campo]
        convertido = pd.to_datetime(original, format="%d/%m/%Y %H:%M", errors="coerce")
        # Data já vinda como data do Excel, ou só a data (sem hora).
        convertido = convertido.fillna(pd.to_datetime(original, format="%d/%m/%Y", errors="coerce"))
        ja_data = original.map(lambda v: isinstance(v, (datetime, pd.Timestamp)))
        convertido[ja_data] = pd.to_datetime(original[ja_data])
        falhas = convertido.isna() & original.notna()
        if falhas.any():
            inconsistencias.append(
                f"{config['planilha']}: {int(falhas.sum())} valor(es) de '{campo}' fora do formato "
                "DD/MM/AAAA HH:MM — ficaram vazios."
            )
        df[campo] = convertido
    datas = df["data_criacao"].dropna()
    if len(datas):
        meta["periodo"] = f"{datas.min():%d/%m/%Y} a {datas.max():%d/%m/%Y}"
    return df, meta


EXTRATORES = {"consumo": _extrair_consumo, "estoque": _extrair_estoque, "solicitacoes": _extrair_solicitacoes}
ABAS_TRATADO = {"consumo": "Consumo", "estoque": "Estoque", "solicitacoes": "Solicitacoes"}


def _anterior(chave):
    """Última versão boa já tratada (se o relatório novo de uma fonte não
    puder ser lido, ela continua no site em vez de derrubar as outras)."""
    destino = DADOS_TRATADOS / "base_tpjl_extras.xlsx"
    df = pd.read_excel(destino, sheet_name=ABAS_TRATADO[chave], dtype={"pn": str})
    meta = {}
    try:
        antigo = pd.read_excel(destino, sheet_name="Meta", dtype=str).fillna("")
        linha = antigo[antigo["fonte"] == chave]
        if len(linha):
            meta = linha.iloc[0].to_dict()
    except Exception:
        pass
    return df, meta


def extrair():
    inconsistencias = []
    mapa = carregar_mapa_categorias()
    dados, metas = {}, {}
    for chave, extrator in EXTRATORES.items():
        try:
            dados[chave], metas[chave] = extrator(inconsistencias, mapa)
            origem = _arquivo_origem(chave)
            metas[chave]["arquivo"] = origem.read_text().strip() if origem.exists() else ARQUIVOS_FONTE[chave].name
        except Exception as e:
            inconsistencias.append(f"{chave}: relatório não lido ({e}) — mantida a versão anterior já tratada.")
            dados[chave], metas[chave] = _anterior(chave)
            metas[chave]["erro"] = str(e)
    return dados, inconsistencias, metas


def _tabela_meta(dados, metas):
    linhas = []
    for chave in EXTRATORES:
        m = dict(metas.get(chave) or {})
        m["fonte"] = chave
        m["linhas"] = len(dados[chave])
        linhas.append(m)
    colunas = ["fonte", "arquivo", "obtido_em", "obtido_em_utc", "filtros", "periodo", "formato", "linhas", "drive_modificado", "erro"]
    meta = pd.DataFrame(linhas)
    for c in colunas:
        if c not in meta.columns:
            meta[c] = ""
    return meta[colunas].fillna("")


def main():
    DADOS_TRATADOS.mkdir(parents=True, exist_ok=True)
    dados, inconsistencias, metas = extrair()
    for chave, m in (_DRIVE_MODIFICADO or {}).items():
        metas.setdefault(chave, {})["drive_modificado"] = m

    destino = DADOS_TRATADOS / "base_tpjl_extras.xlsx"
    with caminho_temporario(destino) as tmp:
        with pd.ExcelWriter(tmp) as writer:
            for chave, aba in ABAS_TRATADO.items():
                dados[chave].to_excel(writer, index=False, sheet_name=aba)
            _tabela_meta(dados, metas).to_excel(writer, index=False, sheet_name="Meta")

    registrar_log(
        nome_execucao="extrair_tpjl_extras",
        arquivos_lidos=[str(c) for c in ARQUIVOS_FONTE.values()],
        arquivos_gerados=[str(destino)],
        inconsistencias=inconsistencias,
    )

    for chave, df in dados.items():
        print(f"{chave}: {len(df)} linha(s) válida(s) -> {destino} (aba {chave.capitalize()})")
    if inconsistencias:
        print(f"{len(inconsistencias)} inconsistência(s) encontrada(s), ver log em 06_Logs/.")

    return dados


def _registrar_historico_solicitacoes(df_solicitacoes):
    """Acrescenta o snapshot de hoje (1 linha por Nº Solicitação) — se já
    rodou hoje antes, substitui só as linhas de hoje (não duplica). Base pra
    barra temporal pedida pelo Wallace em 2026-07-14 ("opcao de rolagem ...
    buscando um historico e mostrando a evolucao"), mesmo componente já
    usado em MTA/TPJL (`projetos/components/evolucao.py`). Só existe
    história a partir do dia em que essa função passou a rodar."""
    hoje = horario.hoje_br().isoformat()
    novo = df_solicitacoes[COLUNAS_HISTORICO_SOLICITACOES].copy()
    novo["data_criacao"] = novo["data_criacao"].astype(str)
    novo["ultima_atualizacao"] = novo["ultima_atualizacao"].astype(str)
    novo.insert(0, "data_snapshot", hoje)

    if HISTORICO_SOLICITACOES.exists():
        historico = pd.read_csv(HISTORICO_SOLICITACOES)
        historico = historico[historico["data_snapshot"] != hoje]
        historico = pd.concat([historico, novo], ignore_index=True)
    else:
        historico = novo
    historico.to_csv(HISTORICO_SOLICITACOES, index=False)


PASTA_MIME = "application/vnd.google-apps.folder"
_DRIVE_MODIFICADO = {}


def _listar_com_subpastas(folder_id, profundidade=3):
    """Arquivos da pasta e das subpastas (em 18/11/2026 o consumo novo foi
    posto numa subpasta "JAN-NOV" dentro da pasta Consumo)."""
    arquivos = []
    for item in drive_sync.listar_pasta(folder_id):
        if item.get("mimeType") == PASTA_MIME:
            if profundidade > 0:
                arquivos.extend(_listar_com_subpastas(item["id"], profundidade - 1))
        else:
            arquivos.append(item)
    return arquivos


def _arquivo_mais_recente_da_pasta(folder_id, prefixos=None):
    """Retorna o metadado do arquivo com modifiedTime mais recente da pasta
    (subpastas incluídas) — Wallace sobe um arquivo novo (nome com
    timestamp) a cada atualização, nunca sobrescreve o mesmo ID (2026-07-16).
    Desde 11/2026 o SILOMS gera "relatorio-siloms-<tipo>-AAAAMMDD-HHMMSS.xlsx";
    o nome antigo "relatorio_<tipo>_*.xlsx" continua aceito."""
    arquivos = _listar_com_subpastas(folder_id)
    if not arquivos:
        raise RuntimeError(f"Nenhum arquivo encontrado na pasta {folder_id}.")
    # 2026-11-10: alguém pôs uma "Planilha nova" (Google) na pasta de solicitações em 08/09 e ela passou a ser
    # a "mais recente". Quando há arquivos com o nome padrão do relatório (prefixos), usa só eles.
    if prefixos:
        if isinstance(prefixos, str):
            prefixos = [prefixos]
        padrao = [a for a in arquivos if any(a["name"].lower().startswith(p.lower()) for p in prefixos)]
        if padrao:
            arquivos = padrao
    return max(arquivos, key=lambda a: a["modifiedTime"])


def atualizar_do_drive():
    """Busca a versão mais recente das 3 planilhas no Google Drive (o
    arquivo mais novo de cada subpasta — ver FONTES_EXTRAS), sobrescreve as
    cópias locais e reprocessa. Se uma falhar, as outras continuam sendo
    tentadas — qualquer falha marca status "erro" no estado. Ver
    00_Instrucoes/atualizacoes.md (raiz)."""
    erros = []
    metadados_por_fonte = {}
    for chave, config in cfg.FONTES_EXTRAS.items():
        try:
            mais_recente = _arquivo_mais_recente_da_pasta(
                config["drive_folder_id"], config.get("prefixos") or config.get("planilha"),
            )
            metadados_por_fonte[chave] = mais_recente
            _DRIVE_MODIFICADO[chave] = mais_recente["modifiedTime"]
            # 2026-11-10: a pasta de solicitações passou a ter planilha Google (não .xlsx); planilha nativa precisa de export.
            nativo = str(mais_recente.get("mimeType", "")).startswith("application/vnd.google-apps")
            conteudo = drive_sync.baixar_arquivo(mais_recente["id"], exportar_como=drive_sync.XLSX_MIME if nativo else None)
            ARQUIVOS_FONTE[chave].parent.mkdir(parents=True, exist_ok=True)
            ARQUIVOS_FONTE[chave].write_bytes(conteudo)
            _arquivo_origem(chave).write_text(mais_recente["name"] + "\n")
        except Exception as e:
            erros.append(f"{chave}: {e}")

    try:
        dados = main()
        _registrar_historico_solicitacoes(dados["solicitacoes"])
    except Exception as e:
        estado.atualizar_estado(ESTADO_ATUALIZACOES, "tpjl_extras", status="erro", last_error=str(e))
        raise

    total = sum(len(df) for df in dados.values())
    if erros:
        estado.atualizar_estado(
            ESTADO_ATUALIZACOES, "tpjl_extras", status="erro",
            last_error="; ".join(erros),
            local_updated_at=horario.agora_br().isoformat(),
            record_count=total,
        )
        raise RuntimeError("; ".join(erros))

    modificado_mais_recente = max(m["modifiedTime"] for m in metadados_por_fonte.values())
    estado.atualizar_estado(
        ESTADO_ATUALIZACOES, "tpjl_extras",
        remote_modified_time=modificado_mais_recente,
        local_updated_at=horario.agora_br().isoformat(),
        status="atualizado",
        record_count=total,
        record_count_consumo=len(dados["consumo"]),
        record_count_estoque=len(dados["estoque"]),
        record_count_solicitacoes=len(dados["solicitacoes"]),
        last_error=None,
    )
    return estado.obter_entrada(ESTADO_ATUALIZACOES, "tpjl_extras")


if __name__ == "__main__":
    import sys
    if "--atualizar-do-drive" in sys.argv:
        atualizar_do_drive()
    else:
        main()
