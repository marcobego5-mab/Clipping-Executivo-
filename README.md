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
