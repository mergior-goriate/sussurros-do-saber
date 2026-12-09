# API pública v1

## A. Resumo e arquitectura

A API faz parte da aplicação Flask 3.1 existente, com Flask-SQLAlchemy, Alembic e Flask-Limiter. A v1 é de leitura e usa a mesma fonte editorial do portal. `Article` e `Journal` fornecem os artigos. `NewsVersion` fornece as notícias por idioma. O registo de DOI confirmado vem de `CrossrefDeposit`. Uma tradução de artigo ou revista exige a versão apontada pelo registo editorial publicado. Não se fazem chamadas à Crossref a partir da API. Uma migração aditiva atribui UUID a publicações anteriores. Os UUID continuam estáveis quando o slug muda. A edição em inglês de um artigo partilha o UUID do original, enquanto cada versão de uma notícia tem UUID próprio.

## B. Consultas

| Método e rota | Resultado |
| --- | --- |
| `GET /api/v1/articles` | Artigos públicos do portal e artigos publicados na revista com data, título e conteúdo. |
| `GET /api/v1/articles/{public_id}?lang=pt` | Metadados de um artigo ou publicação da revista. |
| `GET /api/v1/news` | Notícias públicas. |
| `GET /api/v1/news/{public_id}?lang=pt` | Metadados de uma versão pública de notícia. |
| `GET /api/v1/health` | Estado mínimo de disponibilidade. |
| `GET /api/docs` e `GET /api/openapi.json` | Introdução e [especificação OpenAPI](../public_api/openapi.json). |

O idioma por defeito é `pt`. Use `lang=en` para pedir publicações em inglês, sem fallback para português. `q` pesquisa literalmente título e resumo, sem distinguir maiúsculas de minúsculas segundo a base de dados. `category` recebe o slug da categoria existente no portal. Artigos da revista usam uma taxonomia não relacionada com as categorias do portal, pelo que ficam fora desse filtro. `page` começa em 1 e tem limite de 1000. `per_page` é 20 por defeito e aceita até 100. `sort` aceita `newest` (padrão) ou `oldest`. O UUID desempata datas iguais.

```sh
curl --fail --silent 'https://www.sussurrosdosaber.com/api/v1/news?lang=pt&per_page=5'
```

```json
{"success":true,"data":[],"meta":{"api_version":"v1"},"pagination":{"page":1,"per_page":5,"total":0,"total_pages":0}}
```

```json
{"success":false,"error":{"code":"NOT_FOUND","message":"Publicação ou recurso indisponível."}}
```

O contrato completo, com exemplos de detalhe, consta no OpenAPI. Consumidores devem apresentar títulos, autores e resumos como texto, atribuir a fonte ao Sussurros do Saber e usar `canonical_url`. Um HTTP 200 com lista vazia significa ausência de resultados. Uma falha HTTP ou de rede deve apresentar indisponibilidade. Não há um nível de disponibilidade contratual.

## C. Segurança e privacidade

- Listagens e detalhes usam a mesma selecção em SQL. Rascunhos, revisão, agendamentos, publicações futuras e retiradas ficam fora da selecção. A API não executa o publicador agendado durante GET. Publicações Premium e submissões usam outros modelos e não fazem parte da união. Identificadores inexistentes e indisponíveis devolvem o mesmo 404.
- A projecção SQL limita os campos, sem carregar o corpo, fontes privadas ou notas de revisão. O serializador expõe somente os nomes públicos. A primeira autoria estruturada da revista é usada quando disponível. A apresentação em inglês usa os metadados traduzidos publicados, com a categoria original quando não há rótulo no catálogo. As datas da revista sem hora são representadas às 00:00 UTC.
- Capas limitam-se a URLs HTTPS de entrega pública de imagens no Cloudinary com extensão permitida. URLs com credenciais, parâmetros, fragmentos, assinaturas ou caminhos privados ficam omitidos. A confirmar antes do lançamento se o inventário de imagens públicas exige outros fornecedores. DOI só é apresentado quando o valor actual coincide com um depósito de produção confirmado localmente.
- A pesquisa usa expressões parametrizadas, parâmetros limitados e ordenação com opções fixas. O PostgreSQL recebe timeout local de 2 s por consulta. A consulta de lista é paginada na base, sem carregar relações individuais. As respostas têm limites por campo e por página. O acesso público não lê permissões de utilizadores para alargar a visibilidade.
- Catálogo e detalhe partilham 60 pedidos por minuto e 600 por hora por IP. Saúde e documentação recebem 30/minuto por rota. O limitador usa a configuração Redis já existente em produção. A API não abre CORS nem altera a autenticação existente. Verifique se o proxy de confiança dá ao limitador o IP correcto.
- Respostas e erros usam `no-store`. Não há cache na aplicação para estas rotas. Erros internos devolvem texto fixo. O corpo, SQL e parâmetros não são registados pelos tratadores da API. O operador deve evitar a retenção da query string nos logs de acesso de Gunicorn e dos proxies.
- A API usa a ligação existente do portal. Um papel PostgreSQL de leitura, separado, exige inventário de privilégios e teste da configuração. Não se alteraram credenciais.

## D. Validação e integração SSciX

`tests/test_public_api.py` cobre a API com dados fictícios. O cenário de referência em `scripts/sscix_news_reference.py` lê cinco notícias portuguesas, detecta a correcção de título e confirma que uma retirada desaparece na próxima consulta, com 404 no detalhe. A SSciX tem uma implementação Next.js separada que faz a consulta no servidor e distingue uma lista vazia de uma falha. A cópia aberta no ecrã só se actualiza na próxima consulta. Não há armazenamento editorial no consumidor.

## E. Lançamento e reversão

1. Validar a CI PostgreSQL e revisar o plano de consulta com o volume de dados de produção num ambiente isolado. Rever o apontamento HTTPS e as configurações Redis, proxy, Gunicorn e Cloudflare.
2. Fazer uma cópia de segurança validada. Aplicar `alembic upgrade head` até `20261209_27` antes de arrancar a versão nova. A migração preenche UUID dos artigos, revistas e notícias já existentes em lotes. O tempo do backfill deve ser medido com dados representativos.
3. Definir `PUBLIC_API_ENABLED=true` no serviço web do portal. Confirmar regra **Bypass cache** no Cloudflare e no proxy para `/api/v1/*`, `/api/docs` e `/api/openapi.json`. Não instalar cache no consumidor. Retirar a query string dos logs de acesso ou restringir a sua retenção antes de abrir a API.
4. Confirmar os estados 200, 404 e 503 em homologação, e repetir correcção e retirada através da SSciX. Só depois ligar `SDS_SCIENCE_NEWS_ENABLED=true` no serviço web da SSciX.
5. Operação recomendada à equipa técnica: monitorizar estado, latência e proporção de 4xx/5xx por rota e método, sem valores de filtros. Alertar o responsável do portal para falhas persistentes em `/api/v1/health`, 503, 429 anormais, latência e problemas Redis/PostgreSQL. Nenhum destinatário ou alerta externo foi configurado.
6. Para suspender a API, definir `PUBLIC_API_ENABLED=false` e reiniciar o serviço. Desligar a opção no consumidor e purgar caches do proxy, caso tenham sido criadas por engano. Para reverter a versão, republicar a imagem anterior e manter a migração aditiva para preservar os UUID. A v1 não emite credenciais de consumidores, portanto não há chaves da API a revogar.
