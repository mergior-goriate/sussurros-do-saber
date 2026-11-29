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

## Funcionalidades avançadas (20261129_25)

- **Cupões:** Administração > Premium > Cupões. Defina código, desconto de 1–90%, plano opcional, datas Maputo, estado. O leitor aplica o código antes de aceitar as condições. O servidor recalcula e valida o código, versão e preço na criação do pedido; ClicPay recebe o preço descontado. Na Stripe o desconto é incorporado no preço recorrente contratado, mantendo-se até cancelamento; não é um desconto de primeira factura. Cupões são reutilizáveis durante a validade; não alteram contratos anteriores. Desligar o cupão impede novas contratações, não altera recibos ou montantes de renovação já contratados.
- **Edições:** escolha o idioma PT ou EN em cada recurso, crie/traduza conteúdos e aulas de forma independente e use «Rever e sincronizar edições PT/EN» para aprovar o par. Revisões posteriores invalidam automaticamente a ligação até nova confirmação. O selector de idioma abre apenas a edição correspondente publicada e revista. Não publica automaticamente traduções, não copia avaliações nem altera progresso.
- **Avaliações:** resposta única, múltipla, verdadeiro/falso, breve (respostas exactas após normalização) e numérica (tolerância configurada); pontos inteiros de 1–10 por pergunta. A aprovação usa pontos obtidos sobre pontos possíveis. Não há avaliação automática de texto livre ou ensaio; respostas-modelo nunca são apresentadas no HTML dos estudantes.
- **Materiais:** por omissão, a base de dados continua a ser usada. Configure `PREMIUM_PRIVATE_STORAGE=cloudinary` e as três credenciais Cloudinary já documentadas para guardar novos anexos/vídeos como activos raw autenticados. As capas continuam públicas. O leitor recebe uma ligação temporária do próprio portal (120 segundos, associada à conta, versão do ficheiro e finalidade); cada pedido valida novamente acesso e descarga. O servidor obtém os bytes por URL assinada do Cloudinary (60 segundos), verifica tamanho e SHA-256 e nunca entrega a URL da origem ao leitor. Pode transferir materiais legados por lotes após backup, com `flask premium_admin externalizar-ficheiros --limit 10 --confirmar`: a cópia local só é libertada depois de conferir a origem. Não elimine activos externos enquanto existirem referências ou backups; podem restar activos órfãos de transacções interrompidas, que exigem revisão administrativa. Não é um serviço de vídeo adaptativo; o limite de upload do fornecedor continua aplicável.
- **Marca de água:** cópias privadas PDF têm marca diagonal e rodapé em cada página; EPUB recebe identificação por capítulo e no leitor; DOCX tem identificação visível no início/fim; PPTX recebe identificação por diapositivo. Nome e número da conta, sem e-mail ou telefone; os originais mantêm-se intactos. Não é DRM: não impede capturas, remoção ou reprodução.

A revisão `20261129_25` acrescenta as tabelas `premium_coupon`, `premium_edition_link` e o campo nullable `premium_file.external_id`. Execute a migração explícita em ambiente isolado antes de lançar. Faça ensaios com o sandbox dos provedores e uma conta Cloudinary de teste; a activação depende de credenciais e condições comerciais aprovadas. Nenhuma cobrança real ou migração remota foi efectuada durante o desenvolvimento. A plataforma não constitui acreditação académica.
