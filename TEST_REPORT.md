# Relatório de testes executados

Data UTC 10/12/2026. Repositório `marcobego5-mab/Clipping-Executivo-`, commit `8ec81668d5f7482d534db35c7e6fbb8276ddce73`, branch local `audit/clipping-executivo-2`. Python 3.12.14. Nenhum workflow novo foi disparado. O coletor foi executado em duas cópias descartáveis dos artefatos rastreados. A execução em rede fez apenas consultas públicas implementadas pelo protótipo.

| Teste executado | Procedimento | Resultado observado |
|---|---|---|
| Integridade do checkout | `git fsck --no-dangling`, `python3 -m json.tool latest.json`, SQLite somente leitura com `PRAGMA integrity_check` | Git e JSON saíram com 0; SQLite respondeu `ok`. Base de referência com 5.637 linhas. |
| Coleta em rede | `time python3 coletor.py >stdout.json` em cópia nova, com rede habilitada | Exit 0, 53,672 s (34,658 s user), corte 11:19:10 UTC. 29 OK, quatro vazias e 13 erros. Foram escritos 821 candidatos brutos e 816 grupos. Os 13 erros foram cinco 404, um 403, um 503 e seis erros de XML. A tabela de fontes no [AUDIT.md](AUDIT.md) inclui todos os resultados. |
| Rede inacessível | `python3 coletor.py >stdout.json` em cópia nova no sandbox sem acesso de rede | Exit 1. As 46 fontes responderam com `[Errno 1] Operation not permitted`. O novo JSON recebeu corte 11:19:04 UTC e incluiu 711 candidatos armazenados, 707 grupos. Os hashes do JSON e do SQLite mudaram mesmo com a falha. |
| Atom com `self` antes de `alternate` | Fixture com entrada titulada A, links absolutos e data atom `published` | Saiu a URL do feed, `https://example.org/feed`, em vez de `https://example.org/a`. |
| Atom apenas com `updated` | Fixture com link válido, `updated=2026-12-09T10:00:00Z` | Retornou `2026-12-09T10:00:00+00:00` como `published`. |
| Data sem fuso | Fixture RSS com URL válida e `pubDate=2026-12-09T10:00:00` | Zero itens, `empty`, sem motivo do descarte no status. |
| Data inválida em feed misto | Fixture RSS com dois itens válidos nos outros campos e datas `2026-12-09T10:00:00Z` e `invalid` | Um item, status `ok`, sem contador de rejeição. |
| Mesmo evento em português e inglês | `cluster()` sobre “Copom mantém Selic em 15% na última reunião do ano” e “Brazil central bank holds benchmark rate at 15%” | Dois grupos sem relacionados. |
| Fatos incompatíveis | `cluster()` sobre “Banco Central mantém a taxa de juros em 15 por cento nesta quarta-feira” e o mesmo título com 16 | Um grupo com um relacionado. Resultado reduzido ao título de 15 como representante. |
| Tema e região | `cluster()` sobre “Hospital recebe investimento estadual”, módulo inicial N4 | Módulo final N5. |
| Push concorrente | Repositório bare local, dois clones com base comum, commits divergentes em `main`. Push de B, seguido pelo push de A. | Segundo push rejeitado com `main -> main (fetch first)` e exit 1. Nenhum remoto externo. |
| Histórico de execução | API pública de runs do workflow com `per_page=100`; inspeção de jobs dos runs `48504540242` e `47326169651`; leitura do log do job `145018381978` | 90 runs de 03/12 11:46:15 UTC a 10/12 08:25:55 UTC. 85 agendados com sucesso, quatro pushes com sucesso, um push com falha. Na falha, `Collect` passou e `Persist public metadata` falhou em non-fast-forward. |
| URL pública do site | GET sem credencial na URL padrão e no endpoint de configuração do Pages | Ambos retornaram 404. Domínio próprio e configuração administrativa não verificados. |

## Reprodução

Executar a partir da raiz do checkout auditado. O modo em rede depende dos status e do conteúdo publicados pelas fontes no momento da execução. Repetir a verificação de indisponibilidade em ambiente sem egress, sem simular uma falha da produção.

```bash
tmp_dir=$(mktemp -d)
cp coletor.py news.sqlite latest.json "$tmp_dir"
(
  cd "$tmp_dir" || exit
  sha256sum latest.json news.sqlite
  time python3 coletor.py >stdout.json
  result=$?
  sha256sum latest.json news.sqlite
  exit "$result"
)
```

Os casos unitários usaram `unittest.mock.patch.object(coletor, 'get', return_value=xml.encode())` e chamaram `rss(('N2','fixture','https://example.org/feed'))`. Para os testes de agrupamento, os candidatos tinham URLs diferentes (`https://example.org/1` e `/2`), data `2026-12-09T10:00:00+00:00`, `date_kind='published'` e módulo inicial N2, exceto o caso de região. A reprodução de push usa apenas clones descartáveis; o erro foi comparado com o log real.

| Artefato | SHA-256 |
|---|---|
| Referência, latest.json | `6595292d714e6b1870ad5267ac6bdcb9ec7d78eabd2d37f8bdc480a1ecfbe45f` |
| Referência, news.sqlite | `33d9b092c3a58086fbcaa3b005301f1be3966aaaaa6673bb9df7fc9b204e8533` |
| Rede, latest.json | `6eea0cea5e747324c213186a1f0374ad9d50543a21deef911c5c2b76ed4fe0aa` |
| Rede, news.sqlite | `c7fc497a6af36e737be013f8549748615cfabe4d936f2d4b2b5047de822ea0c2` |
| Sem rede, latest.json | `9418ee51e40e64d6106f3f0d2cc9b1bfda7f28b8f1a07fe98ad42c2cd5384d14` |
| Sem rede, news.sqlite | `35b0be085f336c43719bfcdca7001dbcb7bc266fcde8ce0b103be45a93db5f58` |

O histórico de runs está acessível na [API do workflow](https://api.github.com/repos/marcobego5-mab/Clipping-Executivo-/actions/workflows/coleta.yml/runs?per_page=100). Evidências de passos nos jobs [145018381978](https://github.com/marcobego5-mab/Clipping-Executivo-/actions/runs/47326169651/job/145018381978) e [149006938882](https://github.com/marcobego5-mab/Clipping-Executivo-/actions/runs/48504540242/job/149006938882). Os horários de criação dos runs não identificam sozinhos qual expressão cron foi disparada, logo não permitem computar a latência individual de cada cron.

## Verificações pendentes para a implementação

Não houve teste de artigo integral, instalação ou benchmark dos componentes propostos, validação de uma edição em português ou deploy. As páginas das ferramentas citadas em ARCHITECTURE.md foram consultadas por HTTP com retorno 200. A viabilidade operacional e editorial depende dos testes do ROADMAP.md. As fixtures documentam falhas reproduzíveis do código atual, sem estimar precisão ou recall na produção.

## Etapa 1 — Isolamento e contratos

Em 10/12/2026 às 11h30 UTC, com Python 3.12.14, a suíte
`python3 -m unittest discover -s tests -v` passou em cinco testes (1,243 s).
A entrada dos testes foi o SQLite do commit de referência acima. Os testes
validaram o catálogo, a importação idempotente, o replay idêntico para o mesmo
corte em dois fusos, a proteção do banco de origem e o rollback após uma falha
SQL com inserções parciais.

Pela CLI, `import-legacy` e `replay` com corte
`2026-12-10T08:26:01Z` preservaram 5.637 linhas, sendo 4.968 com data de
publicação e 669 com data de indexação. O SHA-256 do JSON foi
`ddd1bd748f9706820b8963046bb64323b18a1d8ac5d2c3c957493fc2424b3eed`.
Duas importações em processos paralelos no mesmo destino vazio terminaram
com sucesso e emitiram JSON idêntico. O banco resultante tinha um snapshot,
46 fontes, 5.637 artigos e 5.637 observações. O diff do coletor, workflow e
artefatos legados contra `main` estava vazio. A CI de leitura foi adicionada
à branch local e ainda não teve execução remota.

## Etapa 2 — Coleta verificável

A suíte local executou 11 testes com Python 3.12.14, cobrindo os contratos
anteriores e RSS 2.0, Atom, RDF, datas inválidas, XML malformado, MIME,
limite de bytes, timeout, resposta condicional e HTTP 403/404/429/503 com
fixtures de transporte. A CLI também foi executada duas vezes contra um
servidor HTTP real no loopback com um feed RSS autorizado para o teste.
A primeira requisição recebeu 200 e registrou um item novo. A segunda
enviou `If-None-Match: "fixture-v1"`, recebeu 304 e registrou zero itens
novos e um item no cache.

A triagem de [SOURCE_REVIEW.md](SOURCE_REVIEW.md) usa os resultados da
auditoria anterior. Nesta etapa, a CLI não foi executada contra editores
externos. O período de dez dias úteis, a validação de termos e as metas de
cobertura continuam pendentes. O parser inicial usa a biblioteca padrão e
rejeita XML malformado explicitamente. A avaliação de Feedparser com feeds
reais continua como opção se a recuperação de XML for necessária.

## Homologação de uma edição real

Em 10/12/2026 a CLI iniciou a coleta às 12:20:43 UTC e verificou três dos
três feeds de homologação da Agência Brasil. Cada feed retornou dez itens,
sem registros descartados. A edição aplicou o corte de 11:00 UTC e
publicou 12 manchetes, quatro por editoria. O endpoint oficial SGS 432
forneceu Meta Selic de 13,75% a.a. para 09/12/2026. A edição estática foi
gravada às 12:21:32 UTC. O ID do manifesto foi
`8fc5950b081aeeca8ba85f3739cee54e65976b80df0f5144106199db7dfd0f5a`.

Às 12:22:01 UTC a sonda leu por HTTP a página inicial e confirmou o hash do
manifesto. A verificação registrou 4.021,72 segundos após 08h15 de Brasília.
A amostra foi iniciada manualmente após o horário alvo. O gateway de prévia
Cloud respondeu 401 ao acesso sem autenticação. A verificação funcional foi
feita no servidor HTTP interno. Links externos foram validados quanto ao
formato e domínio aprovado, sem requisições ao corpo das matérias.

`python3 -m unittest discover -s tests -v` executou 16 testes locais.
Os novos casos cobriram segunda-feira, feriado, atualização 304, cobertura
parcial, falha total, datas fora da janela, divergência de valores e
entidades, publicação antecipada, reprocessamento, falha de gravação e
rollback. A pontualidade de uma rotina agendada, os dez dias úteis de coleta,
os 20 dias úteis de publicação e a avaliação rotulada de deduplicação
continuam pendentes.

## Comparação editorial de 10/12/2026

Entrada exata do artefato `clipping-medicao-48548048131` (ID 16408160332).
A CLI confere o hash da coleção contra o manifesto da edição publicada e
reproduz a seleção anterior antes de calcular o comparativo. Dos 30 itens,
20 são aptos no recorte editorial. As fixtures contêm somente metadados.

```bash
fixture=tests/fixtures/editorial-2026-12-10
python3 -m clipping_v2.comparison --collection "$fixture/collection.json" \
  --original "$fixture/original.json" --output "$(mktemp -d)"
python3 -m unittest discover -s tests -v
```

Os 19 testes locais passaram. A pontuação por impacto é ordenada do maior
para o menor valor. Empates usam publicação mais recente e URL lexical.
O manifesto registra as razões e a posição dos grupos selecionados e
excluídos. O agrupamento editorial do pacote fiscal é um caso explícito,
limitado às duas URLs, às manchetes esperadas e à data verificada.
Outras manchetes usam a heurística existente com guardas de datas,
entidades e números. A pontuação e os agrupamentos ainda precisam de
avaliação editorial em amostras de outras datas e fontes.
