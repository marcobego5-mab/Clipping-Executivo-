# Plano de implementação

A sequência entrega primeiro uma edição auditável sem IA e mantém a produção atual durante a validação. Os números abaixo são metas propostas para homologação. Fixar os limiares por editoria antes de iniciar o período de medição.

| Etapa | Escopo | Critérios de aceitação |
|---|---|---|
| 1. Isolamento e contratos | CLI com caminhos configuráveis e relógio injetável, Python e dependências fixados, CI de leitura, schemas, migração do catálogo e SQLite. | Replay do mesmo conjunto de entradas gera os mesmos IDs, contagens e conteúdo, excluída telemetria de execução. Importação idempotente preserva as 5.637 linhas do snapshot auditado e distingue as 669 indexadas. CI sem credenciais de produção. |
| 2. Coleta verificável | Auditar 46 integrações, aprovar fontes prioritárias e substitutas, implementar HTTP condicional, parser e estado por fonte. | Catálogo inteiro com decisão registrada. Fixtures de RSS 2.0, Atom, RDF, XML defeituoso, datas sem fuso, 304/403/404/429/503 e timeout. Nenhum bloqueio contornado. Cada item descartado tem motivo. Dez dias úteis de coleta paralela com ≥90% das fontes prioritárias verificadas por edição e piso por editoria aprovado, medindo itens novos à parte. |
| 3. Curadoria e evidências | Guardas para datas, entidades e números, deduplicação, rotulagem editorial, indicadores oficiais e edição determinística. | Base rotulada de ≥200 pares, incluindo paráfrases, traduções, séries recorrentes e divergências numéricas. Precisão de agrupamento ≥95% e recall ≥80% na amostra, com métricas por tipo. Cada item publicado tem link, fonte, data com semântica correta e base verificável. Cada indicador tem unidade, período, revisão e série. Nenhuma afirmação numérica divergente nos casos revisados. |
| 4. Homologação e publicação | Gerar site estático, validar links e manifesto, implantar em ambiente isolado com sonda HTTP, ativar reconciliação, rollback e acompanhamento. | Replay concorrente e falha intermediária mantêm a última edição válida. Retries não duplicam edição. Segunda, feriados, indisponibilidade total e cobertura parcial testados com relógio controlado. Medir 20 dias úteis na URL de homologação, sem publicações antecipadas, com ≥95% disponíveis até 08h15 e 100% dos atrasos registrados. Uma única janela de 20 dias não demonstra garantia rígida. |
| 5. IA local opcional | Benchmark de embeddings e modelo local para sugestões editoriais, com fallback e revisão. | Melhorar recall em ≥5 pontos percentuais na parcela bilíngue mantendo precisão ≥95%. Síntese em português verificada por revisão em ≥50 itens, sem alegações críticas sem suporte ou divergências de números e entidades na amostra. Benchmark CPU mede P95 e respeita o orçamento disponível antes do deploy. Falha ou indisponibilidade do modelo aciona a edição determinística dentro do tempo. |
| 6. Promoção e operação | Confirmar publicação pública, canal e calendário, validar custo incremental, migrar contrato do JSON, aprovar go-live. | Somente após homologação, ativar produção com autorização e rollback ensaiado. Conferir manifesto público, HTTP e apontamento ao último resultado válido. Custos adicionais zerados. Se o horário for uma garantia rígida, demonstrar agendador e sonda independentes antes da promoção. |

## Validação operacional contínua

Registrar diariamente hora prevista, hora do trigger, duração por etapa, cobertura, frescor, resultado de gate e primeiro HTTP 200 com a edição esperada. Registrar flags de degradação e idade da última edição válida. Revisar fontes recorrentes com 403/404, mudanças de esquema e quedas de frescor. Em caso de atraso, a reconciliação tenta o mesmo ID de edição. Um operador pode reprocessar esse ID com modo manual auditado. Uma edição atrasada mantém seu status no histórico. Em caso de regressão editorial, restaurar o último deploy validado e registrar a correção com nova versão.

## Andamento da homologação

- Etapa 1 verificada localmente. Etapa 2 implementada, com um dia de
  coleta real para três feeds iniciais e triagem das 46 integrações.
  Cobertura ampliada e série de dez dias úteis pendentes.
- Etapa 3 tem uma primeira edição determinística com metadados atribuídos e
  Meta Selic. Permanecem pendentes diversidade, demais editorias e a base
  rotulada de 200 pares com avaliação humana.
- Etapa 4 tem site estático, sonda HTTP, rollback e fluxo de amostra.
  A janela de 20 dias úteis requer ambiente persistente e agendador.
- Etapa 5 opcional fica fora da primeira promoção. Etapa 6 depende dos gates
  de homologação e autorização para ativar produção.
