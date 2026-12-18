"""Roda o pipeline inteiro com dados sintéticos, de ponta a ponta.

Uso (na raiz do repositório):
    python simulacao/executar_simulacao.py

Gera os dados fictícios em ``dados_simulados/`` e as planilhas de saída
em ``exemplos_saida/``. Todos os valores são inventados.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "simulacao"))

from gerar_dados_sinteticos import CODIGO_EXCLUIDO, NCM_PERIODO_ANTIGO, gerar  # noqa: E402

from icms_st.config import Config  # noqa: E402
from icms_st.pipeline import executar  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    inicio = time.perf_counter()

    caminhos = gerar(RAIZ / "dados_simulados")
    config = Config(
        pasta_xmls_principal=caminhos["pasta_principal"],
        pasta_xmls_antiga=caminhos["pasta_antiga"],
        arquivo_estoque=caminhos["arquivo_estoque"],
        pasta_saida=RAIZ / "exemplos_saida",
        codigos_excluidos={CODIGO_EXCLUIDO},
        ncms_periodo_antigo={NCM_PERIODO_ANTIGO},
    )
    resultado = executar(config)
    duracao = time.perf_counter() - inicio

    total_st = (
        float(resultado.detalhado["Valor_ICMS_ST_Recuperar"].sum())
        if not resultado.detalhado.empty
        else 0.0
    )
    total_estimado = (
        float(resultado.estimativa_sem_xml["ST_Estimado_Recuperar"].sum())
        if not resultado.estimativa_sem_xml.empty
        else 0.0
    )
    resumo = {
        "aviso": "SIMULAÇÃO com dados fictícios. Nenhum valor é real.",
        "lojas_ficticias": int(resultado.resumo_lojas["Loja"].nunique()),
        "linhas_detalhadas": int(len(resultado.detalhado)),
        "itens_ainda_sem_xml": int(len(resultado.estimativa_sem_xml)),
        "icms_st_calculado_simulado": round(total_st, 2),
        "icms_st_estimado_sem_xml_simulado": round(total_estimado, 2),
        "duracao_segundos": round(duracao, 3),
        "arquivos_gerados": [a.name for a in resultado.arquivos_gerados],
    }
    (RAIZ / "exemplos_saida" / "resumo_simulacao.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
