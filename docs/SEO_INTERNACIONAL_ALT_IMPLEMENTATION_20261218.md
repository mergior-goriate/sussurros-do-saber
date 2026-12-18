# Implementação — SEO internacional e ALT bilingue

Data: 18 de Dezembro de 2026  
Branch: `codex/seo-internacional-alt-audit-20261218`  
Base: `main`

## Implementado nesta branch

### Slugs e URLs

- Acrescentados `Article.slug_en`, `Article.image_alt` e `Article.image_alt_en`.
- Criada a rota pública `/en/articles/<slug>`, resolvida pelo mesmo registo de artigo e pelo mesmo fluxo de tradução editorial.
- A rota inglesa só serve uma tradução com versão publicada.
- O endereço localizado antigo `/en/artigo/<slug-português>` passa a responder com 301 para `/en/articles/<slug-inglês>` quando o slug inglês está definido.
- O endereço português `/artigo/<slug-português>` mantém-se inalterado.
- O editor permite definir, alterar e limpar manualmente o slug inglês. A validação de unicidade é feita na aplicação e na base de dados.
- A mudança de idioma entre a rota inglesa e portuguesa conserva o artigo correspondente.
- Slugs antigos em português e inglês são guardados em `ArticleSlugAlias` e redireccionados com 301 quando um editor altera manualmente um endereço.
- Canonical, Open Graph URL, dados estruturados, hreflang HTML e sitemap usam o URL inglês localizado quando existe.
- O RSS passa a incluir um item inglês separado com o URL canónico e idioma identificado, apenas para traduções publicadas e não desactualizadas.
- O sitemap só anuncia uma alternativa inglesa quando existe tradução publicada e o artigo cumpre as regras de conteúdo internacional já existentes.
- Links dos cartões de artigos e páginas de autor usam o novo URL inglês quando disponível.

### ALT das imagens

- Os artigos passam a ter campos independentes para ALT de capa em português e inglês.
- As capas das revistas passam a ter `cover_alt_en`, mantendo o campo `cover_alt` existente.
- Os editores de artigos e revistas permitem gerir as descrições localizadas.
- Os templates públicos das capas, cartões e páginas de revista usam o ALT do idioma apresentado; quando não existe descrição, não inventam uma descrição baseada no título.
- O campo de descrição acessível já existente para imagens Markdown no corpo dos artigos foi preservado.
- Os ALT vazios continuam permitidos para imagens decorativas.

### Auditoria

Foi adicionado o comando de leitura `flask audit-image-alt`, com saída JSON por omissão ou CSV através de `--format csv`. O relatório identifica ALT de capa em falta, ALT vazio que exige revisão, descrições genéricas, descrições excessivamente longas e duplicações. Inclui imagens Markdown/HTML no corpo dos artigos, capas de artigos e revistas (incluindo versões inglesas publicadas) e etiquetas `<img>` nos templates institucionais, de categorias e componentes reutilizáveis.

A auditoria é estática: não descarrega nem interpreta pixels das imagens. A correspondência entre a descrição e o conteúdo visual exige revisão humana e não é inferida automaticamente.

### Migração

As revisões Alembic `20261218_28` e `20261218_29` sucedem a cabeça anterior `20261210_28` (a primeira nova revisão liga-se a essa cadeia). A primeira acrescenta os campos de slug e ALT e o índice único de slug inglês; a segunda cria a tabela de aliases históricos. O mecanismo de compatibilidade `ensure_article_columns()` e `ensure_journal_columns()` também reconhece os novos campos.

Os downgrades removem os campos e a tabela de aliases introduzidos; os valores de slug/ALT e os redireccionamentos históricos preenchidos depois das migrações serão perdidos. Exportar esses dados antes de um downgrade. As migrações não alteram os IDs dos artigos nem os slugs portugueses existentes.

## Testes acrescentados

`tests/test_article_locale_urls.py` cobre:
- resolução do slug inglês para o mesmo artigo;
- redireccionamento permanente da rota inglesa antiga;
- mudança de idioma para o artigo português correspondente;
- canonical e hreflang recíprocos;
- item inglês no feed RSS;
- unicidade do slug inglês na base de dados;
- redireccionamento 301 de aliases antigos em português e inglês.

## Validação ainda necessária

Não foi possível executar a suite de testes, iniciar a aplicação com a base de dados real ou validar os pedidos HTTP contra produção através desta sessão. A abertura do Pull Request deve permitir que os workflows do repositório executem os testes automáticos.

Antes da publicação:
1. executar `alembic upgrade head` no ambiente de staging, com backup prévio;
2. executar a suite de testes e corrigir falhas;
3. preencher e rever manualmente os slugs ingleses das traduções publicadas;
4. executar `flask audit-image-alt --format csv` e rever cada imagem sinalizada;
5. testar selector, canonical, hreflang, sitemap, comentários e partilha em staging;
6. verificar Lighthouse, leitor de ecrã, CLS e carregamento de imagens;
7. só então planear o deploy.

Não foi feita qualquer alteração à produção nem foi afirmada indexação pelo Google.
