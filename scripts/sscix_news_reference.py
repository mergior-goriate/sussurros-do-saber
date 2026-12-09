"""Reference adapter for the SSciX science-news panel."""


def news_feed(fetch):
    """Receive a fresh JSON envelope. An empty successful feed stays distinct from failure."""
    response = fetch({'lang': 'pt', 'per_page': 5, 'sort': 'newest'})
    if not isinstance(response, dict) or response.get('success') is not True:
        raise RuntimeError('Notícias científicas temporariamente indisponíveis.')
    data = response.get('data')
    if not isinstance(data, list) or len(data) > 5:
        raise RuntimeError('Resposta da API de notícias inválida.')
    return [{name: row[name] for name in ('public_id', 'title', 'abstract', 'published_at', 'canonical_url')}
            for row in data]
