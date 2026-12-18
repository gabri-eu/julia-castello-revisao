"""Blog da Dad Squarisi (Correio Braziliense), sobre dúvidas de português.

Como o blog funciona (conferido em dez/2026):
- é WordPress, com a API pública em /dad/wp-json/wp/v2/posts;
- `search=<termo>&orderby=relevance` traz primeiro os posts com o termo no título;
- a busca já ignora acentos ("excecao" acha "exceção");
- o cabeçalho X-WP-Total informa quantos posts existem no total;
- nada encontrado: lista vazia.

O trecho mostrado é recortado do texto do post em volta do termo (melhor que
o resumo automático, que nem sempre menciona o termo).
"""

from __future__ import annotations

import json
from datetime import date
from urllib.parse import quote, urlencode

from fontes.base import MAX_ITENS, Fonte, Item, Resultado, data_abnt, hoje, url_legivel
from utils.http import baixar
from utils.texto import encurtar, localizar, normalizar, texto_de_html, trecho_com_termo

BASE = "https://blogs.correiobraziliense.com.br/dad/"
API = BASE + "wp-json/wp/v2/posts"


class Dad(Fonte):
    id = "dad"
    nome = "Blog da Dad Squarisi"
    tipo = "estilo"
    descricao = "Blog da professora Dad Squarisi (Correio Braziliense) sobre dúvidas de português."
    site = BASE
    obra = "Blog da Dad"
    tem_nivel2 = True

    def url_busca(self, termo: str) -> str:
        return BASE + "?" + urlencode({"s": termo}, quote_via=quote)

    def _consultar(self, termo: str) -> Resultado:
        resposta = baixar(
            API,
            params={
                "search": termo,
                "orderby": "relevance",
                # Pede o dobro: o blog republica colunas e os repetidos são descartados.
                "per_page": MAX_ITENS * 2,
                "_fields": "date,link,title,excerpt,content",
            },
        )
        total = resposta.headers.get("X-WP-Total", "")
        return self.interpretar(resposta.text, termo, total=int(total) if total.isdigit() else None)

    def referencia(self, item: Item, acesso: date | None = None) -> str:
        publicado = f", {data_abnt(item.data)}" if item.data else ""
        return (
            f"SQUARISI, Dad. {item.titulo}. Blog da Dad, Correio Braziliense{publicado}. "
            f"Disponível em: {url_legivel(item.url)}. Acesso em: {data_abnt(acesso or hoje())}."
        )

    # --- Leitura da resposta (sem internet: é o que os testes usam) --------------

    def interpretar(self, texto: str, termo: str, total: int | None = None) -> Resultado:
        posts = json.loads(texto)
        if not isinstance(posts, list):
            raise ValueError("Resposta inesperada da API do blog")
        if not posts:
            return self.resultado_vazio(termo)

        itens: list[Item] = []
        vistos: set[str] = set()
        for post in posts:
            titulo = texto_de_html((post.get("title") or {}).get("rendered", ""))
            if normalizar(titulo) in vistos:
                continue  # mesmo post republicado em outra data
            vistos.add(normalizar(titulo))
            if len(itens) == MAX_ITENS:
                break
            conteudo = texto_de_html((post.get("content") or {}).get("rendered", ""))
            resumo = texto_de_html((post.get("excerpt") or {}).get("rendered", ""))
            if localizar(conteudo, termo) >= 0:
                trecho = trecho_com_termo(conteudo, termo)
            else:
                trecho = encurtar(resumo or conteudo, 320)
            publicado = _data(post.get("date", ""))
            itens.append(
                Item(
                    titulo or "(sem título)",
                    trecho,
                    post.get("link", "") or self.site,
                    detalhe=f"post de {publicado:%d/%m/%Y}" if publicado else "",
                    data=publicado,
                )
            )

        mensagem = ""
        if total and total > len(itens):
            mensagem = f"O blog tem {total} posts com esse termo; abra na fonte para ver todos."
        return self.resultado_ok(termo, itens, mensagem=mensagem)


def _data(texto: str) -> date | None:
    """'2019-11-25T07:00:00' -> date(2019, 11, 25)."""
    try:
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None
