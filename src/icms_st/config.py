"""Configuração do pipeline, sem caminhos ou identificadores fixos no código."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    """Parâmetros de uma execução.

    Os caminhos podem vir de um arquivo JSON (ver ``config.example.json``)
    ou de variáveis de ambiente ``ICMS_ST_*``, que têm prioridade.
    """

    pasta_xmls_principal: Path
    pasta_xmls_antiga: Path | None = None
    arquivo_estoque: Path | None = None
    pasta_saida: Path = Path("saida")
    codigos_excluidos: set[str] = field(default_factory=set)
    ncms_periodo_antigo: set[str] = field(default_factory=set)
    tolerancia_divergencia: float = 0.01

    @classmethod
    def de_arquivo(cls, caminho: str | Path) -> "Config":
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        return cls(
            pasta_xmls_principal=Path(
                os.environ.get("ICMS_ST_PASTA_XMLS", dados["pasta_xmls_principal"])
            ),
            pasta_xmls_antiga=(
                Path(os.environ["ICMS_ST_PASTA_XMLS_ANTIGA"])
                if os.environ.get("ICMS_ST_PASTA_XMLS_ANTIGA")
                else (Path(dados["pasta_xmls_antiga"]) if dados.get("pasta_xmls_antiga") else None)
            ),
            arquivo_estoque=(
                Path(os.environ["ICMS_ST_ARQUIVO_ESTOQUE"])
                if os.environ.get("ICMS_ST_ARQUIVO_ESTOQUE")
                else (Path(dados["arquivo_estoque"]) if dados.get("arquivo_estoque") else None)
            ),
            pasta_saida=Path(os.environ.get("ICMS_ST_PASTA_SAIDA", dados.get("pasta_saida", "saida"))),
            codigos_excluidos={str(c).strip() for c in dados.get("codigos_excluidos", [])},
            ncms_periodo_antigo={str(n).strip() for n in dados.get("ncms_periodo_antigo", [])},
            tolerancia_divergencia=float(dados.get("tolerancia_divergencia", 0.01)),
        )
