# Auditoria do Clipping Executivo 2.0

**Diagnóstico:** o protótipo coleta candidatos, mas o repositório não contém uma edição executiva, controle editorial, publicação web ou verificação de entrega às 08h15. O código retorna sucesso quando uma única fonte tem itens aceitos. Esse critério deixa falhas persistentes de cobertura invisíveis no indicador do Actions.

## Escopo e evidências

Base `8ec81668d5f7482d534db35c7e6fbb8276ddce73`, em 10/12/2026. A árvore contém cinco arquivos: coletor Python (stdlib, sem manifesto ou versão fixada), um workflow, README de duas linhas, snapshot JSON e banco SQLite. Foram revisados os sete commits de código/configuração, 89 versões do JSON gerado e os metadados dos 90 runs do workflow retornados pela API. Para SQLite, foram conferidos esquema, integridade e agregados do snapshot de referência. Foram inspecionados os passos do run que gerou o snapshot e o log do único run com falha. Reproduções, horários, comandos e limites da verificação estão em [TEST_REPORT.md](TEST_REPORT.md).

| Classe | Evidência | Causa e efeito |
|---|---|---|
| Coleta e parsing | Execução ao vivo: 29 fontes OK, 4 vazias, 13 erros; Senado, Câmara e CNN SP falharam também no snapshot de referência. Fixtures de Atom selecionaram link `self` e gravaram `updated` como `published`. | Parser depende da primeira tag encontrada, não valida o tipo da resposta e trata defeitos de XML com substituição genérica de entidades. Itens descartados por falta de título, URL ou data não têm contadores separados. `empty` sozinho não distingue ausência de notícias de incompatibilidade. |
| Acesso | BMJ, Anvisa, Estadão, Fiocruz e Japan Times devolveram 404 no snapshot e na reprodução; Healthcare IT News devolveu 403 em ambos. IBGE passou de 403 no snapshot para erro de parsing local. GDELT passou de 429 para 503. | URLs definitivas e permissões de uso ainda precisam de validação. Status não prova paywall ou motivo do bloqueio. A política de retry só trata 429 e duas tentativas, sem HTTP-date em `Retry-After`, estado por fonte ou requisições condicionais. |
| Processamento | Snapshot: 828 candidatos brutos e 824 grupos; 19 grupos marcados como indexados. Fixture bilíngue gerou dois grupos para o mesmo evento; a troca de 15 por 16 no título gerou um grupo. | Identidade baseada em URL, título e similaridade de caracteres, sem entidades, datas ou proteção para números divergentes. O representante é a primeira ocorrência ordenada por data, sem prioridade de evidência. `INSERT OR IGNORE` descarta atualizações e proveniência adicional na mesma URL. |
| Qualidade editorial | 381 de 824 grupos em N2, 78 em E, quatro em N7 (publicações do Fed/ECB). Há manchetes inglesas, itens STAT+ e texto de serviço no feed de opinião. Na fixture, hospital em SP perde o módulo N4 e vira N5. | Temas e gênero são inferidos pelo feed e palavras do título. Não há extração de evidência, tradução, priorização executiva, verificação editorial ou indicadores estruturados. `seendate` é indexação; data de ingestão e data de publicação precisam de semânticas distintas. |
| Infraestrutura e disponibilidade | Bloqueio local de rede: 46 erros e exit 1, porém 707 grupos vindos da base foram escritos num novo `latest.json`. Workflow roda a persistência com `always()`. | Persistência acoplada à coleta permite publicar um snapshot recém-datado com dados antigos. Não há gate de frescor, cobertura ou atomicidade entre banco e JSON, nem separação de permissões para publicar. |
| Infraestrutura e concorrência | Run `47326169651`: coleta bem-sucedida, persistência recusada com `main -> main (fetch first)`. Reproduzido com dois clones locais. | Commit direto de arquivos gerados em `main` depende de HEAD inalterado. Grupo de concorrência de runs não protege contra atualizações externas. [Log do job](https://github.com/marcobego5-mab/Clipping-Executivo-/actions/runs/47326169651/job/145018381978) |
| Horário e publicação | Crons atuais `17 */2 * * *`, `0 11 * * 1-5`, `7 11 * * 1-5`. Em 09/12, não houve run iniciado entre 11h00 e 11h15 UTC. A URL padrão de Pages respondeu 404. | O workflow agenda coleta e publica apenas no Git. A janela móvel usa hora real do run, com 72 h na segunda e em editoriais, sem calendário civil de feriados ou corte fixo de edição. GitHub não garante início pontual. |

O snapshot de referência registra corte às 08:26:01 UTC e foi persistido às 08:27:32 UTC no run [48504540242](https://github.com/marcobego5-mab/Clipping-Executivo-/actions/runs/48504540242). SQLite passou em `PRAGMA integrity_check`, com 5.637 linhas (669 indexadas) e datas de 10/11 a 10/12/2026. Não há evidência de corrupção física. A base atual mistura unidade de artigo e atribuição de fonte, limitação semântica que uma migração deve preservar como informação de origem.

## Decisões sobre o legado

| Componente | Decisão | Fundamentação |
|---|---|---|
| Catálogo embutido, módulos N1–N7/E e metadados originais | Preservar como inventário inicial e migrar para configuração auditada | A taxonomia oferece um ponto de partida. Fontes permanentes exigem critérios de saúde e acesso, e artigos podem ter vários temas. |
| Python, SQLite, separação inicial `published/indexed` | Preservar com novo esquema e migração | Sem serviço de banco adicional. Datas e proveniência ganham campos próprios e importação versionada. |
| HTTP/XML artesanal e GDELT obrigatório | Substituir o parser após teste de fixtures; isolar GDELT como descoberta opcional | Falhas de ingestão e dependência direta de um endpoint instável. |
| Classificação e agrupamento atuais | Manter como referência de avaliação; reconstruir na linha de produção | A classificação binária e a distância de caracteres não atendem às distinções confirmadas nas fixtures. |
| Commit de arquivos gerados em `main` e lógica de sucesso | Reconstruir | Concorrência, falha de frescor e histórico binário crescem junto do código. |
| `latest.json` | Preservar consumidores durante a transição, com exportação compatível ou retirada acordada | O contrato atual é explicitamente de candidatos. A edição validada terá esquema e URL próprios. |
| Publicação, evidências, edição em português e indicadores | Construir | Ausentes no código auditado. |

## Fontes cadastradas

As contagens correspondem aos 89 snapshots **persistidos** em `main`. Um denominador menor indica que a fonte não aparece em todos os snapshots. Uma execução pode recarregar os mesmos itens, portanto frequência de OK mede aceitação pelo parser, não produção de conteúdo inédito. URLs e módulos são os do commit auditado. Nenhum teste de acesso ao corpo de matéria foi realizado.

| Módulo | Fonte | OK / vazio / erro no histórico | Snapshot de referência | Rede local |
|---|---|---:|---|---|
| N1 | [Agencia Brasil politica](https://agenciabrasil.ebc.com.br/rss/politica/feed.xml) | 89 / 0 / 0 | OK 10 | OK 10 |
| N1 | [G1 politica](https://g1.globo.com/rss/g1/politica/) | 1 / 88 / 0 | vazio | not well-formed (invalid token): line 1, column 0 |
| N2 | [BBC World](https://feeds.bbci.co.uk/news/world/rss.xml) | 89 / 0 / 0 | OK 39 | OK 37 |
| N2 | [Guardian World](https://www.theguardian.com/world/rss) | 89 / 0 / 0 | OK 45 | OK 45 |
| N3 | [G1 economia](https://g1.globo.com/rss/g1/economia/) | 1 / 88 / 0 | vazio | vazio |
| N4 | [G1 Sao Paulo](https://g1.globo.com/rss/g1/sao-paulo/) | 89 / 0 / 0 | OK 32 | not well-formed (invalid token): line 1, column 0 |
| N5 | [Agencia Brasil saude](https://agenciabrasil.ebc.com.br/rss/saude/feed.xml) | 89 / 0 / 0 | OK 10 | OK 10 |
| N5 | [WHO](https://www.who.int/rss-feeds/news-english.xml) | 87 / 0 / 2 | OK 83 | OK 83 |
| N6 | [BBC Science](https://feeds.bbci.co.uk/news/science_and_environment/rss.xml) | 89 / 0 / 0 | OK 40 | OK 42 |
| N6 | [MIT Technology Review](https://www.technologyreview.com/feed/) | 89 / 0 / 0 | OK 10 | OK 10 |
| N3 | [Agencia Brasil economia](https://agenciabrasil.ebc.com.br/rss/economia/feed.xml) | 89 / 0 / 0 | OK 10 | OK 10 |
| N1 | [G1 geral](https://g1.globo.com/rss/g1/) | 0 / 85 / 3 | vazio | vazio |
| N1 | [Agencia Brasil geral](https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml) | 88 / 0 / 0 | OK 10 | OK 10 |
| N1 | [Agencia Brasil justica](https://agenciabrasil.ebc.com.br/rss/justica/feed.xml) | 88 / 0 / 0 | OK 10 | OK 10 |
| N1 | [Senado](https://www12.senado.leg.br/noticias/feed) | 0 / 0 / 88 | mismatched tag: line 178, column 2 | mismatched tag: line 178, column 2 |
| N2 | [BBC Brasil](https://feeds.bbci.co.uk/portuguese/rss.xml) | 88 / 0 / 0 | OK 31 | OK 31 |
| N2 | [Al Jazeera](https://www.aljazeera.com/xml/rss/all.xml) | 88 / 0 / 0 | OK 25 | OK 25 |
| N2 | [France 24](https://www.france24.com/en/rss) | 85 / 0 / 3 | OK 24 | OK 24 |
| N2 | [DW](https://rss.dw.com/rdf/rss-en-all) | 88 / 0 / 0 | OK 147 | OK 147 |
| N2 | [SCMP](https://www.scmp.com/rss/91/feed) | 88 / 0 / 0 | OK 50 | OK 50 |
| N3 | [Guardian Business](https://www.theguardian.com/business/rss) | 88 / 0 / 0 | OK 20 | OK 40 |
| N3 | [BBC Business](https://feeds.bbci.co.uk/news/business/rss.xml) | 88 / 0 / 0 | OK 51 | OK 51 |
| N3 | [InfoMoney](https://www.infomoney.com.br/feed/) | 87 / 0 / 1 | OK 10 | OK 10 |
| N3 | [NeoFeed](https://neofeed.com.br/feed/) | 88 / 0 / 0 | OK 10 | OK 10 |
| N4 | [Agencia SP](https://www.agenciasp.sp.gov.br/feed/) | 88 / 0 / 0 | OK 10 | OK 10 |
| N5 | [STAT](https://www.statnews.com/feed/) | 88 / 0 / 0 | OK 20 | OK 20 |
| N5 | [BMJ](https://www.bmj.com/rss/current.xml) | 0 / 0 / 88 | HTTP 404: Not Found | HTTP 404: Not Found |
| N5 | [Ministerio da Saude](https://www.gov.br/saude/pt-br/assuntos/noticias/RSS) | 77 / 0 / 0 | OK 15 | OK 15 |
| N1 | [Camara](https://www.camara.leg.br/noticias/rss/) | 0 / 0 / 77 | syntax error: line 1, column 0 | syntax error: line 1, column 0 |
| N1 | [Poder360](https://www.poder360.com.br/feed/) | 77 / 0 / 0 | OK 10 | OK 10 |
| N4 | [CNN Brasil SP](https://www.cnnbrasil.com.br/tudo-sobre/sao-paulo/feed/) | 0 / 0 / 77 | not well-formed (invalid token): line 1, column 6151 | not well-formed (invalid token): line 1, column 6151 |
| N5 | [Anvisa](https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/RSS) | 0 / 0 / 77 | HTTP 404: Not Found | HTTP 404: Not Found |
| E | [Estadao editoriais](https://www.estadao.com.br/opiniao/rss/) | 0 / 0 / 77 | HTTP 404: Not Found | HTTP 404: Not Found |
| E | [Folha opiniao](https://feeds.folha.uol.com.br/opiniao/rss091.xml) | 76 / 0 / 1 | OK 100 | OK 100 |
| N5 | [Fierce Healthcare](https://www.fiercehealthcare.com/rss/xml) | 0 / 76 / 12 | vazio | vazio |
| N5 | [Healthcare IT News](https://www.healthcareitnews.com/home/feed) | 0 / 0 / 88 | HTTP 403: Forbidden | HTTP 403: Forbidden |
| N5 | [Fiocruz](https://portal.fiocruz.br/rss.xml) | 0 / 0 / 88 | HTTP 404: Not Found | HTTP 404: Not Found |
| N6 | [Ars Technica](https://feeds.arstechnica.com/arstechnica/index) | 88 / 0 / 0 | OK 20 | OK 20 |
| N6 | [Nature](https://www.nature.com/nature.rss) | 0 / 88 / 0 | vazio | vazio |
| N6 | [IEEE Spectrum](https://spectrum.ieee.org/feeds/feed.rss) | 88 / 0 / 0 | OK 30 | OK 30 |
| N7 | [Federal Reserve](https://www.federalreserve.gov/feeds/press_all.xml) | 86 / 0 / 2 | OK 20 | OK 20 |
| N7 | [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-noticias.html?format=feed&type=rss) | 0 / 0 / 88 | HTTP 403: Forbidden | not well-formed (invalid token): line 13, column 42 |
| N7 | [ECB](https://www.ecb.europa.eu/rss/press.html) | 88 / 0 / 0 | OK 15 | OK 15 |
| E | [Guardian editorials](https://www.theguardian.com/profile/editorial/rss) | 88 / 0 / 0 | OK 20 | OK 20 |
| E | [Japan Times editorials](https://www.japantimes.co.jp/feed/editorials/) | 0 / 0 / 88 | HTTP 404: Not Found | HTTP 404: Not Found |
| N5 | [GDELT health](https://api.gdeltproject.org/api/v2/doc/doc) | 25 / 0 / 64 | HTTP 429: Too Many Requests | HTTP 503: Service Unavailable |
