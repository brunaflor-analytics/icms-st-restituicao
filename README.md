# Recuperação de ICMS-ST — alocação de estoque às notas de compra

Pipeline em Python que identifica, para cada item em estoque, quais notas
fiscais de compra (NF-e) lastreiam aquele estoque e quanto de ICMS-ST já
recolhido na compra pode ser restituído, com detalhamento por loja e por
nota e uma trilha de auditoria completa.

> **Dados:** este repositório não contém nenhum dado real. A demonstração
> roda com dados sintéticos gerados pelo próprio projeto. Os números do
> caso real citados abaixo são apenas os resultados já divulgados pela
> autora.

## O problema

Com a mudança da cobrança do ICMS-ST para o momento da venda, produtos
que já estavam em estoque tinham ICMS-ST recolhido na compra e passariam
a ser tributados de novo na venda. Quem tinha as notas de compra desses
produtos podia pedir restituição, mas dentro de uma janela curta
(3 meses). O desafio era, para uma rede com várias lojas:

1. cruzar o estoque atual de cada loja com milhares de XMLs de NF-e;
2. decidir quais notas lastreiam o estoque de cada produto;
3. ratear base de cálculo e valor de ICMS-ST quando só parte da nota
   corresponde ao estoque restante;
4. estimar o valor dos itens cuja nota não foi localizada;
5. entregar o resultado auditável por loja e por nota, dentro do prazo.

## A solução

- **Leitura de NF-e:** varre as pastas de XMLs, deduplica notas pela
  chave de acesso e extrai por item código, EAN, NCM, quantidade, preço,
  base de ST (`vBCST`) e alíquota (`pICMSST`). O ST do item é
  `vBCST × pICMSST / 100`.
- **Alocação:** para cada item de estoque, busca notas do mesmo
  destinatário e produto, das mais recentes para as mais antigas,
  consumindo o saldo e rateando base e ST pelo fator
  `quantidade usada / quantidade da nota`. Para NCMs específicos, uma
  segunda pasta com notas de período antigo entra como reserva.
- **Recuperação por EAN:** produtos que não casam pelo código interno
  são procurados pelo sufixo do EAN (`cEAN`) em todos os itens das notas.
- **Estimativa dos faltantes:** itens sem nota recebem estimativa com
  preço médio do produto (ou geral) e alíquota média de ST observada,
  separados do valor calculado para não misturar fato com estimativa.
- **Conferência:** comparação nota a nota contra a base do fornecedor,
  classificando OK, divergente e ausências dos dois lados.
- **Saídas:** consolidado com resumo por loja, consolidado por produto,
  detalhado por nota e estimativa sem XML, além de planilhas separadas
  por loja.

## Resultado do caso real

Demanda emergencial construída em cerca de duas semanas. A execução
completa rodava em menos de 5 minutos, localizou quase todas as notas
necessárias e viabilizou aproximadamente **R$ 2 milhões** em
restituição de ICMS-ST. Foi o primeiro código da autora; esta versão é
uma refatoração sanitizada, com a mesma lógica de cálculo, organizada em
módulos, com configuração externa, logging e testes.

## Como rodar a simulação

Requer Python 3.10+.

```bash
pip install -r requirements.txt
python simulacao/executar_simulacao.py
```

Isso gera dados fictícios em `dados_simulados/` (3 lojas inventadas,
produtos e notas simulados, incluindo nota duplicada, produto só
recuperável por EAN, produto sem nota e produto excluído) e as
planilhas de saída em `exemplos_saida/`, com um
`resumo_simulacao.json`. Todos os valores são inventados.

Testes das regras de cálculo:

```bash
python -m unittest discover -s tests -v
```

## Como rodar com dados próprios

Copie `config.example.json` para `config.json`, aponte para suas pastas
de XMLs e sua planilha de estoque (colunas `Loja`, `CNPJ`, `Codigo`,
`NCM`, `Descricao`, `Estoque`) e rode:

```bash
python src/icms_st/cli.py --config config.json
```

Caminhos também podem vir das variáveis de ambiente `ICMS_ST_PASTA_XMLS`,
`ICMS_ST_PASTA_XMLS_ANTIGA`, `ICMS_ST_ARQUIVO_ESTOQUE` e
`ICMS_ST_PASTA_SAIDA`. Códigos excluídos e NCMs do período antigo ficam
na configuração, nunca no código.

## Arquitetura

```
src/icms_st/
  config.py           configuração por JSON/variáveis de ambiente
  nfe.py              leitura e deduplicação dos XMLs de NF-e
  alocacao.py         alocação do estoque às notas + estimativa
  recuperacao_ean.py  segunda passada casando código com o fim do EAN
  consolidacao.py     resumos por loja/produto e divergências
  pipeline.py         orquestração e gravação das planilhas
  cli.py              interface de linha de comando
simulacao/            gerador de dados sintéticos + execução de demonstração
tests/                testes das regras de cálculo
exemplos_saida/       saídas da simulação (valores fictícios)
```

## Limitações conhecidas

- A alocação consome as notas mais recentes primeiro, como no processo
  original; outro critério (por exemplo, PEPS) mudaria quais notas
  lastreiam o estoque.
- A recuperação por EAN casa apenas pelo sufixo do EAN, sem conferir
  loja/destinatário nem controlar reuso da mesma nota entre lojas.
  Está preservada como no original e sinalizada para revisão.
- A estimativa dos itens sem nota é uma aproximação estatística e deve
  ser tratada separadamente do valor lastreado em nota.
- A conferência contra o fornecedor agrega por número de nota, sem
  detalhar divergências por produto dentro da mesma nota.

## Autoria e licença

Bruna Flor — [LinkedIn](https://www.linkedin.com/in/bruna-flor) ·
[GitHub](https://github.com/brunaflor-analytics)

Licença MIT (ver `LICENSE`), aguardando aprovação final da autora para
este repositório.
