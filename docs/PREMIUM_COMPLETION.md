# Sussurros Premium — evolução do catálogo e aprendizagem

## O que existe
O portal usa Flask/SQLAlchemy, com conteúdos, recursos, ficheiros privados, aulas, progresso, inscrições, planos, subscrições, eventos, certificados e auditoria. O painel já dispõe de gestão editorial e permissões delegadas; o módulo de pagamentos é independente. Não se introduziu outro sistema de pagamento nem se alteraram os artigos e revistas de acesso aberto.

## Alterações desta etapa
- Biblioteca com ordenação e filtros persistentes no endereço; página pública de apresentação de cada recurso publicado, com metadados seleccionados, programa das aulas publicadas, texto demonstrativo explícito e recomendações por categoria.
- Capa JPEG publicada em rota dedicada; documentos, vídeos, avaliações e corpos de aulas continuam nas rotas protegidas.
- Editor: carga horária, dificuldade, requisitos, idioma da edição, demonstração pública com ligação de vídeo opcional, pré-visualização do catálogo. Os dados pedagógicos usam o JSON existente de metadados. A migração aditiva `20261128_24` cria `premium_instructor`, adiciona `premium_resource.instructor_id` e `premium_plan.trial_days`, preservando os nomes de instrutores legados; os períodos experimentais começam desactivados.
- Formadores: criação, edição, associação a recursos e arquivamento no painel; a percentagem mínima de aprovação por avaliação é configurável, mantendo a exigência de concluir todas as aulas.
- Certificados PDF: QR de verificação, carga horária registada na emissão (quando configurada), pesquisa e invalidação administrativa auditada. Certificados antigos mantêm a referência e não recebem uma carga horária inventada.
- Período experimental configurável (0–30 dias), uma única oferta por conta verificada sem histórico Premium, sem pagamento nem renovação automática.
- Fim do período pago: bloqueio dos recursos exclusivos, incluindo os já consultados. Histórico e certificados anteriormente emitidos permanecem acessíveis.

- Inscrições marcadas como concluídas após a aprovação em todas as aulas publicadas; relatório de inscrições, taxa de conclusão e estado actual das subscrições/cursos em CSV.

- Área pessoal: eventos em que a conta está inscrita, materiais associados aos recursos recentes com acesso válido e página de conta com acesso à recuperação segura de palavra-passe.

## Administração
Em Administração > Premium > Catálogo, crie/edite um recurso, confirme os direitos e escolha o estado de publicação. Configure os metadados públicos, a capa e a demonstração apenas com material autorizado para publicação pública. Use o gestor de aulas para ordenar módulos e aulas e publicar o programa. Active certificado apenas para cursos aplicáveis. Os materiais privados pertencem aos campos de anexos/vídeos/documentos, não ao texto de demonstração.

## Antes da produção
1. Rever condições comerciais para reflectir a revogação no vencimento; confirmar os compromissos já assumidos com assinantes anteriores. Não activar cobranças.
2. Executar o CI do repositório e a suite de testes Premium em ambiente de teste com SQLite e PostgreSQL; verificar a navegação PT/EN, o modo escuro, a impressão do QR e a leitura móvel.
3. Verificar que rascunhos, recursos arquivados e materiais privados nunca aparecem no catálogo e que a expiração impede o acesso.
4. Configurar e validar provedores, moedas, preços, renovação, notificações e credenciais externas apenas após aprovação. Não usar credenciais reais no CI.
5. Fazer cópia de segurança e aprovar o PR antes do lançamento.

## Trabalho ainda necessário para a plataforma completa
A demonstração desta etapa é uma aula pública independente, textual e com ligação opcional a um vídeo público, sem progresso pessoal. As edições PT/EN são recursos editoriais independentes e não traduções sincronizadas. Ainda é necessário concluir avaliações com outros tipos de exercícios, traduções editoriais sincronizadas de aulas e conteúdos, cupões integrados com os provedores, pré-visualização integral das aulas privadas, relatórios financeiros e de aprendizagem adicionais e eventual armazenamento externo privado com ligações temporárias. Marca de água é opcional e não impede reprodução. Não se apresenta a plataforma como acreditada. Nenhuma cobrança real foi activada nesta etapa.
