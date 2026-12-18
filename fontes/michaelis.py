"""Michaelis: Moderno Dicionário da Língua Portuguesa.

Como a página funciona (conferido em dez/2026):
- endereço: https://michaelis.uol.com.br/busca?r=0&f=0&t=0&palavra=<termo>;
- a busca já ignora acentos ("excecao" mostra "exceção");
- o verbete fica em `div.verbete`, com tags próprias e as partes separadas por <br>:
  <E1> palavra, <Ei> número do homônimo, <Cg> classe gramatical, <AcN> número da
  acepção, <Eu> exemplo, <AbT>/<AbF> citação literária e autor, <SX>EXPRESSÕES,
  <Ex> nome da expressão, <SM>ETIMOLOGIA;
- não encontrado: "O verbete não foi encontrado." e a lista `#sugestoes-lista`;
- expressões ("a fim de") não têm verbete próprio: ficam dentro do verbete da
  palavra principal ("fim"), na seção EXPRESSÕES.
"""

from __future__ import annotations

import re
from dataclasses import replace
from urllib.parse import quote, urlencode

from bs4 import BeautifulSoup, NavigableString, Tag

from fontes.base import Fonte, Item, Resultado
from utils.http import baixar
from utils.texto import encurtar, iguais, limpar_espacos, normalizar

MAX_ACEPCOES = 5
TAMANHO_ACEPCAO = 240

# Abreviaturas de classe gramatical mais comuns no Michaelis.
CLASSES = {
    "sf": "substantivo feminino",
    "sm": "substantivo masculino",
    "s2gên": "substantivo de dois gêneros",
    "sm+sf": "substantivo masculino e feminino",
    "adj": "adjetivo",
    "adj2gên": "adjetivo de dois gêneros",
    "adv": "advérbio",
    "vtd": "verbo transitivo direto",
    "vti": "verbo transitivo indireto",
    "vtdi": "verbo transitivo direto e indireto",
    "vint": "verbo intransitivo",
    "vpr": "verbo pronominal",
    "vlig": "verbo de ligação",
    "prep": "preposição",
    "conj": "conjunção",
    "interj": "interjeição",
    "pron": "pronome",
    "num": "numeral",
}

# Palavras que não ajudam a achar o verbete principal de uma expressão.
_PALAVRAS_VAZIAS = {
    "a", "à", "ao", "aos", "as", "às", "o", "os", "de", "da", "das", "do", "dos",
    "em", "na", "nas", "no", "nos", "por", "pela", "pelo", "para", "com", "que",
    "se", "e", "um", "uma", "sem",
}


class Michaelis(Fonte):
    id = "michaelis"
    nome = "Michaelis"
    tipo = "dicionario"
    descricao = "Michaelis: Moderno Dicionário da Língua Portuguesa (Editora Melhoramentos)."
    site = "https://michaelis.uol.com.br/"
    obra = "Michaelis: Moderno Dicionário da Língua Portuguesa"
    tem_nivel2 = True

    def url_busca(self, termo: str) -> str:
        # r=0, f=0, t=0: dicionário de português (não os bilíngues).
        consulta = urlencode({"r": 0, "f": 0, "t": 0, "palavra": termo}, quote_via=quote)
        return "https://michaelis.uol.com.br/busca?" + consulta

    def _consultar(self, termo: str) -> Resultado:
        resultado = self.interpretar(baixar(self.url_busca(termo)).content, termo)
        if resultado.status != "sem_resultado" or " " not in termo:
            return resultado
        # Expressão: procurar no verbete da palavra principal (até 2 tentativas).
        for palavra in _palavras_principais(termo)[:2]:
            pagina = baixar(self.url_busca(palavra)).content
            achado = self.interpretar_expressao(pagina, termo)
            if achado is not None:
                return achado
        return resultado

    # --- Leitura da página (sem internet: é o que os testes usam) ---------------

    def interpretar(self, pagina: bytes | str, termo: str) -> Resultado:
        verbete = _verbete(pagina)
        if verbete is None:
            sopa = BeautifulSoup(pagina, "lxml")
            if sopa.select_one("#content") is None:
                raise ValueError("Página do Michaelis sem a área #content")
            sugestoes = [limpar_espacos(a.get_text()) for a in sopa.select("#sugestoes-lista a")]
            return self.resultado_vazio(termo, sugestoes=sugestoes)

        palavra, numero, classes, acepcoes, etimologia = _ler_verbete(verbete)
        titulo = f"{palavra} ({numero})" if numero else palavra
        linhas = acepcoes[:MAX_ACEPCOES]
        resto = len(acepcoes) - MAX_ACEPCOES
        if resto > 0:
            linhas.append(f"(+{resto} {'acepção' if resto == 1 else 'acepções'} no site)")
        if etimologia:
            linhas.append(f"Etimologia: {etimologia}")
        detalhe = ", ".join(dict.fromkeys(_classe(c) for c in classes))
        mensagem = "O Michaelis pode ter outros verbetes com essa grafia; veja no site." if numero else ""
        termo_exibido = palavra if (palavra != termo and iguais(palavra, termo)) else ""
        item = Item(titulo, "\n".join(linhas), self.url_busca(palavra or termo), detalhe=detalhe)
        return self.resultado_ok(termo, [item], mensagem=mensagem, termo_exibido=termo_exibido)

    def interpretar_expressao(self, pagina: bytes | str, termo: str) -> Resultado | None:
        """Procura a expressão `termo` na seção EXPRESSÕES do verbete; None se não achar."""
        verbete = _verbete(pagina)
        if verbete is None:
            return None
        palavra = limpar_espacos(verbete.find("e1").get_text()) if verbete.find("e1") else ""
        for linha in _linhas(verbete):
            nome = next((n for n in linha if isinstance(n, Tag) and n.name == "ex"), None)
            if nome is None or not iguais(nome.get_text(), termo):
                continue
            resto = [n for n in linha if n is not nome and not (isinstance(n, Tag) and n.name == "sx")]
            definicao = _texto_da_linha(resto).lstrip(" ,:").strip()
            item = Item(
                limpar_espacos(nome.get_text()),
                encurtar(definicao, 400),
                self.url_busca(palavra),
                detalhe=f"expressão, no verbete {palavra}",
            )
            resultado = self.resultado_ok(termo, [item])
            return replace(resultado, url_busca=self.url_busca(palavra))
        return None


def _classe(abreviatura: str) -> str:
    """'sf' -> 'substantivo feminino'; 'sf pl' -> 'substantivo feminino plural'."""
    if abreviatura in CLASSES:
        return CLASSES[abreviatura]
    return " ".join(CLASSES.get(p, _OUTRAS_ABREVIATURAS.get(p, p)) for p in abreviatura.split())


_OUTRAS_ABREVIATURAS = {"pl": "plural", "sing": "singular", "loc": "locução", "fig": "figurado"}


def _verbete(pagina: bytes | str) -> Tag | None:
    return BeautifulSoup(pagina, "lxml").select_one("#content div.verbete")


def _linhas(verbete: Tag) -> list[list]:
    """Divide o verbete nas partes separadas por <br>."""
    linhas: list[list] = []
    atual: list = []
    for no in verbete.children:
        if isinstance(no, Tag) and no.name == "br":
            if atual:
                linhas.append(atual)
            atual = []
        elif isinstance(no, Tag) or (isinstance(no, NavigableString) and no.strip()):
            atual.append(no)
    if atual:
        linhas.append(atual)
    return linhas


def _texto_da_linha(nos: list) -> str:
    """Texto de uma parte do verbete, sem citações literárias e com rubricas entre colchetes."""
    fragmento = BeautifulSoup("<div>" + "".join(str(n) for n in nos) + "</div>", "lxml").div
    for citacao in fragmento.find_all(["abt", "abf"]):
        citacao.decompose()
    for rubrica in fragmento.find_all(["ra", "rn"]):
        rubrica.replace_with(f"[{limpar_espacos(rubrica.get_text())}]")
    for remissao in fragmento.find_all("rmt"):
        if limpar_espacos(remissao.get_text()) == "V":
            remissao.replace_with("Ver")
    for indice in fragmento.find_all(["rdi", "ei"]):
        indice.replace_with(f" ({limpar_espacos(indice.get_text())})")
    texto = limpar_espacos(fragmento.get_text(""))
    texto = re.sub(r"\s+([.,;:)])", r"\1", texto)
    texto = re.sub(r"\(\s+", "(", texto)
    texto = re.sub(r"(?<=[^\s(\[])\[", " [", texto)  # "a)[Náut]" -> "a) [Náut]"
    # Sobras de citações removidas: "regras: ." ou "literária: . ." -> "regras."
    texto = re.sub(r"(?:\s*[:;,.])*\s*\.\s*$", ".", texto)
    return texto.rstrip(" :;,")


def _ler_verbete(verbete: Tag) -> tuple[str, str, list[str], list[str], str]:
    """Palavra, número do homônimo, classes gramaticais, acepções e etimologia."""
    palavra = limpar_espacos(verbete.find("e1").get_text()) if verbete.find("e1") else ""
    numero = limpar_espacos(verbete.find("ei").get_text()) if verbete.find("ei") else ""
    classes: list[str] = []
    acepcoes: list[str] = []
    etimologia = ""
    secao = "acepcoes"
    for linha in _linhas(verbete):
        tags = {n.name for n in linha if isinstance(n, Tag)}
        if "sx" in tags:  # começo das EXPRESSÕES
            secao = "expressoes"
            continue
        if "sm" in tags:  # ETIMOLOGIA
            etimologia = _texto_da_linha([n for n in linha if not (isinstance(n, Tag) and n.name == "sm")])
            secao = "fim"
            continue
        if secao != "acepcoes":
            continue
        if "cg" in tags:
            classes.extend(limpar_espacos(n.get_text()) for n in linha if isinstance(n, Tag) and n.name == "cg")
            continue
        numero_acepcao = next((n for n in linha if isinstance(n, Tag) and n.name == "acn"), None)
        if numero_acepcao is None:
            continue  # palavra, divisão silábica etc.
        resto = [n for n in linha if n is not numero_acepcao]
        texto = _texto_da_linha(resto)
        if texto:
            n = limpar_espacos(numero_acepcao.get_text())
            acepcoes.append(encurtar(f"{n}. {texto}", TAMANHO_ACEPCAO))
    return palavra, numero, classes, acepcoes, etimologia


def _palavras_principais(termo: str) -> list[str]:
    """Palavras da expressão que podem ser o verbete principal, das mais longas às mais curtas."""
    palavras = [p for p in termo.split() if normalizar(p) not in _PALAVRAS_VAZIAS and len(p) > 2]
    return sorted(dict.fromkeys(palavras), key=len, reverse=True)
