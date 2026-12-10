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

## Gerar e verificar uma edição de homologação

Em um dia útil do calendário de 2026–2027, use um diretório fora do checkout
para o estado, o site e os registros das execuções. Requer Linux com `flock`.

```bash
stage=$(mktemp -d)
scripts/staging.sh collect "$stage"
# A partir de 08h15 de Brasília:
scripts/staging.sh publish "$stage"
python3 -m http.server 3000 --bind 127.0.0.1 --directory "$stage/site"
# Em outro terminal, use a data civil da edição:
python3 -m clipping_v2.probe http://127.0.0.1:3000/ AAAA-MM-DD
```

A edição inicial cobre Política, Economia e Saúde, com links para manchetes
da Agência Brasil e Meta Selic do Banco Central. A janela começa no corte da
edição prevista anterior e termina às 08h00 de Brasília. O gate inicial requer
dois feeds verificados e duas editorias com notícias. O calendário aplica
feriados nacionais fixos e Sexta-feira da Paixão. Pontos facultativos e
feriados locais precisam de configuração antes da promoção. A execução antes
de 08h15, cobertura insuficiente e falhas de escrita preservam a página ativa.

### Rotina operacional

- Em um host já operado, agendar `collect` às 08h04, `publish` às 08h15
  e `reconcile` às 08h25 em `America/Sao_Paulo`. Passar a URL do site como
  terceiro argumento para verificar via HTTP após publicação. O script
  ignora dias não úteis e grava horário, SHA, saída e status em `runs/`.
  Um monitor independente deve verificar a URL e registrar a primeira
  resposta bem-sucedida, inclusive quando o agendador deixar de disparar.
- Guardar os manifestos de coleta por dez dias úteis e os resultados da sonda
  por 20 dias úteis para os critérios do [ROADMAP.md](ROADMAP.md). Ausência de
  sonda na janela conta como evidência insuficiente de pontualidade.
- Para um rollback deliberado, executar
  `python3 -m clipping_v2 rollback --site "$stage/site" --date AAAA-MM-DD`.
  A edição anterior precisa existir no arquivo local. Depois, verificar a URL
  e suspender a reconciliação até a decisão de retomar a edição mais recente.
- O workflow de amostra da branch `audit/clipping-executivo-2` produz
  artefatos privados ou públicos conforme a visibilidade do repositório.
  Ele usa permissões de leitura e não instala Pages nem agenda produção.

### Homologação persistente no GitHub

O workflow `.github/workflows/staging-pages.yml` só executa em
`marcobego5-mab/clipping-executivo-homologacao`. No repositório separado, a
branch padrão deve conter o workflow, `clipping_v2/`, `scripts/staging.sh` e
`.python-version`. Configurar Pages com origem **GitHub Actions**. O repositório
original não precisa de alteração na branch padrão ou nas configurações.

A primeira tentativa está marcada para 08h12 e a recuperação para 08h25 de
Brasília, de segunda a sexta. O calendário decide se o dia tem edição.
O job usa runner padrão, guarda evidências em artefatos por 60 dias, recupera
o checkpoint anterior e só promove uma edição com cobertura suficiente. A
sonda registra a resposta efetiva após o deploy. A latência de fila, deploy
e CDN pode ultrapassar 08h15.
