"""Sinônimos: dicionário de sinônimos do grupo do Dicio (sinonimos.com.br).

É para onde leva o botão "Sinônimos" do Dicio: a página da palavra no Dicio só
traz uma linha curta de sinônimos, sem os sentidos.

Como o site funciona (conferido em dez/2026):
- busca: https://www.sinonimos.com.br/busca.php?q=<termo>, que redireciona para a
  página da palavra (/excecao/); aceita expressões ("a fim de") e grafia sem acento;
- cada sentido é um `div.content-detail`, com o nome em `.content-detail--subtitle`
  (às vezes falta) e os sinônimos em `p.syn-list`: os que têm página são links
  `a.sinonimo`, os outros vêm em `span`; o exemplo fica em `span.content-info`;
- "A palavra X aparece também nas seguintes entradas" (`.other-entries--list`)
  não são sinônimos da palavra: o app ignora;
- não encontrado: "Lamentamos, mas ainda não temos sinônimos de ...".
"""

from __future__ import annotations

import re
from urllib.parse import quote, urlencode

from bs4 import BeautifulSoup, Tag

from fontes.base import Fonte, Item, Resultado
from utils.http import baixar
from utils.texto import limpar_espacos

MAX_SINONIMOS = 14  # por sentido


class Sinonimos(Fonte):
    id = "sinonimos"
    nome = "Sinônimos (Dicio)"
    tipo = "sinonimos"
    descricao = (
        "Dicionário de sinônimos do grupo do Dicio (sinonimos.com.br), "
        "com os sinônimos separados por sentido."
    )
    site = "https://www.sinonimos.com.br/"
    obra = "Sinônimos: dicionário de sinônimos online"
    tem_nivel2 = True
    max_itens = 6  # sentidos mostrados

    def url_busca(self, termo: str) -> str:
        return "https://www.sinonimos.com.br/busca.php?" + urlencode({"q": termo}, quote_via=quote)

    def _consultar(self, termo: str) -> Resultado:
        return self.interpretar(baixar(self.url_busca(termo)).content, termo)

    # --- Leitura da página (sem internet: é o que os testes usam) ---------------

    def interpretar(self, pagina: bytes | str, termo: str) -> Resultado:
        sopa = BeautifulSoup(pagina, "lxml")
        cartao = sopa.select_one("div.content-card")
        if cartao is None:
            raise ValueError("Página de sinônimos sem o div.content-card")
        if "Lamentamos" in cartao.get_text():
            return self.resultado_vazio(termo, mensagem="O dicionário de sinônimos não tem esta palavra.")

        titulo = cartao.select_one("h1")
        palavra = re.sub(r"^Sinônimos? de\s+", "", limpar_espacos(titulo.get_text()) if titulo else "") or termo
        url = self.url_busca(termo)
        itens: list[Item] = []
        for n, bloco in enumerate(cartao.select("div.content-detail:has(p.syn-list)"), start=1):
            sinonimos, exemplo = _ler_sentido(bloco.select_one("p.syn-list"))
            if not sinonimos:
                continue
            subtitulo = bloco.select_one(".content-detail--subtitle")
            sentido = limpar_espacos(subtitulo.get_text()).rstrip(":") if subtitulo else ""
            linhas = [", ".join(sinonimos[:MAX_SINONIMOS])]
            if len(sinonimos) > MAX_SINONIMOS:
                linhas[0] += f" (+{len(sinonimos) - MAX_SINONIMOS} no site)"
            if exemplo:
                linhas.append(f"Exemplo: {exemplo}")
            itens.append(Item(palavra, "\n".join(linhas), url, detalhe=sentido or f"sentido {n}"))

        if not itens:
            return self.resultado_vazio(termo, mensagem="O dicionário de sinônimos não tem esta palavra.")
        extra = len(itens) - self.max_itens
        mensagem = f"Há mais {extra} sentido{'s' if extra > 1 else ''} no site." if extra > 0 else ""
        termo_exibido = palavra if palavra.lower() != termo.lower() else ""
        return self.resultado_ok(termo, itens, mensagem=mensagem, termo_exibido=termo_exibido)


def _ler_sentido(lista: Tag) -> tuple[list[str], str]:
    """(sinônimos, exemplo) de um `p.syn-list`."""
    exemplo = ""
    info = lista.select_one(".content-info")
    if info is not None:
        exemplo = limpar_espacos(info.get_text(" ")).removeprefix("Exemplo:").strip()
        info.decompose()
    numero = lista.select_one(".syn-number")
    if numero is not None:
        numero.decompose()
    texto = limpar_espacos(lista.get_text(" "))
    sinonimos = [limpar_espacos(s).strip(" .") for s in re.split(r"\s*,\s*", texto)]
    return list(dict.fromkeys(s for s in sinonimos if s)), exemplo
