"""Manual de Comunicação da Secom do Senado Federal.

A consulta é feita primeiro no próprio app, no texto do manual (edição 2023)
extraído do PDF e guardado em dicionarios/senado_manual.json: é instantânea,
não depende do site e traz a página do verbete. Só quando o termo não está lá
o app recorre à busca do site (que tem seções fora do PDF, como as respostas do
editor e o guia jurídico).

Como o site funciona (conferido em dez/2026):
- busca: /manualdecomunicacao/@@search?SearchableText=<termo> (ignora acentos);
- a lista de resultados (`#search-results a.manual-lista__link`) traz só títulos,
  e costuma pôr PDFs (manual completo, guias) na frente: o app pula os PDFs;
- cada verbete é uma página com categoria (`a.manual-card__selo`), título (`h1`)
  e texto (`div.box-page__texto`), de onde sai o trecho mostrado.

São até 4 acessos por busca (a busca + 3 verbetes), respeitando 1 por segundo.
"""

from __future__ import annotations

from urllib.parse import quote, urlencode

from bs4 import BeautifulSoup

from fontes.base import MAX_ITENS, Item, Resultado
from fontes.manuais import FonteManual
from utils.http import ErroDeAcesso, baixar, baixar_pagina
from utils.texto import encurtar, limpar_espacos, localizar, texto_de_html, trecho_com_termo

BASE = "https://www12.senado.leg.br/manualdecomunicacao"


class Senado(FonteManual):
    id = "senado"
    nome = "Manual do Senado"
    manual = "senado_manual"  # dicionarios/senado_manual.json
    descricao = (
        "Manual de Comunicação da Secom do Senado Federal: redação, estilo, "
        "glossários e respostas do editor."
    )
    site = BASE
    obra = "Manual de Comunicação da Secom"
    link_leva_termo = True  # a busca do site recebe o termo

    def url_busca(self, termo: str) -> str:
        return f"{BASE}/@@search?" + urlencode({"SearchableText": termo}, quote_via=quote)

    def sem_resultado_no_manual(self, termo: str) -> Resultado:
        return self._consultar_site(termo)

    def _consultar_site(self, termo: str) -> Resultado:
        links, so_pdf = self.ler_busca(baixar(self.url_busca(termo)).content, termo)
        if not links:
            if so_pdf:
                return self.resultado_vazio(
                    termo, mensagem="O termo só aparece nos PDFs do manual; abra na fonte."
                )
            return self.resultado_vazio(termo)

        itens: list[Item] = []
        for titulo, url in links[:MAX_ITENS]:
            try:
                itens.append(self.ler_verbete(baixar_pagina(url), termo, url, titulo))
            except ErroDeAcesso:
                itens.append(Item(titulo, "", url))  # sem o trecho, mas com o link
        mensagem = ""
        if len(links) > MAX_ITENS:
            mensagem = f"A busca do manual encontrou {len(links)} verbetes; abra na fonte para ver todos."
        return self.resultado_ok(termo, itens, mensagem=mensagem)

    # --- Leitura das páginas (sem internet: é o que os testes usam) -----------------

    def ler_busca(self, pagina: bytes | str, termo: str) -> tuple[list[tuple[str, str]], bool]:
        """Links (título, url) dos verbetes encontrados, sem os PDFs.

        Títulos que contêm o termo vêm primeiro. Devolve também se havia PDFs.
        """
        sopa = BeautifulSoup(pagina, "lxml")
        if sopa.select_one("#search-results") is None and sopa.select_one("#searchform") is None:
            raise ValueError("Página de busca do Senado sem a área de resultados")
        links: list[tuple[str, str]] = []
        havia_pdf = False
        for a in sopa.select("#search-results a.manual-lista__link"):
            url = a.get("href", "")
            if ".pdf" in url.lower():
                havia_pdf = True
                continue
            partes = a.find_all("span")
            titulo = limpar_espacos(partes[-1].get_text()) if partes else limpar_espacos(a.get_text())
            if url.startswith("https://"):
                links.append((titulo, url))
        links.sort(key=lambda par: localizar(par[0], termo) < 0)  # estável: mantém a ordem do site
        return links, havia_pdf and not links

    def ler_verbete(self, pagina: bytes | str, termo: str, url: str, titulo_busca: str = "") -> Item:
        sopa = BeautifulSoup(pagina, "lxml")
        artigo = sopa.select_one("article.box-page")
        if artigo is None:
            raise ValueError("Página de verbete do Senado sem o artigo")
        titulo = limpar_espacos(artigo.h1.get_text()) if artigo.h1 else titulo_busca
        categorias = [limpar_espacos(a.get_text()) for a in artigo.select("a.manual-card__selo")]
        if not any(categorias):
            categorias = [_secao_pela_url(url)]
        corpo = texto_de_html(artigo.select_one("div.box-page__texto"))
        trecho = trecho_com_termo(corpo, termo, 360) if corpo else ""
        return Item(encurtar(titulo, 160), trecho, url, detalhe=", ".join(c for c in categorias if c))


# Seções do manual, pelo caminho do endereço (quando a página não mostra a categoria).
_SECOES = {
    "estilos": "Estilo",
    "guia-juridico": "Jurídico",
    "respostas-do-editor": "Respostas do editor",
    "verbetes-acessorio": "Estilo",
    "glossario": "Glossário",
}


def _secao_pela_url(url: str) -> str:
    partes = url.removeprefix(BASE).strip("/").split("/")
    return _SECOES.get(partes[0], "") if len(partes) > 1 else ""
