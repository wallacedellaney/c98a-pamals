"""Lê os relatórios diários de disponibilidade (texto colado do WhatsApp/SILOMS,
salvo em .txt) de 01_Bases_Originais/Disponibilidade_Diaria/ e gera
02_Dados_Tratados/base_disponibilidade_diaria.xlsx.

Formato de origem (ver 00_Instrucoes/disponibilidade_diaria.md):
* Título: "*C-98 - DD/MM/AAAA*"
* Resumo: "XX D / XX M" seguido de "(XX DI / XX DO / XX II / XX IN / XX ITR / [XX IT /] XX IS / XX IP)"
  — o grupo "IT" (indisponível por instrumentação) é opcional: só passou a
  aparecer nos relatórios a partir de 2026-08-25.
* "*Previsão até o final do dia: XX D / XX M*"
* "*Previsão de disponibilidade semanal*" com blocos "*Disponíveis:* XX" e
  "*Montadas:* XX", cada um seguido de uma linha "- matricula, matricula, ..."
  com as aeronaves que entram nessa previsão.
* "*Esforço Aéreo*" / "Anual: HH:MM:SS / HH:MM:SS / XX,XX%"
* "*Motores disponíveis: XX*"
* Um bloco por unidade: linha "*NOME DA UNIDADE*" seguida de linhas
  "[ ] MATRICULA - SITUACAO - ocorrência (opcional) - DPE: ... (opcional)"

Cada aeronave DENTRO de uma unidade tem uma situação (DI, DO, II, IN, ITR, IS,
IP — ver 00_Instrucoes/disponibilidade_diaria.md para o significado de cada
uma). O relatório não informa "montada" por aeronave individualmente (só o
total M da frota) — por isso a tabela Aeronaves não tem essa coluna; ver
instruções.
"""

import re
from datetime import date, timedelta

import pandas as pd

from common import BASES_ORIGINAIS, DADOS_TRATADOS, ESTADO_ATUALIZACOES, registrar_log
from shared import drive_sync, estado, horario, trello_sync
from shared.escrita_atomica import caminho_temporario

PASTA_ORIGEM = BASES_ORIGINAIS / "Disponibilidade_Diaria"

# Card piloto no Trello (quadro VEE ONE > lista "Avisos Automáticos") — recebe
# um comentário só quando o relatório mais recente muda de verdade (não a
# cada execução do agendamento). Ver shared/trello_sync.py.
CARD_TRELLO_DISPONIBILIDADE = "Wjm3747m"

# Ver 00_Instrucoes/disponibilidade_diaria.md — pasta "Atualização de
# Disponibilidade" → ano → mês (nome do mês muda todo mês, tem que buscar
# de novo) → um Google Doc por dia.
PASTA_RAIZ_DRIVE_ID = "1JLrUGunWo5ABsR3WuYo88b2WD4QWoxNH"
RE_NOME_DOC = re.compile(r"Disponibilidade\s+(\d{2})/(\d{2})")
RE_NOME_ARQUIVO = re.compile(r"^Disponibilidade_(\d{2})_(\d{2})_(\d{4})\.txt$")

RE_TITULO = re.compile(r"^\*?C-98\s*-\s*(\d{2}/\d{2}/\d{4})\*?$")
RE_RESUMO_DM = re.compile(r"^(\d+)\s*D\s*/\s*(\d+)\s*M$")
# Parênteses com a contagem por código (ex.: "(14 DI / 02 DO / 04 II / 00 ITR / 01 IN / 06 IS / 03 IP)").
# A ORDEM dos códigos dentro dos parênteses varia na fonte — achado em 2026-09-23 no backfill
# histórico (desde 10/02/2025): relatórios de boa parte de 2025 e início de 2026 trazem "ITR"
# antes de "IN" (regex antiga, posicional, exigia IN antes de ITR e dava 0 em tudo pra esses
# dias). Por isso agora casamos cada código pelo NOME (qualquer ordem, "IT" sempre opcional —
# só existe desde 2026-08-25), não por posição.
RE_CODIGOS = re.compile(r"^\(([^()]+)\)$")
RE_CODIGO_ITEM = re.compile(r"(\d+)\s*(DI|DO|II|IN|ITR|IT|IS|IP|AD)\b")
RE_PREVISAO_FIM_DIA = re.compile(r"^\*?Previsão até o final do dia:\*?\s*(\d+)\s*D\s*/\s*(\d+)\s*M\*?$")
RE_DISPONIVEIS_SEMANA = re.compile(r"^\*?Disponíveis:\*?\s*(\d+)$")
RE_MONTADAS_SEMANA = re.compile(r"^\*?Montadas:\*?\s*(\d+)$")
RE_ESFORCO = re.compile(r"^Anual:\s*([\d:]+)\s*/\s*([\d:]+)\s*/\s*([\d,]+)%$")
RE_MOTORES = re.compile(r"^\*?Motores disponíveis:\*?\s*(\d+)\*?$")
RE_LISTA_MATRICULAS = re.compile(r"^[\d,\s.]*\d[\d,\s.]*$")
RE_UNIDADE = re.compile(r"^\*([^*]+)\*$")
RE_AERONAVE = re.compile(r"^\[\s?\]\s*(\d{3,4})\s*-\s*([A-Z]{1,3})(?:\s*-\s*(.*))?$")
RE_DPE_SPLIT = re.compile(r"\s*-\s*DPE\s*:\s*", re.IGNORECASE)
RE_DATA_COMPLETA = re.compile(r"^(\d{2})/(\d{2})/(\d{4})")
RE_DATA_CURTA = re.compile(r"^(\d{2})/(\d{2})$")
RE_DATA_ANO_CURTO = re.compile(r"^(\d{2})/(\d{2})/(\d{2})$")

TITULOS_CONHECIDOS = {"RESUMO:", "Disponibilidade", "Previsão de disponibilidade semanal", "Esforço Aéreo"}


def _data_sem_ano(dia, mes, referencia):
    """Ano mais próximo do relatório: "10/01" num relatório de dezembro é do ano
    seguinte, e "28/12" num relatório de janeiro é do ano anterior."""
    data = date(referencia.year, mes, dia)
    if referencia - data > timedelta(days=180):
        return date(referencia.year + 1, mes, dia)
    if data - referencia > timedelta(days=180):
        return date(referencia.year - 1, mes, dia)
    return data


def _parse_dpe(texto, referencia):
    """Tenta achar uma data concreta (DD/MM, DD/MM/AA ou DD/MM/AAAA) no texto do DPE.
    Se não achar, retorna (None, texto) — condição em texto livre, sem inventar data."""
    if not texto:
        return None, None
    # O relatório sempre termina a linha da aeronave com ponto final (ex.:
    # "DPE: 28/07.") — sem tirar esse ponto, RE_DATA_CURTA (que exige fim de
    # string logo após os dígitos) nunca batia, e NENHUMA data de DPE real
    # do relatório era reconhecida (bug real visto em 2026-07-27: Wallace
    # notou que a "Previsão de situação — próximos 7 dias" ficava idêntica
    # a semana inteira — causa era essa: toda aeronave indisponível caía no
    # fallback de +14 dias em vez da DPE real, porque `dpe_data` sempre
    # vinha vazio mesmo quando o relatório tinha a data escrita).
    texto_limpo = texto.strip().rstrip(".")
    m = RE_DATA_COMPLETA.match(texto_limpo)
    if m:
        d, mth, y = m.groups()
        try:
            return date(int(y), int(mth), int(d)), texto
        except ValueError:
            return None, texto
    m = RE_DATA_ANO_CURTO.match(texto_limpo)
    if m:
        d, mth, y = m.groups()
        try:
            return date(2000 + int(y), int(mth), int(d)), texto
        except ValueError:
            return None, texto
    m = RE_DATA_CURTA.match(texto_limpo)
    if m:
        d, mth = m.groups()
        try:
            return _data_sem_ano(int(d), int(mth), referencia), texto
        except ValueError:
            return None, texto
    return None, texto


def _parse_lista_matriculas(linha):
    if not linha:
        return []
    linha = linha.lstrip("-").strip().rstrip(".")
    return [m.strip() for m in linha.split(",") if m.strip()]


def resumo_visto_flag(resumo):
    return ["resumo"] if "motores_disponiveis" in resumo else []


def resolver_data_referencia(caminho, data_titulo):
    """Usa a data do nome do documento quando o título interno estiver atrasado.

    O nome é montado diretamente a partir do título do Google Doc no Drive.
    Assim, ele identifica o relatório diário; o texto interno pode ter ficado
    com a data do dia anterior por cópia do relatório anterior.
    """
    m = RE_NOME_ARQUIVO.match(caminho.name)
    if not m:
        return data_titulo, None
    dia, mes, ano = m.groups()
    data_arquivo = date(int(ano), int(mes), int(dia))
    if data_arquivo == data_titulo:
        return data_titulo, None
    aviso = (
        f"{caminho.name}: título informa {data_titulo:%d/%m/%Y}, mas o nome do documento informa "
        f"{data_arquivo:%d/%m/%Y}; usada a data do documento para não duplicar o histórico."
    )
    return data_arquivo, aviso


def parse_relatorio(caminho):
    linhas = [l.strip() for l in caminho.read_text(encoding="utf-8-sig").splitlines()]
    linhas = [l for l in linhas if l != ""]
    formato_plano = not any(l.startswith("*") for l in linhas)

    resumo = {}
    aeronaves = []
    unidade_atual = None
    i = 0
    while i < len(linhas):
        linha = linhas[i]

        m = RE_TITULO.match(linha)
        if m:
            d, mth, y = m.group(1).split("/")
            resumo["data_referencia"] = date(int(y), int(mth), int(d))
            i += 1
            continue

        m = RE_RESUMO_DM.match(linha)
        if m and "disponiveis_hoje" not in resumo:
            resumo["disponiveis_hoje"] = int(m.group(1))
            resumo["montadas_hoje"] = int(m.group(2))
            i += 1
            continue

        m = RE_CODIGOS.match(linha)
        if m:
            itens = {codigo: int(qtd) for qtd, codigo in RE_CODIGO_ITEM.findall(m.group(1))}
            if {"DI", "DO", "II", "IS", "IP"} <= itens.keys():
                resumo["di"] = itens.get("DI", 0)
                resumo["do_"] = itens.get("DO", 0)
                resumo["ii"] = itens.get("II", 0)
                resumo["in_"] = itens.get("IN", 0)
                resumo["itr"] = itens.get("ITR", 0)
                # "IT" (indisponível por instrumentação, atividade do IPEV) é um
                # código novo, só apareceu pela 1ª vez em 2026-08-25 — antes disso
                # o resumo nunca trazia esse grupo (ver 00_Instrucoes/disponibilidade_diaria.md).
                resumo["it"] = itens.get("IT", 0)
                resumo["is_"] = itens.get("IS", 0)
                resumo["ip"] = itens.get("IP", 0)
                resumo["ad"] = itens.get("AD", 0)
                i += 1
                continue

        m = RE_PREVISAO_FIM_DIA.match(linha)
        if m:
            resumo["previsao_fim_dia_disponiveis"] = int(m.group(1))
            resumo["previsao_fim_dia_montadas"] = int(m.group(2))
            i += 1
            continue

        m = RE_DISPONIVEIS_SEMANA.match(linha)
        if m:
            resumo["previsao_semana_disponiveis_qtd"] = int(m.group(1))
            prox = linhas[i + 1] if i + 1 < len(linhas) else ""
            if prox.startswith("-") or RE_LISTA_MATRICULAS.match(prox):
                resumo["previsao_semana_disponiveis_novas"] = ", ".join(_parse_lista_matriculas(prox))
                i += 2
                continue
            resumo["previsao_semana_disponiveis_novas"] = ""
            i += 1
            continue

        m = RE_MONTADAS_SEMANA.match(linha)
        if m:
            resumo["previsao_semana_montadas_qtd"] = int(m.group(1))
            prox = linhas[i + 1] if i + 1 < len(linhas) else ""
            if prox.startswith("-") or RE_LISTA_MATRICULAS.match(prox):
                resumo["previsao_semana_montadas_novas"] = ", ".join(_parse_lista_matriculas(prox))
                i += 2
                continue
            resumo["previsao_semana_montadas_novas"] = ""
            i += 1
            continue

        m = RE_ESFORCO.match(linha)
        if m:
            resumo["esforco_anual_previsto"] = m.group(1)
            resumo["esforco_anual_realizado"] = m.group(2)
            resumo["esforco_percentual"] = float(m.group(3).replace(",", "."))
            i += 1
            continue

        m = RE_MOTORES.match(linha)
        if m:
            resumo["motores_disponiveis"] = int(m.group(1))
            i += 1
            continue

        m = RE_AERONAVE.match(linha)
        if m and unidade_atual is not None:
            matricula, situacao, resto = m.groups()
            ocorrencia, dpe_texto = None, None
            if resto:
                partes = RE_DPE_SPLIT.split(resto, maxsplit=1)
                ocorrencia = partes[0].strip() or None
                if len(partes) > 1:
                    dpe_texto = partes[1].strip()
            dpe_data, dpe_condicao = _parse_dpe(dpe_texto, resumo["data_referencia"])
            aeronaves.append({
                "matricula": matricula,
                "unidade": unidade_atual,
                "situacao": situacao,
                "ocorrencia": ocorrencia,
                "dpe_data": dpe_data,
                "dpe_condicao": dpe_condicao if dpe_data is None else None,
                "dpe_texto_original": dpe_texto,
            })
            i += 1
            continue

        m = RE_UNIDADE.match(linha)
        if m and m.group(1) not in TITULOS_CONHECIDOS:
            unidade_atual = m.group(1)
            i += 1
            continue

        if (formato_plano and "resumo" in resumo_visto_flag(resumo) and linha not in TITULOS_CONHECIDOS
                and not any(c in linha for c in "[]():") and not linha.startswith("-")
                and not RE_LISTA_MATRICULAS.match(linha) and not linha.startswith("C-98")):
            unidade_atual = linha
            i += 1
            continue

        i += 1

    return resumo, aeronaves


def extrair():
    inconsistencias = []
    arquivos = sorted(PASTA_ORIGEM.glob("*.txt"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum relatório .txt encontrado em {PASTA_ORIGEM}")

    relatorios = []
    todas_aeronaves = []
    for caminho in arquivos:
        resumo, aeronaves = parse_relatorio(caminho)
        if "data_referencia" not in resumo:
            inconsistencias.append(f"{caminho.name}: não encontrei a data de referência (título).")
            continue
        data_referencia, aviso_data = resolver_data_referencia(caminho, resumo["data_referencia"])
        resumo["data_referencia"] = data_referencia
        if aviso_data:
            inconsistencias.append(aviso_data)
        resumo["arquivo"] = caminho.name
        relatorios.append(resumo)
        for a in aeronaves:
            a["data_referencia"] = resumo["data_referencia"]
        todas_aeronaves.extend(aeronaves)

    df_relatorios = pd.DataFrame(relatorios).sort_values("data_referencia").reset_index(drop=True)
    df_aeronaves = pd.DataFrame(todas_aeronaves).sort_values(["data_referencia", "unidade", "matricula"]).reset_index(drop=True)

    # soma de situações declaradas (DI+DO+II+IN+ITR+IS+IP) deve bater com a
    # quantidade de aeronaves listadas naquele relatório — checagem de
    # consistência (ver secao 31 do briefing).
    for _, rel in df_relatorios.iterrows():
        soma_codigos = rel[["di", "do_", "ii", "in_", "itr", "it", "is_", "ip", "ad"]].sum()
        qtd_listada = len(df_aeronaves[df_aeronaves["data_referencia"] == rel["data_referencia"]])
        if soma_codigos != qtd_listada:
            inconsistencias.append(
                f"{rel['arquivo']}: soma dos códigos ({soma_codigos}) != aeronaves listadas ({qtd_listada})."
            )

    return df_relatorios, df_aeronaves, inconsistencias


CODIGOS_SITUACAO = ["di", "do_", "ii", "in_", "itr", "it", "is_", "ip", "ad"]


def _avisar_trello_se_mudou(resumo_anterior, df_relatorios):
    """Posta um comentário no Trello só quando o relatório mais recente
    (maior data_referencia) muda de verdade em relação ao que já estava
    salvo. Nunca levanta exceção - uma falha aqui não pode derrubar a
    extração principal."""
    try:
        if df_relatorios.empty or resumo_anterior is None:
            return
        atual = df_relatorios.sort_values("data_referencia").iloc[-1]
        if atual.get("data_referencia") != resumo_anterior.get("data_referencia"):
            return  # relatório novo (dia seguinte) - não é "mudança", é fonte nova
        diferencas = [
            f"{codigo.rstrip('_').upper()} {resumo_anterior.get(codigo)}→{atual.get(codigo)}"
            for codigo in CODIGOS_SITUACAO
            if codigo in atual.index and codigo in resumo_anterior.index
            and atual.get(codigo) != resumo_anterior.get(codigo)
        ]
        if not diferencas:
            return
        data_str = atual["data_referencia"].strftime("%d/%m/%Y") if hasattr(atual["data_referencia"], "strftime") else str(atual["data_referencia"])
        texto = f"Disponibilidade Diária mudou ({data_str}): " + ", ".join(diferencas) + "."
        trello_sync.comentar_cartao(CARD_TRELLO_DISPONIBILIDADE, texto)
    except Exception:
        pass


def main():
    DADOS_TRATADOS.mkdir(parents=True, exist_ok=True)

    destino = DADOS_TRATADOS / "base_disponibilidade_diaria.xlsx"
    resumo_anterior = None
    if destino.exists():
        try:
            df_antigo = pd.read_excel(destino, sheet_name="Relatorios")
            if not df_antigo.empty:
                resumo_anterior = df_antigo.sort_values("data_referencia").iloc[-1]
        except Exception:
            resumo_anterior = None

    df_relatorios, df_aeronaves, inconsistencias = extrair()

    with caminho_temporario(destino) as tmp:
        with pd.ExcelWriter(tmp) as writer:
            df_relatorios.to_excel(writer, index=False, sheet_name="Relatorios")
            df_aeronaves.to_excel(writer, index=False, sheet_name="Aeronaves")

    _avisar_trello_se_mudou(resumo_anterior, df_relatorios)

    registrar_log(
        nome_execucao="extrair_disponibilidade_diaria",
        arquivos_lidos=[str(p) for p in sorted(PASTA_ORIGEM.glob("*.txt"))],
        arquivos_gerados=[str(destino)],
        inconsistencias=inconsistencias,
    )

    print(f"{len(df_relatorios)} relatório(s), {len(df_aeronaves)} aeronaves-linha -> {destino}")
    if inconsistencias:
        print(f"{len(inconsistencias)} inconsistência(s) encontrada(s), ver log em 06_Logs/.")

    return df_relatorios


def _achar_subpasta(pasta_id, prefixo):
    """Acha, dentro de `pasta_id`, a subpasta cujo nome começa com `prefixo`
    (ex.: prefixo="2026" acha a pasta do ano; prefixo="07 " acha "07 Julho").
    Se não achar por prefixo, cai pra maior nome em ordem alfabética (os
    nomes de ano/mês já ordenam certo como texto)."""
    filhos = drive_sync.listar_pasta(pasta_id)
    pastas = [f for f in filhos if f["mimeType"] == "application/vnd.google-apps.folder"]
    candidatos = [f for f in pastas if f["name"].strip().startswith(prefixo)]
    if candidatos:
        return candidatos[0]
    return sorted(pastas, key=lambda f: f["name"])[-1] if pastas else None


def atualizar_do_drive():
    """Busca o relatório diário mais recente ainda não salvo localmente,
    direto do Drive (sem eu precisar estar numa conversa) — ver
    00_Instrucoes/disponibilidade_diaria.md. Nunca sobrescreve relatório
    antigo; se não achar nada novo (ex.: fim de semana, ou relatório do dia
    ainda não publicado), não é erro — só não faz nada."""
    try:
        agora = horario.agora_br()
        pasta_ano = _achar_subpasta(PASTA_RAIZ_DRIVE_ID, str(agora.year))
        if pasta_ano is None:
            raise drive_sync.DriveSyncError(f"Pasta do ano {agora.year} não encontrada.")

        # O relatório do dia às vezes aparece direto na pasta do ANO, antes
        # de alguém criar/mover pra uma subpasta "MM Mês" (achado em
        # 2026-08-03: "Disponibilidade 03/08" sem existir ainda pasta "08
        # Agosto") — olhar sempre os filhos diretos do ano, além da
        # subpasta do mês (se já existir), mesmo princípio de sempre:
        # formato da fonte muda, não travar (ver Coordenadoria/CLAUDE.md).
        candidatos = list(drive_sync.listar_pasta(pasta_ano["id"]))
        pasta_mes = _achar_subpasta(pasta_ano["id"], f"{agora.month:02d} ")
        if pasta_mes is not None:
            candidatos.extend(drive_sync.listar_pasta(pasta_mes["id"]))

        docs = [(f, RE_NOME_DOC.search(f["name"])) for f in candidatos]
        docs = [(f, m) for f, m in docs if m]
        if not docs:
            # Mesmo sem relatório novo pra buscar, reprocessa o que já existe
            # localmente — garante que a planilha tratada nunca fique
            # desatualizada em relação aos .txt já salvos (bug corrigido em
            # 2026-07-08: essa função podia "achar que não tinha nada a
            # fazer" e nunca chamar main(), deixando o site desatualizado
            # mesmo com o relatório certo já salvo localmente).
            df_relatorios = main()
            estado.atualizar_estado(ESTADO_ATUALIZACOES, "disponibilidade_diaria",
                                     status="sem_novidade", last_error=None,
                                     local_updated_at=horario.agora_br().isoformat(),
                                     record_count=len(df_relatorios))
            return {"status": "sem_novidade", "motivo": "nenhum relatório na pasta do mês atual",
                    "record_count": len(df_relatorios)}

        # Ordena por (mês, dia) — não só dia — porque agora os candidatos
        # podem vir de pastas de meses diferentes (ano + subpasta do mês
        # atual) ao mesmo tempo; comparar só o dia faria "31" (de julho)
        # vencer errado "03" (de agosto).
        doc, m = max(docs, key=lambda par: (int(par[1].group(2)), int(par[1].group(1))))
        dia, mes = m.group(1), m.group(2)
        nome_local = f"Disponibilidade_{dia}_{mes}_{agora.year}.txt"
        caminho = PASTA_ORIGEM / nome_local

        novo = not caminho.exists()
        if novo:
            conteudo = drive_sync.baixar_arquivo(doc["id"], exportar_como=drive_sync.TEXTO_MIME)
            # utf-8-sig: o Google Docs exporta texto puro com um BOM no início,
            # que quebrava o parser (RE_TITULO não batia na 1ª linha) — descoberto
            # em 2026-07-07, na 1ª busca real feita por este caminho automático.
            texto = conteudo.decode("utf-8-sig") if isinstance(conteudo, bytes) else conteudo
            PASTA_ORIGEM.mkdir(parents=True, exist_ok=True)
            caminho.write_text(texto, encoding="utf-8")

        # Sempre reprocessa, novo ou não — ver comentário acima sobre o bug
        # de 2026-07-08 (planilha tratada podia ficar desatualizada mesmo
        # com o .txt certo já salvo).
        df_relatorios = main()

        if novo:
            estado.atualizar_estado(
                ESTADO_ATUALIZACOES, "disponibilidade_diaria",
                remote_modified_time=doc["modifiedTime"],
                local_updated_at=horario.agora_br().isoformat(),
                status="atualizado", record_count=len(df_relatorios), last_error=None,
            )
            return {"status": "atualizado", "arquivo": nome_local, "record_count": len(df_relatorios)}

        estado.atualizar_estado(ESTADO_ATUALIZACOES, "disponibilidade_diaria",
                                 status="sem_novidade", last_error=None,
                                 local_updated_at=horario.agora_br().isoformat(),
                                 record_count=len(df_relatorios))
        return {"status": "sem_novidade", "arquivo": nome_local, "record_count": len(df_relatorios)}
    except Exception as e:
        estado.atualizar_estado(ESTADO_ATUALIZACOES, "disponibilidade_diaria", status="erro", last_error=str(e))
        raise


if __name__ == "__main__":
    import sys
    if "--atualizar-do-drive" in sys.argv:
        print(atualizar_do_drive())
    else:
        main()
