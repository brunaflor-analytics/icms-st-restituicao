"""Alocação do estoque às notas de compra e estimativa dos faltantes.

Lógica preservada do código original:

- para cada item de estoque, busca notas do mesmo destinatário e produto,
  das mais recentes para as mais antigas;
- consome o saldo de estoque nota a nota, rateando base e valor de
  ICMS-ST pelo fator ``quantidade_usada / quantidade_da_nota``;
- se sobrar saldo e o NCM estiver na lista permitida, repete a busca na
  pasta de notas do período antigo;
- o que continuar sem nota vira estimativa: preço médio do produto
  (ou preço médio geral) vezes a alíquota média de ST observada.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import pandas as pd

from .nfe import ItemNota, normalizar_codigo, normalizar_documento

logger = logging.getLogger(__name__)


@dataclass
class ItemEstoque:
    loja: str
    cnpj: str
    codigo: str
    ncm: str
    descricao: str
    estoque: float

    @property
    def codigo_normalizado(self) -> str:
        return normalizar_codigo(self.codigo)


def ler_estoque(caminho: str) -> list[ItemEstoque]:
    """Lê a planilha de estoque (colunas: Loja, CNPJ, Codigo, NCM, Descricao, Estoque)."""
    df = pd.read_excel(caminho, dtype=str).fillna("")
    obrigatorias = {"Loja", "CNPJ", "Codigo", "NCM", "Descricao", "Estoque"}
    faltando = obrigatorias - set(df.columns)
    if faltando:
        raise ValueError(f"Planilha de estoque sem as colunas: {sorted(faltando)}")

    itens = []
    for _, linha in df.iterrows():
        estoque_txt = str(linha["Estoque"]).replace(".", "").replace(",", ".")
        try:
            estoque = float(estoque_txt)
        except ValueError:
            estoque = 0.0
        itens.append(
            ItemEstoque(
                loja=str(linha["Loja"]).strip(),
                cnpj=normalizar_documento(linha["CNPJ"]),
                codigo=str(linha["Codigo"]).strip(),
                ncm=str(linha["NCM"]).strip(),
                descricao=str(linha["Descricao"]).strip(),
                estoque=estoque,
            )
        )
    logger.info("Estoque lido: %d itens", len(itens))
    return itens


def _indice_notas(itens: list[ItemNota]) -> dict[tuple[str, str], list[ItemNota]]:
    indice: dict[tuple[str, str], list[ItemNota]] = {}
    for item in itens:
        chave = (item.cnpj_destinatario, item.codigo_normalizado)
        indice.setdefault(chave, []).append(item)
    for notas in indice.values():
        notas.sort(key=lambda n: n.data_nf, reverse=True)  # mais recentes primeiro
    return indice


def _consumir_saldo(
    item: ItemEstoque,
    notas: list[ItemNota],
    saldo: float,
    detalhado: list[dict],
) -> float:
    for nota in notas:
        if saldo <= 0:
            break
        if nota.quantidade <= 0:
            continue
        quantidade_usada = min(nota.quantidade, saldo)
        fator = quantidade_usada / nota.quantidade
        detalhado.append(
            {
                "Loja": item.loja,
                "Código": item.codigo,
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
    return saldo


def alocar_estoque(
    estoque: list[ItemEstoque],
    notas_principal: list[ItemNota],
    notas_antigas: list[ItemNota] | None = None,
    codigos_excluidos: set[str] | None = None,
    ncms_periodo_antigo: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (detalhado por nota, faltantes sem XML)."""
    excluidos = {str(c).strip() for c in (codigos_excluidos or set())}
    ncms_antigos = {str(n).strip() for n in (ncms_periodo_antigo or set())}
    indice_principal = _indice_notas(notas_principal)
    indice_antigo = _indice_notas(notas_antigas or [])

    detalhado: list[dict] = []
    faltantes: list[dict] = []

    for item in estoque:
        if item.codigo in excluidos:
            continue
        saldo = float(item.estoque)
        chave = (item.cnpj, item.codigo_normalizado)
        saldo = _consumir_saldo(item, indice_principal.get(chave, []), saldo, detalhado)
        if saldo > 0 and item.ncm in ncms_antigos:
            saldo = _consumir_saldo(item, indice_antigo.get(chave, []), saldo, detalhado)
        if saldo > 0:
            faltantes.append(
                {
                    "Loja": item.loja,
                    "Código": item.codigo,
                    "NCM": item.ncm,
                    "Descricao": item.descricao,
                    "Qtd_Sem_XML": saldo,
                }
            )

    logger.info(
        "Alocação concluída: %d linhas detalhadas, %d itens faltantes",
        len(detalhado),
        len(faltantes),
    )
    return pd.DataFrame(detalhado), pd.DataFrame(faltantes)


def estimar_faltantes(detalhado: pd.DataFrame, faltantes: pd.DataFrame) -> pd.DataFrame:
    """Estima o ST dos itens sem nota, como no código original.

    Preço unitário estimado = média do produto nas notas encontradas
    (ou média geral). Alíquota média = ST total / compra total observados.
    """
    if faltantes.empty:
        return faltantes.assign(
            Valor_Unit_Estimado=pd.Series(dtype=float),
            ST_Estimado_Recuperar=pd.Series(dtype=float),
        )
    if detalhado.empty:
        logger.warning("Sem notas alocadas: estimativa dos faltantes fica zerada")
        resultado = faltantes.copy()
        resultado["Valor_Unit_Estimado"] = 0.0
        resultado["ST_Estimado_Recuperar"] = 0.0
        return resultado

    total_compra = detalhado["Valor_Total_Compra"].sum()
    total_st = detalhado["Valor_ICMS_ST_Recuperar"].sum()
    aliquota_media = total_st / total_compra if total_compra > 0 else 0.0
    precos_produto = detalhado.groupby("Código")["Valor_Unit_Compra"].mean()
    preco_medio_geral = detalhado["Valor_Unit_Compra"].mean()

    resultado = faltantes.copy()
    resultado["Valor_Unit_Estimado"] = (
        resultado["Código"].map(precos_produto).fillna(preco_medio_geral)
    )
    resultado["ST_Estimado_Recuperar"] = (
        resultado["Qtd_Sem_XML"] * resultado["Valor_Unit_Estimado"] * aliquota_media
    )
    return resultado
