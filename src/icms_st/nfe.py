"""Leitura dos itens de XMLs de NF-e.

Regra de cálculo preservada do código original:
``valor_st_item = vBCST * (pICMSST / 100)``.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

NS = {"nfe": "http://www.portalfiscal.inf.br/nfe"}


@dataclass
class ItemNota:
    cnpj_destinatario: str
    codigo_produto: str
    numero_nf: str
    data_nf: str
    ncm: str
    descricao: str
    quantidade: float
    base_st_total: float
    valor_st_total: float
    valor_unitario: float
    ean: str = ""

    @property
    def codigo_normalizado(self) -> str:
        return normalizar_codigo(self.codigo_produto)


def normalizar_codigo(codigo: object) -> str:
    """Remove espaços e zeros à esquerda, como no código original."""
    texto = str(codigo).strip().lstrip("0")
    return texto or "0"


def normalizar_documento(documento: object) -> str:
    """Mantém apenas dígitos (usado para casar o destinatário da nota).

    Identificadores sem dígitos (como os fictícios da simulação) são
    mantidos em maiúsculas para continuar casando entre estoque e nota.
    """
    digitos = "".join(c for c in str(documento) if c.isdigit())
    if digitos:
        return digitos
    return "".join(c for c in str(documento).upper() if c.isalnum())


def _texto(elemento: ET.Element, caminho: str) -> str | None:
    encontrado = elemento.find(caminho, NS)
    if encontrado is None or encontrado.text is None:
        return None
    return encontrado.text.strip()


def _numero(elemento: ET.Element, caminho: str) -> float:
    texto = _texto(elemento, caminho)
    if texto is None:
        return 0.0
    try:
        return float(texto)
    except ValueError:
        logger.warning("Valor numérico inválido em %s: %r", caminho, texto)
        return 0.0


def extrair_itens_pasta(
    pasta: str | Path | None,
    chaves_processadas: set[str] | None = None,
) -> list[ItemNota]:
    """Extrai os itens de todos os XMLs de uma pasta, sem duplicar notas.

    ``chaves_processadas`` pode ser compartilhado entre pastas para que a
    mesma nota não entre duas vezes quando aparece em mais de um diretório
    (comportamento da versão final do código original).
    """
    if pasta is None:
        return []
    pasta = Path(pasta)
    if not pasta.exists():
        logger.warning("Pasta de XMLs não encontrada: %s", pasta)
        return []

    if chaves_processadas is None:
        chaves_processadas = set()

    itens: list[ItemNota] = []
    arquivos_lidos = 0
    arquivos_ignorados = 0

    for caminho in sorted(pasta.rglob("*.xml")):
        try:
            raiz = ET.parse(caminho).getroot()
        except ET.ParseError:
            arquivos_ignorados += 1
            logger.warning("XML inválido ignorado: %s", caminho.name)
            continue

        inf_nfe = raiz.find(".//nfe:infNFe", NS)
        chave = inf_nfe.attrib.get("Id", caminho.name) if inf_nfe is not None else caminho.name
        if chave in chaves_processadas:
            continue
        chaves_processadas.add(chave)

        numero_nf = _texto(raiz, ".//nfe:ide/nfe:nNF")
        data_nf = (_texto(raiz, ".//nfe:ide/nfe:dhEmi") or "")[:10]
        cnpj = _texto(raiz, ".//nfe:dest/nfe:CNPJ")
        if numero_nf is None or cnpj is None:
            arquivos_ignorados += 1
            logger.warning("Nota sem número ou destinatário ignorada: %s", caminho.name)
            continue

        arquivos_lidos += 1
        for det in raiz.findall(".//nfe:det", NS):
            codigo = _texto(det, ".//nfe:prod/nfe:cProd")
            if codigo is None:
                continue
            base_st = _numero(det, ".//nfe:vBCST")
            aliquota_st = _numero(det, ".//nfe:pICMSST")
            itens.append(
                ItemNota(
                    cnpj_destinatario=normalizar_documento(cnpj),
                    codigo_produto=codigo,
                    numero_nf=numero_nf,
                    data_nf=data_nf,
                    ncm=_texto(det, ".//nfe:prod/nfe:NCM") or "",
                    descricao=_texto(det, ".//nfe:prod/nfe:xProd") or "",
                    quantidade=_numero(det, ".//nfe:prod/nfe:qCom"),
                    base_st_total=base_st,
                    valor_st_total=base_st * (aliquota_st / 100),
                    valor_unitario=_numero(det, ".//nfe:prod/nfe:vUnCom"),
                    ean=_texto(det, ".//nfe:prod/nfe:cEAN") or "",
                )
            )

    logger.info(
        "Pasta %s: %d notas lidas, %d itens, %d arquivos ignorados",
        pasta,
        arquivos_lidos,
        len(itens),
        arquivos_ignorados,
    )
    return itens
