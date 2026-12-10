# Clipping-Executivo-
Sistema inteligente de notícias jornalísticas 

## Teste local do Clipping 2.0

A etapa 1 importa o SQLite legado em um banco isolado e gera um JSON técnico
reproduzível. Use a versão de Python em `.python-version`. O código usa apenas
a biblioteca padrão e roda sem rede.

```bash
scratch=$(mktemp -d)
python -m clipping_v2 import-legacy --legacy news.sqlite --state "$scratch/state.sqlite" > "$scratch/import.json"
snapshot=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshot_id"])' "$scratch/import.json")
python -m clipping_v2 replay --state "$scratch/state.sqlite" --snapshot "$snapshot" \
  --as-of 2026-12-10T08:26:01Z > "$scratch/replay.json"
python -m unittest discover -s tests -v
```

`replay` aceita um instante ISO 8601 com fuso e inclui registros cuja data de
publicação ou indexação seja anterior ou igual ao corte. O relatório mantém essas
datas em campos separados. Cada snapshot identifica o conteúdo e a versão do
catálogo usados na importação. Os testes de contagem usam o commit auditado,
disponível no histórico completo do Git. O catálogo inicial contém 46
integrações pendentes de homologação. Coleta HTTP e publicação fazem parte das
próximas etapas.

## Coleta de homologação

Para usar a CLI de coleta, prepare uma cópia do catálogo
`clipping_v2/sources.json` e marque como `approved` somente os feeds
homologados. Consulte [SOURCE_REVIEW.md](SOURCE_REVIEW.md) antes de ativar
fontes. Use um SQLite separado para os validadores HTTP e o cache.

```bash
python -m clipping_v2 collect --catalog /caminho/catalogo-homologacao.json \
  --state /caminho/feeds.sqlite --budget 60 --timeout 8
```

O relatório JSON diferencia verificação, itens aceitos e motivos de descarte.
`new_count` mede URLs ausentes da última resposta aceita da fonte. A CLI retorna
1 quando nenhuma fonte foi verificada. Esse código informa o resultado da
coleta técnica. A homologação depende de cobertura e frescor por editoria.
São feitas consultas sequenciais, com uma tentativa por feed em cada chamada,
timeout de rede e orçamento para iniciar consultas e ler o corpo. DNS e
operações de socket podem estender a duração além do orçamento.

Para 429 e outros HTTP transitórios, uma nova execução respeita o prazo de
`Retry-After` ou o backoff persistido. Restrições, URLs indisponíveis e
redirecionamentos exigem rever o endpoint. Após revisão de um endpoint que
manteve a mesma URL, use um novo banco de homologação para revalidá-lo.
