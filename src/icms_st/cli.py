"""Interface de linha de comando: python -m icms_st.cli --config config.json"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from icms_st.config import Config  # noqa: E402
from icms_st.pipeline import executar  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Recuperação de ICMS-ST a partir de estoque e XMLs de NF-e")
    parser.add_argument("--config", default="config.json", help="Arquivo JSON de configuração")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    resultado = executar(Config.de_arquivo(args.config))
    total = resultado.detalhado["Valor_ICMS_ST_Recuperar"].sum() if not resultado.detalhado.empty else 0.0
    print(f"Linhas detalhadas: {len(resultado.detalhado)}")
    print(f"ICMS-ST a recuperar (calculado): R$ {total:,.2f}")
    print(f"Itens ainda sem XML: {len(resultado.estimativa_sem_xml)}")
    for arquivo in resultado.arquivos_gerados:
        print(f"Gerado: {arquivo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
