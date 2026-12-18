"""Segunda passada: recuperar faltantes casando o código com o fim do EAN.

No código original, parte dos produtos não casava pelo código interno da
nota, mas o código aparecia como sufixo do EAN (cEAN). Esta etapa varre
todos os itens das notas e procura esse sufixo para os itens que ficaram
sem XML na alocação principal, rateando o ST da mesma forma.
"""

from __future__ import annotations

import logging

import pandas as pd

from .nfe import ItemNota

logger = logging.getLogger(__name__)


def _candidatos_ean(itens: list[ItemNota], codigo: str) -> list[ItemNota]:
    candidatos = [
        item
        for item in itens
        if item.ean and item.ean.upper() != "SEM GTIN" and item.ean.endswith(codigo)
    ]
    candidatos.sort(key=lambda n: n.data_nf, reverse=True)  # mais recentes primeiro
    return candidatos


def recuperar_por_ean(
    faltantes: pd.DataFrame,
    notas_principal: list[ItemNota],
    notas_antigas: list[ItemNota] | None = None,
    ncms_periodo_antigo: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (recuperados no formato do detalhado, ainda faltantes)."""
    ncms_antigos = {str(n).strip() for n in (ncms_periodo_antigo or set())}
    recuperados: list[dict] = []
    ainda_faltantes: list[dict] = []

    if faltantes.empty:
        return pd.DataFrame(), faltantes

    for _, item in faltantes.iterrows():
        saldo = float(item["Qtd_Sem_XML"])
        codigo = str(item["Código"]).strip()
        # O código da planilha pode vir como número; o original normalizava
        # removendo a parte decimal antes de comparar com o fim do EAN.
        try:
            codigo = str(int(float(codigo)))
        except ValueError:
            pass
        if not codigo:
            continue

        fontes = [notas_principal]
        if str(item["NCM"]).strip() in ncms_antigos:
            fontes.append(notas_antigas or [])

        for fonte in fontes:
            for nota in _candidatos_ean(fonte, codigo):
                if saldo <= 0:
                    break
                if nota.quantidade <= 0:
                    continue
                quantidade_usada = min(nota.quantidade, saldo)
                fator = quantidade_usada / nota.quantidade
                recuperados.append(
                    {
                        "Loja": item["Loja"],
                        "Código": item["Código"],
                        "Número NF": nota.numero_nf,
                        "Data NF": nota.data_nf,
                        "NCM": nota.ncm,
                        "Descricao": nota.descricao,
                        "Qtd_Auditada": quantidade_usada,
                        "Valor_Unit_Compra": nota.valor_unitario,
                        "Valor_Total_Compra": nota.valor_unitario * quantidade_usada,
                        "vBCST_Proporcional": nota.base_st_total * fator,
                        "Valor_ICMS_ST_Recuperar": nota.valor_st_total * fator,
                    }
                )
                saldo -= quantidade_usada
            if saldo <= 0:
                break

        if saldo > 0:
            ainda_faltantes.append(
                {
                    "Loja": item["Loja"],
                    "Código": item["Código"],
                    "NCM": item["NCM"],
                    "Descricao": item["Descricao"],
                    "Qtd_Sem_XML": saldo,
                }
            )

    logger.info(
        "Recuperação por EAN: %d linhas recuperadas, %d itens ainda faltantes",
        len(recuperados),
        len(ainda_faltantes),
    )
    return pd.DataFrame(recuperados), pd.DataFrame(ainda_faltantes)
