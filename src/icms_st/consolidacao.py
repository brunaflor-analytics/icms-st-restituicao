"""Consolidações por loja/produto e conferência contra a base do fornecedor."""

from __future__ import annotations

import logging

import pandas as pd

logger = logging.getLogger(__name__)


def resumo_por_loja(detalhado: pd.DataFrame) -> pd.DataFrame:
    if detalhado.empty:
        return pd.DataFrame(columns=["Loja", "Valor_ICMS_ST_Recuperar", "Qtd_Auditada"])
    return (
        detalhado.groupby("Loja")
        .agg(
            Valor_ICMS_ST_Recuperar=("Valor_ICMS_ST_Recuperar", "sum"),
            Qtd_Auditada=("Qtd_Auditada", "sum"),
        )
        .reset_index()
        .sort_values("Loja")
    )


def consolidado_produtos(detalhado: pd.DataFrame) -> pd.DataFrame:
    if detalhado.empty:
        return detalhado.copy()
    return (
        detalhado.groupby(["Loja", "Código", "NCM", "Descricao"])
        .agg(
            Qtd_Auditada=("Qtd_Auditada", "sum"),
            Valor_Unit_Compra=("Valor_Unit_Compra", "mean"),
            Valor_Total_Compra=("Valor_Total_Compra", "sum"),
            vBCST_Proporcional=("vBCST_Proporcional", "sum"),
            Valor_ICMS_ST_Recuperar=("Valor_ICMS_ST_Recuperar", "sum"),
        )
        .reset_index()
    )


def conferir_divergencias(
    detalhado: pd.DataFrame,
    base_fornecedor: pd.DataFrame,
    coluna_nf_fornecedor: str,
    coluna_icms_fornecedor: str,
    tolerancia: float = 0.01,
) -> pd.DataFrame:
    """Compara o ST calculado por nota com o valor informado pelo fornecedor.

    Classificação preservada do código original: OK, valor divergente,
    nota ausente na base calculada ou nota ausente na base do fornecedor.
    """
    calculado = (
        detalhado.assign(**{"Número NF": detalhado["Número NF"].astype(str)})
        .groupby("Número NF", as_index=False)["Valor_ICMS_ST_Recuperar"]
        .sum()
        .rename(columns={"Número NF": "nr_nf", "Valor_ICMS_ST_Recuperar": "icms_calculado"})
    )
    fornecedor = base_fornecedor[[coluna_nf_fornecedor, coluna_icms_fornecedor]].copy()
    fornecedor.columns = ["nr_nf", "icms_fornecedor"]
    fornecedor["nr_nf"] = fornecedor["nr_nf"].astype(str)
    fornecedor = fornecedor.groupby("nr_nf", as_index=False)["icms_fornecedor"].sum()

    comparacao = pd.merge(fornecedor, calculado, on="nr_nf", how="outer")

    def classificar(linha: pd.Series) -> str:
        if pd.isna(linha["icms_calculado"]):
            return "NF ausente na base calculada"
        if pd.isna(linha["icms_fornecedor"]):
            return "NF ausente na base do fornecedor"
        if abs(linha["icms_fornecedor"] - linha["icms_calculado"]) < tolerancia:
            return "OK"
        return "Valor divergente"

    comparacao["status"] = comparacao.apply(classificar, axis=1)
    comparacao["diferenca"] = comparacao["icms_fornecedor"].fillna(0) - comparacao[
        "icms_calculado"
    ].fillna(0)
    logger.info(
        "Divergências: %s",
        comparacao["status"].value_counts().to_dict(),
    )
    return comparacao
