# Auditoria inicial — SEO internacional e ALT das imagens

Data: 18 de Dezembro de 2026  
Repositório: `mergior-goriate/sussurros-do-saber`  
Branch de trabalho: `codex/seo-internacional-alt-audit-20261218`  
Base inspeccionada: `main` em `d90134998a4cd2ad2cf2e6a21bcfc1dc9d84df4e`

## Âmbito e método

Inspecção estática dos modelos, rotas, internacionalização, templates públicos e editor administrativo através dos ficheiros do repositório. Esta etapa não altera dados editoriais nem a produção. Não foram executados testes locais, migrações, Lighthouse ou verificações HTTP contra a instalação em produção.

## Constatações

### Internacionalização e URLs

- A aplicação já possui um sistema bilingue próprio. `internationalization.py` gere a língua do pedido, a escolha manual, a apresentação traduzida e as ligações alternativas.
- As traduções editoriais são artefactos versionados em `ContentTranslation` e `TranslationVersion`, associados ao registo original por `kind` e `source_id`. A versão inglesa só é publicável através do fluxo editorial existente.
- O modelo `Article` em `models.py` tem um único campo `slug`, único globalmente. Não há campos de slug separados por língua.
- A rota de detalhe de artigo é `/artigo/<slug>`. A versão inglesa é apresentada através do mesmo identificador de rota e do mecanismo de apresentação da tradução; não existe, no modelo principal, um slug inglês independente.
- O editor `templates/admin/article_form.html` expõe um único campo de endereço personalizado, com prefixo `/artigo/`.
- `internationalization.py` constrói hreflang para `pt-MZ`, `en` e `x-default`, e o sitemap acrescenta alternativas para traduções publicadas. A lógica actual reutiliza o slug original ao construir as alternativas; portanto, não satisfaz ainda o requisito de slugs distintos por idioma.
- A documentação existente `docs/BILINGUAL_SEO_20261104.md` regista correcções anteriores a canonical, hreflang, sitemap e protecção de traduções incompletas. Essas salvaguardas devem ser preservadas.

### ALT e imagens

- O modelo `Article` contém `image`, mas não tem campo próprio para ALT da capa.
- O template `templates/article.html` usa texto genérico derivado do título para a imagem principal e para a imagem de reserva de vídeo.
- O template `templates/articles.html` usa igualmente ALT genérico derivado do título nos cartões.
- O editor de imagens inseridas no corpo, em `templates/admin/article_form.html`, já possui um campo «Descrição acessível» (até 180 caracteres). A descrição é inserida no Markdown; deve ser verificada a preservação do atributo pelo renderizador e sanitizador.
- O modelo `Journal` já dispõe de `cover_alt`; os templates da revista utilizam esse campo com fallback. A implementação futura deve manter este comportamento e verificar a localização linguística aplicável.
- Existem imagens decorativas com ALT vazio, como o avatar do autor em `templates/article.html`. Não se deve preencher esses atributos automaticamente.

## Alterações necessárias identificadas

1. Definir a persistência do slug inglês associado à tradução publicada, sem criar um segundo artigo nem alterar o identificador original.
2. Implementar resolução de URL inglesa independente e redireccionamentos 301 específicos, mantendo a rota portuguesa actual e os endereços legados.
3. Actualizar a resolução de equivalentes no selector de idioma, canonical, Open Graph, dados estruturados, breadcrumbs, feeds e sitemap para utilizar o endereço da versão linguística correcta.
4. Acrescentar gestão manual de slug inglês ao fluxo administrativo/editorial existente, com validação de unicidade e sem regeneração automática após publicação.
5. Acrescentar ALT localizado para a capa do artigo e integrar a gestão com a versão inglesa aprovada, sem sobrescrever o ALT original.
6. Auditar imagens renderizadas a partir de Markdown e componentes reutilizáveis; distinguir imagens informativas, funcionais e decorativas.
7. Produzir um relatório automatizável para imagens sem ALT, ALT genérico, duplicado e potencialmente incoerente. A avaliação de correspondência visual exige revisão humana; não deve ser inferida apenas pelo título.
8. Criar migrações aditivas e reversíveis, com valores existentes preservados e sem alteração destrutiva do esquema editorial.

## Riscos e salvaguardas

- Não é seguro atribuir slugs ingleses automaticamente a todas as traduções sem validar a versão inglesa efectivamente publicada.
- Não é seguro redireccionar um slug antigo para uma versão inglesa inexistente ou não aprovada.
- A resolução por idioma deve considerar colisões, aliases históricos e unicidade por língua antes de activar novos endereços.
- A mudança deve preservar as verificações de conteúdo traduzido incompleto que actualmente impedem indexação indevida.
- O ALT não deve ser gerado em massa com base apenas no título; imagens decorativas devem continuar com `alt=""`.

## Validação pendente

A implementação não está concluída nesta etapa. Continuam pendentes: leitura integral das rotas e do fluxo de edição relevantes, alterações de modelo e migração, actualização dos templates e sitemap/feed, testes unitários e de integração, execução da suite completa, verificação HTTP após deploy e testes de acessibilidade/performance. Não há nesta auditoria qualquer afirmação de indexação ou melhoria de Core Web Vitals.
