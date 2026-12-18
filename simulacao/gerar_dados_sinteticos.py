"""Gera dados 100% fictícios que imitam a estrutura do caso real.

Lojas, documentos, produtos, EANs, notas e valores são inventados.
Nenhum dado real é usado. A geração é determinística (sem aleatoriedade),
para a simulação produzir sempre o mesmo resultado.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

# NCM fictício usado para demonstrar a busca no período antigo.
NCM_PERIODO_ANTIGO = "33049990"
CODIGO_EXCLUIDO = "9999"

LOJAS = [
    ("Loja Alfa", "DOC-FICTICIO-ALFA"),
    ("Loja Beta", "DOC-FICTICIO-BETA"),
    ("Loja Gama", "DOC-FICTICIO-GAMA"),
]

# (código, descrição, NCM, preço unitário fictício)
PRODUTOS = [
    ("1001", "Produto fictício A", "33049910", 40.0),
    ("1002", "Produto fictício B", "33049910", 25.0),
    ("1003", "Produto fictício C (período antigo)", NCM_PERIODO_ANTIGO, 60.0),
    ("2001", "Produto fictício D (recuperável por EAN)", "33049910", 30.0),
    ("3001", "Produto fictício E (sem nota)", "33049910", 50.0),
    (CODIGO_EXCLUIDO, "Produto fictício excluído da análise", "33049910", 10.0),
]

ALIQUOTA_ST = 18.0  # % fictícia aplicada sobre a base nas notas simuladas


def _xml_nota(
    chave: str,
    numero: str,
    data: str,
    documento: str,
    itens: list[dict],
) -> str:
    dets = []
    for i, item in enumerate(itens, start=1):
        base_st = item["quantidade"] * item["preco"] * 1.4  # base fictícia com margem
        dets.append(
            f"""
    <det nItem="{i}">
      <prod>
        <cProd>{item['codigo']}</cProd>
        <cEAN>{item['ean']}</cEAN>
        <xProd>{item['descricao']}</xProd>
        <NCM>{item['ncm']}</NCM>
        <qCom>{item['quantidade']:.4f}</qCom>
        <vUnCom>{item['preco']:.4f}</vUnCom>
      </prod>
      <imposto>
        <ICMS>
          <ICMSST>
            <vBCST>{base_st:.2f}</vBCST>
            <pICMSST>{ALIQUOTA_ST:.2f}</pICMSST>
          </ICMSST>
        </ICMS>
      </imposto>
    </det>"""
        )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">
  <NFe>
    <infNFe Id="NFe{chave}">
      <ide>
        <nNF>{numero}</nNF>
        <dhEmi>{data}T10:00:00-03:00</dhEmi>
      </ide>
      <dest>
        <CNPJ>{documento}</CNPJ>
      </dest>{''.join(dets)}
    </infNFe>
  </NFe>
</nfeProc>
"""


def gerar(pasta_base: Path) -> dict:
    """Cria estoque.xlsx e as pastas de XMLs fictícios. Retorna os caminhos."""
    if pasta_base.exists():
        shutil.rmtree(pasta_base)
    pasta_principal = pasta_base / "xmls_principal"
    pasta_antiga = pasta_base / "xmls_periodo_antigo"
    pasta_principal.mkdir(parents=True)
    pasta_antiga.mkdir(parents=True)

    produtos = {codigo: (descricao, ncm, preco) for codigo, descricao, ncm, preco in PRODUTOS}

    def item(codigo: str, quantidade: float, codigo_nota: str | None = None) -> dict:
        descricao, ncm, preco = produtos[codigo]
        return {
            "codigo": codigo_nota or codigo,
            "ean": f"789000000{codigo}",
            "descricao": descricao,
            "ncm": ncm,
            "quantidade": quantidade,
            "preco": preco,
        }

    estoque = []
    contador_nota = 0

    def gravar_nota(pasta: Path, documento: str, data: str, itens: list[dict]) -> None:
        nonlocal contador_nota
        contador_nota += 1
        numero = str(900000 + contador_nota)
        chave = f"SIMULACAO{contador_nota:06d}"
        (pasta / f"nota_ficticia_{contador_nota:03d}.xml").write_text(
            _xml_nota(chave, numero, data, documento, itens), encoding="utf-8"
        )

    for indice_loja, (loja, documento) in enumerate(LOJAS):
        # Produto A: estoque coberto por duas notas recentes (rateio entre notas).
        estoque.append([loja, documento, "1001", produtos["1001"][1], produtos["1001"][0], 150])
        gravar_nota(pasta_principal, documento, "2025-03-10", [item("1001", 100)])
        gravar_nota(pasta_principal, documento, "2025-01-15", [item("1001", 100)])
        # Produto B: estoque menor que a nota (rateio proporcional da nota).
        estoque.append([loja, documento, "1002", produtos["1002"][1], produtos["1002"][0], 40])
        gravar_nota(pasta_principal, documento, "2025-02-20", [item("1002", 80)])
        # Produto C: só existe nota do período antigo, NCM permitido.
        estoque.append([loja, documento, "1003", produtos["1003"][1], produtos["1003"][0], 30])
        gravar_nota(pasta_antiga, documento, "2022-06-10", [item("1003", 50)])
        # Produto D: código interno da nota difere; só casa pelo fim do EAN.
        estoque.append([loja, documento, "2001", produtos["2001"][1], produtos["2001"][0], 25])
        gravar_nota(
            pasta_principal,
            documento,
            "2025-04-05",
            [item("2001", 25, codigo_nota=f"FORN{indice_loja}X")],
        )
        # Produto E: sem nota nenhuma, vai para a estimativa.
        estoque.append([loja, documento, "3001", produtos["3001"][1], produtos["3001"][0], 20])
        # Produto excluído pela configuração.
        estoque.append(
            [loja, documento, CODIGO_EXCLUIDO, produtos[CODIGO_EXCLUIDO][1], produtos[CODIGO_EXCLUIDO][0], 999]
        )

    # Nota duplicada (mesma chave em outro arquivo) para demonstrar a deduplicação.
    origem = next(pasta_principal.glob("nota_ficticia_001.xml"))
    shutil.copy(origem, pasta_principal / "nota_ficticia_duplicada.xml")

    arquivo_estoque = pasta_base / "estoque_ficticio.xlsx"
    pd.DataFrame(
        estoque, columns=["Loja", "CNPJ", "Codigo", "NCM", "Descricao", "Estoque"]
    ).to_excel(arquivo_estoque, index=False)

    return {
        "pasta_principal": pasta_principal,
        "pasta_antiga": pasta_antiga,
        "arquivo_estoque": arquivo_estoque,
    }
