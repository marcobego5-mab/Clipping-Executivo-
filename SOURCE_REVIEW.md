# Triagem das fontes para homologação

Triagem das 46 integrações com base nos 89 snapshots e na execução em rede
documentados em [AUDIT.md](AUDIT.md). Prioridade e reserva indicam ordem de
homologação proposta. A aprovação exige revisar URL, robots.txt, termos de uso,
identificação da fonte e metadados retornados. Os feeds ainda estão
`pending_review` na configuração distribuída.

| Decisão | Integrações |
|---|---|
| Prioridade para homologação | Agencia Brasil politica, BBC World, G1 Sao Paulo, Agencia Brasil saude, BBC Science, Agencia Brasil economia, BBC Brasil, Agencia SP, Ministerio da Saude, Federal Reserve, ECB, Guardian editorials |
| Reserva para homologação | Guardian World, WHO, MIT Technology Review, Agencia Brasil geral, Agencia Brasil justica, Al Jazeera, France 24, DW, SCMP, Guardian Business, BBC Business, InfoMoney, NeoFeed, STAT, Poder360, Folha opiniao, Ars Technica, IEEE Spectrum |
| Rever URL ou formato | G1 politica, G1 economia, G1 geral, Senado, BMJ, Camara, CNN Brasil SP, Anvisa, Estadao editoriais, Fierce Healthcare, Fiocruz, Nature, Japan Times editorials |
| Rever restrição de acesso | Healthcare IT News, IBGE |
| Descoberta opcional | GDELT health |

## Alternativas para avaliação

- **N1** — Agência Brasil política e justiça atendem parte da cobertura afetada por Senado, Câmara e G1. A cobertura das casas legislativas exige feeds oficiais validados.
- **N2** — BBC Brasil e BBC World como candidatos principais, Guardian World e France 24 como reserva.
- **N3** — Agência Brasil economia e InfoMoney como candidatos nacionais, BBC Business e Guardian Business como alternativas internacionais.
- **N4** — Agência SP e G1 São Paulo como candidatos iniciais. CNN SP depende de revisão do endpoint. Uma fonte institucional cobre atos oficiais e requer contrapartida jornalística para diversidade.
- **N5** — Ministério da Saúde e Agência Brasil saúde em português; WHO e STAT como candidatos complementares. Títulos de fontes com acesso restrito exigem evidência aberta independente antes do uso editorial.
- **N6** — BBC Science e Ars Technica como candidatos a cobertura científica e tecnológica enquanto Nature estiver em revisão.
- **N7** — Fed e ECB são fontes de comunicados. Para indicadores brasileiros estruturados, avaliar IBGE/SIDRA e BCB/SGS como integrações próprias.
- **E** — Guardian editorials como candidato de gênero mais específico. Verificar individualmente se o conteúdo de opinião nos feeds brasileiros é editorial institucional.

## Critério de homologação

Registrar por fonte a decisão e a referência à política de acesso, o período
de observação, itens novos e motivo de cada resposta inválida. Antes da
execução paralela, fixar o piso de fontes prioritárias por editoria e a lista
de substitutas homologadas. Usar um catálogo de homologação separado e guardar
os manifestos de dez dias úteis. O status 304 conta como verificação HTTP.
O frescor editorial usa a data dos itens, sem considerar uma resposta 304
como chegada de conteúdo. A triagem não substitui essa medição.

## Catálogo da primeira homologação

Ativados somente em `clipping_v2/staging_sources.json` os feeds de política,
economia e saúde da Agência Brasil. Os três responderam 200 com MIME RSS
na verificação e retornaram dez itens cada na coleta da CLI. O
[robots.txt](https://agenciabrasil.ebc.com.br/robots.txt) permite os caminhos
RSS e indica `Crawl-delay: 10`. O coletor espaça consultas no mesmo host
em pelo menos dez segundos por execução. A edição usa apenas título,
metadados, link e atribuição, conforme os
[termos referenciados pela EBC](https://www.ebc.com.br/termos-de-uso-e-condicoes-gerais-do-portal-da-ebc).
A homologação inicial cobre três editorias com uma única organização
jornalística. Diversificar fontes e validar as editorias restantes ainda é
critério de promoção. O indicador segue a licença e a referência da
[série SGS 432](https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom).
