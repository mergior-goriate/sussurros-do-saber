# Ícones do Sussurros do Saber

O ficheiro `templates/partials/site_icons.html` reúne os ícones das páginas públicas, da administração, da área Premium e das submissões científicas. Os formulários de acesso administrativo e verificação em dois passos incluem o mesmo ficheiro.

## Ficheiros

| Utilização | Ficheiro no portal | Origem |
| --- | --- | --- |
| Separadores e favoritos | `static/icons/favicon-16x16.png` e `static/icons/favicon-32x32.png` | PNG originais |
| Ícone de 48 × 48 | `static/icons/favicon-48x48.png` | Imagem de 48 × 48 extraída do ICO, com transparência |
| Endereço público `/favicon.ico` | `static/icons/favicon.ico` | ICO original com imagens de 16, 32 e 48 píxeis |
| Atalhos Apple | `static/icons/apple-touch-icon.png` | PNG original de 180 × 180 |
| Android e manifesto | `static/icons/android-chrome-192x192.png` e `static/icons/android-chrome-512x512.png` | PNG originais |
| Ligações antigas | `static/img/favicon.png` | Cópia do PNG de 16 × 16 |

## Manifesto e cache

O manifesto em `static/site.webmanifest` mantém os nomes do portal, o âmbito e a página inicial em `/`, as cores de fundo e do tema e o modo de abertura `browser`. Os caminhos dos ícones Android são relativos ao manifesto, com `purpose` definido como `any`.

Ao substituir um ícone Android, actualize o parâmetro `v` da respectiva entrada no manifesto com os primeiros 16 caracteres do SHA-256 do ficheiro. O Flask calcula automaticamente a versão do manifesto e dos PNG nas ligações HTML. O endereço `/favicon.ico` exige revalidação.

## Verificação

- `python -m pytest tests/test_site_icons.py` verifica dimensões, tipos MIME, versões, cache e correspondência entre o ICO e o PNG de 48 × 48.
- `npx playwright test tests/browser/site-icons.spec.js` verifica o carregamento dos ícones e do manifesto em duas larguras de ecrã.
- Após a publicação, confira o separador do navegador e os atalhos em Android e iOS. Os atalhos existentes podem conservar o ícone anterior até serem recriados.
