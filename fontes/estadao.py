"""Manual de Redação e Estilo do Estadão (versão on-line).

Como o site funciona (conferido em dez/2026):
- não há busca própria: o conteúdo está em páginas fixas;
- "Esclareça" (dúvidas), uma página por letra: /manualredacao/esclareca/<letra>,
  cada verbete é um parágrafo "<b>Verbete.</b> explicação";
- "Escreva certo" (grafias), uma página por letra: /manualredacao/certo/<letra>,
  uma lista `ul.listaPalavras`; o sinal * marca palavras estrangeiras;
- "Erros comuns" (/erro) e "Erros graves" (/graves): parágrafos "N - <b>erro</b> explicação";
- "Crase" (/crase): no fim, a lista "Locuções com e sem crase", cada uma na forma certa.

O app procura o termo nessas páginas (as da letra inicial do termo). As páginas
ficam guardadas por 24 h, então a maioria das buscas não acessa o site.
A versão on-line usa a grafia anterior ao Acordo Ortográfico de 1990.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, Tag

from fontes.base import MAX_ITENS, Fonte, Item, Resultado
from utils.http import ErroDeAcesso, baixar_pagina
from utils.texto import dobrar, encurtar, normalizar, primeira_letra, texto_de_html, trecho_com_termo

BASE = "https://www.estadao.com.br/manualredacao/"

NOMES_SECOES = {
    "duvidas": "Dúvidas",
    "certo": "Escreva certo",
    "erros": "Erros comuns",
    "graves": "Erros graves",
    "crase": "Crase",
}

# Pontuação de relevância (menor = mais relevante).
EXATO, GRAFIA_EXATA, NO_TITULO, NO_TEXTO, MENCAO = 0, 1, 2, 4, 5


class Estadao(Fonte):
    id = "estadao"
    nome = "Manual do Estadão"
    tipo = "estilo"
    descricao = (
        "Manual de Redação e Estilo do Estadão (versão on-line): dúvidas de uso, "
        "grafias, erros comuns e crase."
    )
    site = BASE
    obra = "Manual de Redação e Estilo do Estadão"
    aviso = "A versão on-line deste manual usa a grafia anterior ao Acordo Ortográfico (ex.: idéia, freqüente)."
    tem_nivel2 = True

    def url_busca(self, termo: str) -> str:
        # O manual não tem busca própria: cada letra tem uma página de dúvidas.
        letra = primeira_letra(termo)
        return f"{BASE}esclareca/{letra}" if letra else BASE

    def paginas_para(self, termo: str) -> dict[str, str]:
        """Seções do manual a consultar para o termo: nome -> endereço."""
        paginas: dict[str, str] = {}
        letra = primeira_letra(termo)
        if letra:
            paginas["duvidas"] = f"{BASE}esclareca/{letra}"
            paginas["certo"] = f"{BASE}certo/{letra}"
        paginas["erros"] = f"{BASE}erro"
        paginas["graves"] = f"{BASE}graves"
        if re.match(r"(a|as) ", normalizar(termo)):
            paginas["crase"] = f"{BASE}crase"
        return paginas

    def _consultar(self, termo: str) -> Resultado:
        conteudos: dict[str, tuple[str, bytes]] = {}
        falha: ErroDeAcesso | None = None
        for secao, url in self.paginas_para(termo).items():
            try:
                conteudos[secao] = (url, baixar_pagina(url))
            except ErroDeAcesso as erro:
                falha = erro  # uma seção fora do ar não impede as outras
        if not conteudos and falha is not None:
            raise falha
        return self.interpretar(conteudos, termo)

    # --- Leitura das páginas (sem internet: é o que os testes usam) -----------------

    def interpretar(self, conteudos: dict[str, tuple[str, bytes | str]], termo: str) -> Resultado:
        achados: list[tuple[int, int, Item]] = []
        for secao, (url, pagina) in conteudos.items():
            artigo = BeautifulSoup(pagina, "lxml").select_one("article.artigo")
            if artigo is None:
                raise ValueError(f"Página do manual do Estadão sem o artigo: {url}")
            letra = url.rstrip("/").rsplit("/", 1)[-1].upper()
            detalhe = NOMES_SECOES[secao] + (f" · letra {letra}" if secao in ("duvidas", "certo") else "")
            if secao in ("duvidas", "erros", "graves"):
                novos = _buscar_em_paragrafos(artigo, termo, url, detalhe)
            elif secao == "certo":
                novos = _buscar_em_grafias(artigo, termo, url, detalhe)
            else:
                novos = _buscar_em_crase(artigo, termo, url, detalhe)
            inicio = len(achados)
            achados.extend((pontos, inicio + i, item) for i, (pontos, item) in enumerate(novos))

        if not achados:
            return self.resultado_vazio(
                termo, mensagem="Nada encontrado nas páginas do manual para esse termo."
            )
        achados.sort(key=lambda a: (a[0], a[1]))
        itens = [item for _, _, item in achados]
        extra = len(itens) - MAX_ITENS
        mensagem = f"O manual menciona o termo em mais {extra} trecho{'s' if extra > 1 else ''}." if extra > 0 else ""
        return self.resultado_ok(termo, itens, mensagem=mensagem)


def _tem(texto: str, termo: str) -> bool:
    """O termo aparece como palavra (ou expressão) inteira, ignorando acentos."""
    alvo = normalizar(termo)
    return bool(alvo) and re.search(
        r"(?<!\w)" + r"\s+".join(map(re.escape, alvo.split(" "))) + r"(?!\w)", dobrar(texto)
    ) is not None


def _limpo(cabeca: str) -> str:
    """'"Eire".' -> 'Eire' (sem aspas e sem o ponto final)."""
    return cabeca.strip().rstrip(".").replace('"', "").replace("“", "").replace("”", "").strip()


def _buscar_em_paragrafos(artigo: Tag, termo: str, url: str, detalhe: str) -> list[tuple[int, Item]]:
    """Verbetes no formato '<b>Cabeça.</b> explicação' (Esclareça, Erros comuns/graves)."""
    achados: list[tuple[int, Item]] = []
    for paragrafo in artigo.find_all("p"):
        negrito = paragrafo.find("b")
        if negrito is None:
            continue
        texto = re.sub(r"^\d+\s*-\s*", "", texto_de_html(paragrafo))  # tira "3 - "
        cabeca = texto_de_html(negrito)
        if not cabeca or not texto.startswith(cabeca):
            continue  # o negrito não é o nome do verbete
        explicacao = texto[len(cabeca):].strip()
        if normalizar(_limpo(cabeca)) == normalizar(termo):
            pontos = EXATO
        elif _tem(cabeca, termo):
            pontos = NO_TITULO
        elif _tem(explicacao, termo):
            pontos = NO_TEXTO
        else:
            continue
        trecho = trecho_com_termo(explicacao, termo, 420) if pontos == NO_TEXTO else encurtar(explicacao, 420)
        achados.append((pontos, Item(cabeca.rstrip(". ").strip(), trecho, url, detalhe=detalhe)))
    return achados


def _buscar_em_grafias(artigo: Tag, termo: str, url: str, detalhe: str) -> list[tuple[int, Item]]:
    """Lista 'Escreva certo': a grafia adotada pelo jornal."""
    achados: list[tuple[int, Item]] = []
    for linha in artigo.select("ul.listaPalavras li"):
        texto = texto_de_html(linha)
        estrangeira = texto.startswith("*")
        palavra = texto.lstrip("* ").strip()
        principal = re.sub(r"\s*\(.*?\)", "", palavra)  # sem as explicações entre parênteses
        formas = [f.strip() for f in principal.split(",")]
        if any(normalizar(f) == normalizar(termo) for f in formas):
            pontos = GRAFIA_EXATA
        elif _tem(principal, termo):
            pontos = MENCAO
        else:
            continue
        trecho = "Grafia adotada pelo manual."
        if estrangeira:
            trecho += " Palavra estrangeira (o manual a marca com *)."
        achados.append((pontos, Item(palavra, trecho, url, detalhe=detalhe)))
    return achados


def _buscar_em_crase(artigo: Tag, termo: str, url: str, detalhe: str) -> list[tuple[int, Item]]:
    """Lista 'Locuções com e sem crase': cada item já está na forma certa."""
    achados: list[tuple[int, Item]] = []
    for linha in artigo.select("li"):
        locucao = texto_de_html(linha)
        principal = re.sub(r"\s*\(.*?\)", "", locucao)
        if normalizar(principal) == normalizar(termo):
            pontos = EXATO
        elif _tem(principal, termo):
            pontos = NO_TITULO
        else:
            continue
        com_crase = principal.lower().startswith(("à ", "às "))
        trecho = (
            "Na lista de locuções do manual, esta aparece "
            + ("COM crase." if com_crase else "SEM crase.")
        )
        achados.append((pontos, Item(locucao, trecho, url, detalhe=detalhe)))
    return achados
