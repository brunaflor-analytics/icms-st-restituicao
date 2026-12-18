"""Orquestra o fluxo completo e grava as planilhas de saída."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .alocacao import alocar_estoque, estimar_faltantes, ler_estoque
from .config import Config
from .consolidacao import consolidado_produtos, resumo_por_loja
from .nfe import extrair_itens_pasta
from .recuperacao_ean import recuperar_por_ean

logger = logging.getLogger(__name__)


@dataclass
class ResultadoPipeline:
    detalhado: pd.DataFrame
    resumo_lojas: pd.DataFrame
    consolidado: pd.DataFrame
    estimativa_sem_xml: pd.DataFrame
    arquivos_gerados: list[Path]


def _nome_aba_loja(loja: object) -> str:
    """Nome de aba válido no Excel a partir do nome da loja (máx. 31 caracteres)."""
    nome = re.sub(r"[\\/*?:\[\]]", "", str(loja)).strip()
    return (nome or "Loja")[:31]


def executar(config: Config) -> ResultadoPipeline:
    if config.arquivo_estoque is None:
        raise ValueError("Informe o arquivo de estoque na configuração")

    chaves: set[str] = set()
    notas_principal = extrair_itens_pasta(config.pasta_xmls_principal, chaves)
    notas_antigas = extrair_itens_pasta(config.pasta_xmls_antiga, chaves)
    estoque = ler_estoque(str(config.arquivo_estoque))

    detalhado, faltantes = alocar_estoque(
        estoque,
        notas_principal,
        notas_antigas,
        codigos_excluidos=config.codigos_excluidos,
        ncms_periodo_antigo=config.ncms_periodo_antigo,
    )

    # Segunda passada por EAN sobre o que ficou sem nota.
    recuperados, ainda_faltantes = recuperar_por_ean(
        faltantes,
        notas_principal,
        notas_antigas,
        ncms_periodo_antigo=config.ncms_periodo_antigo,
    )
    if not recuperados.empty:
        detalhado = pd.concat([detalhado, recuperados], ignore_index=True)

    estimativa = estimar_faltantes(detalhado, ainda_faltantes)
    resumo = resumo_por_loja(detalhado)
    consolidado = consolidado_produtos(detalhado)

    config.pasta_saida.mkdir(parents=True, exist_ok=True)
    arquivos: list[Path] = []

    consolidado_path = config.pasta_saida / "consolidado_icms_st.xlsx"
    with pd.ExcelWriter(consolidado_path, engine="openpyxl") as writer:
        resumo.to_excel(writer, sheet_name="Resumo_Lojas", index=False)
        consolidado.to_excel(writer, sheet_name="Consolidado_Produtos", index=False)
        detalhado.to_excel(writer, sheet_name="Detalhado_NFs", index=False)
        estimativa.to_excel(writer, sheet_name="Estimativa_Sem_XML", index=False)
    arquivos.append(consolidado_path)

    if not detalhado.empty:
        detalhado_path = config.pasta_saida / "detalhados_por_loja.xlsx"
        with pd.ExcelWriter(detalhado_path, engine="openpyxl") as writer:
            for loja in sorted(detalhado["Loja"].unique()):
                detalhado[detalhado["Loja"] == loja].to_excel(
                    writer, sheet_name=_nome_aba_loja(loja), index=False
                )
        arquivos.append(detalhado_path)

        consolidado_loja_path = config.pasta_saida / "consolidado_por_loja.xlsx"
        with pd.ExcelWriter(consolidado_loja_path, engine="openpyxl") as writer:
            resumo.to_excel(writer, sheet_name="Resumo_Geral", index=False)
            for loja in sorted(consolidado["Loja"].unique()):
                consolidado[consolidado["Loja"] == loja].to_excel(
                    writer, sheet_name=_nome_aba_loja(loja), index=False
                )
        arquivos.append(consolidado_loja_path)

    logger.info("Saídas geradas em %s: %s", config.pasta_saida, [a.name for a in arquivos])
    return ResultadoPipeline(
        detalhado=detalhado,
        resumo_lojas=resumo,
        consolidado=consolidado,
        estimativa_sem_xml=estimativa,
        arquivos_gerados=arquivos,
    )
