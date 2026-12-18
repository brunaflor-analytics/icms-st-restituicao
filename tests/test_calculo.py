"""Testes das regras de cálculo com dados sintéticos.

Rodar na raiz do repositório:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from icms_st.alocacao import ItemEstoque, alocar_estoque, estimar_faltantes
from icms_st.consolidacao import conferir_divergencias, resumo_por_loja
from icms_st.nfe import ItemNota
from icms_st.recuperacao_ean import recuperar_por_ean


def nota(
    codigo="1001",
    quantidade=100.0,
    base_st=5600.0,
    aliquota=18.0,
    preco=40.0,
    data="2025-03-10",
    numero="900001",
    ean="7890000001001",
    documento="DOC1",
    ncm="33049910",
):
    return ItemNota(
        cnpj_destinatario=documento,
        codigo_produto=codigo,
        numero_nf=numero,
        data_nf=data,
        ncm=ncm,
        descricao="Produto fictício",
        quantidade=quantidade,
        base_st_total=base_st,
        valor_st_total=base_st * (aliquota / 100),
        valor_unitario=preco,
        ean=ean,
    )


def estoque(codigo="1001", quantidade=150.0, ncm="33049910"):
    return ItemEstoque(
        loja="Loja Alfa",
        cnpj="DOC1",
        codigo=codigo,
        ncm=ncm,
        descricao="Produto fictício",
        estoque=quantidade,
    )


class TestAlocacao(unittest.TestCase):
    def test_rateio_proporcional_quando_estoque_menor_que_nota(self):
        detalhado, faltantes = alocar_estoque([estoque(quantidade=40)], [nota()])
        self.assertTrue(faltantes.empty)
        self.assertEqual(len(detalhado), 1)
        # 40 de 100 unidades: 40% da base e do ST da nota.
        self.assertAlmostEqual(detalhado.iloc[0]["vBCST_Proporcional"], 5600 * 0.4)
        self.assertAlmostEqual(
            detalhado.iloc[0]["Valor_ICMS_ST_Recuperar"], 5600 * 0.18 * 0.4
        )

    def test_consume_notas_mais_recentes_primeiro(self):
        antiga = nota(data="2025-01-15", numero="900002", preco=30.0)
        recente = nota(data="2025-03-10", numero="900001", preco=40.0)
        detalhado, _ = alocar_estoque([estoque(quantidade=150)], [antiga, recente])
        self.assertEqual(list(detalhado["Número NF"]), ["900001", "900002"])
        self.assertEqual(list(detalhado["Qtd_Auditada"]), [100.0, 50.0])

    def test_periodo_antigo_so_para_ncm_permitido(self):
        item = estoque(codigo="1003", quantidade=30, ncm="33049990")
        nota_antiga = nota(codigo="1003", data="2022-06-10", ncm="33049990")
        detalhado, faltantes = alocar_estoque(
            [item], [], [nota_antiga], ncms_periodo_antigo={"33049990"}
        )
        self.assertEqual(len(detalhado), 1)
        self.assertTrue(faltantes.empty)

        detalhado2, faltantes2 = alocar_estoque(
            [item], [], [nota_antiga], ncms_periodo_antigo=set()
        )
        self.assertTrue(detalhado2.empty)
        self.assertEqual(faltantes2.iloc[0]["Qtd_Sem_XML"], 30)

    def test_codigo_excluido_e_ignorado(self):
        detalhado, faltantes = alocar_estoque(
            [estoque(codigo="9999")], [nota(codigo="9999")], codigos_excluidos={"9999"}
        )
        self.assertTrue(detalhado.empty)
        self.assertTrue(faltantes.empty)

    def test_saldo_sem_nota_vira_faltante(self):
        _, faltantes = alocar_estoque([estoque(quantidade=250)], [nota()])
        self.assertEqual(faltantes.iloc[0]["Qtd_Sem_XML"], 150)


class TestEstimativa(unittest.TestCase):
    def test_estimativa_usa_preco_do_produto_e_aliquota_media(self):
        detalhado, faltantes = alocar_estoque(
            [estoque(quantidade=100), estoque(codigo="3001", quantidade=20)],
            [nota()],
        )
        estimativa = estimar_faltantes(detalhado, faltantes)
        # Sem nota do produto 3001: usa o preço médio geral (40).
        # Alíquota média = ST total / compra total = (5600*0.18) / (100*40).
        esperado = 20 * 40 * ((5600 * 0.18) / 4000)
        self.assertAlmostEqual(estimativa.iloc[0]["ST_Estimado_Recuperar"], esperado)


class TestRecuperacaoEan(unittest.TestCase):
    def test_casa_codigo_com_fim_do_ean(self):
        faltantes = pd.DataFrame(
            [
                {
                    "Loja": "Loja Alfa",
                    "Código": "2001",
                    "NCM": "33049910",
                    "Descricao": "Produto fictício D",
                    "Qtd_Sem_XML": 25.0,
                }
            ]
        )
        nota_ean = nota(
            codigo="FORNX", quantidade=25, preco=30.0, ean="7890000002001", numero="900010"
        )
        recuperados, ainda = recuperar_por_ean(faltantes, [nota_ean])
        self.assertEqual(len(recuperados), 1)
        self.assertTrue(ainda.empty)
        self.assertAlmostEqual(recuperados.iloc[0]["Qtd_Auditada"], 25.0)


class TestConsolidacaoEDivergencias(unittest.TestCase):
    def test_resumo_por_loja_soma_st(self):
        detalhado, _ = alocar_estoque([estoque(quantidade=100)], [nota()])
        resumo = resumo_por_loja(detalhado)
        self.assertAlmostEqual(
            resumo.iloc[0]["Valor_ICMS_ST_Recuperar"], 5600 * 0.18
        )

    def test_classificacao_de_divergencias(self):
        detalhado = pd.DataFrame(
            {
                "Número NF": ["1", "2", "3"],
                "Valor_ICMS_ST_Recuperar": [100.0, 100.0, 100.0],
            }
        )
        fornecedor = pd.DataFrame(
            {"nf": ["1", "2", "4"], "icms": [100.005, 90.0, 50.0]}
        )
        resultado = conferir_divergencias(detalhado, fornecedor, "nf", "icms")
        status = dict(zip(resultado["nr_nf"], resultado["status"]))
        self.assertEqual(status["1"], "OK")
        self.assertEqual(status["2"], "Valor divergente")
        self.assertEqual(status["3"], "NF ausente na base do fornecedor")
        self.assertEqual(status["4"], "NF ausente na base calculada")


if __name__ == "__main__":
    unittest.main()
