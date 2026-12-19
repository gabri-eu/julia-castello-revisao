"""Aulete: Dicionário Caldas Aulete (Aulete Digital).

Como a página funciona (conferido em dez/2026):
- endereço: https://www.aulete.com.br/<termo> (sempre código 200);
- o verbete atualizado fica em `#definicao_verbete_homologado form`, com um `p` por
  linha: cabeçalho do homônimo (`<strong>manga</strong><sup>1</sup>`), classe
  (`p.classificacao1`), acepções (`span.numdef` + `span.textodef`, exemplos em
  `span.ex`), notas (`p.notaverb`: plural, etimologia) e locuções
  (`p.marginNoloc`, nome em `span.noloc`);
- `#definicao_verbete_homologado_original` é o texto da 1ª edição (grafia antiga):
  o app ignora;
- não encontrado: "Não foi encontrado o verbete ... o verbete mais próximo do
  pesquisado ?" seguido do verbete mais próximo na ordem alfabética. Sem acento
  ("excecao") ou com grafia antiga ("idéia"), o mais próximo é a palavra certa;
- expressões ("a fim de") não têm página: ficam como locução no verbete da
  palavra principal ("fim").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote

from bs4 import BeautifulSoup, Tag

from fontes.base import Fonte, Item, Resultado
from fontes.michaelis import _palavras_principais
from utils.http import baixar
from utils.texto import encurtar, iguais, limpar_espacos, texto_de_html

MAX_ACEPCOES = 5
TAMANHO_ACEPCAO = 240

# Abreviaturas de classe gramatical do Aulete.
CLASSES = {
    "sf.": "substantivo feminino",
    "sm.": "substantivo masculino",
    "s2g.": "substantivo de dois gêneros",
    "s2n.": "substantivo de dois números",
    "smf.": "substantivo masculino e feminino",
    "sf.pl.": "substantivo feminino plural",
    "sm.pl.": "substantivo masculino plural",
    "a.": "adjetivo",
    "a2g.": "adjetivo de dois gêneros",
    "a2g.2n.": "adjetivo de dois gêneros e dois números",
    "adv.": "advérbio",
    "v.": "verbo",
    "td.": "verbo transitivo direto",
    "ti.": "verbo transitivo indireto",
    "tdi.": "verbo transitivo direto e indireto",
    "int.": "verbo intransitivo",
    "prep.": "preposição",
    "conj.": "conjunção",
    "interj.": "interjeição",
    "pron.": "pronome",
    "num.": "numeral",
    "art.": "artigo",
}

_NAO_ENCONTRADO = "Não foi encontrado o verbete"


@dataclass
class _Entrada:
    palavra: str
    numero: str = ""
    classes: list[str] = field(default_factory=list)
    acepcoes: list[str] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)
    locucoes: list[tuple[str, list[str]]] = field(default_factory=list)


class Aulete(Fonte):
    id = "aulete"
    nome = "Aulete"
    tipo = "dicionario"
    descricao = "Dicionário Caldas Aulete, na versão digital atualizada (Aulete Digital)."
    site = "https://www.aulete.com.br/"
    obra = "Dicionário Caldas Aulete"
    tem_nivel2 = True

    def url_busca(self, termo: str) -> str:
        return "https://www.aulete.com.br/" + quote(termo, safe="")

    def _consultar(self, termo: str) -> Resultado:
        resultado = self.interpretar(baixar(self.url_busca(termo)).content, termo)
        if resultado.status != "sem_resultado" or " " not in termo.strip():
            return resultado
        # Expressão: procura como locução no verbete da palavra principal.
        for palavra in _palavras_principais(termo)[:2]:
            locucoes = self.locucoes(baixar(self.url_busca(palavra)).content, termo, palavra)
            if locucoes:
                return self.resultado_ok(termo, locucoes)
        return self.resultado_vazio(termo)

    # --- Leitura da página (sem internet: é o que os testes usam) ---------------

    def interpretar(self, pagina: bytes | str, termo: str) -> Resultado:
        form = _area(pagina)
        palavra_da_pagina = termo
        termo_exibido = ""
        if _NAO_ENCONTRADO in form.get_text():
            proxima = _verbete_mais_proximo(form)
            if not (proxima and iguais(proxima, termo)):
                return self.resultado_vazio(termo, sugestoes=[proxima] if proxima else [])
            # Sem acento ou grafia antiga: o mais próximo é a forma registrada.
            palavra_da_pagina = termo_exibido = proxima

        entradas = [e for e in _entradas(form, palavra_da_pagina) if e.acepcoes or e.locucoes]
        if not entradas:
            return self.resultado_vazio(termo)

        url = self.url_busca(termo_exibido or termo)
        exatos, locucoes, outros = [], [], []
        for entrada in entradas:
            titulo = f"{entrada.palavra} ({entrada.numero})" if entrada.numero else entrada.palavra
            linhas = entrada.acepcoes[:MAX_ACEPCOES]
            resto = len(entrada.acepcoes) - MAX_ACEPCOES
            if resto > 0:
                linhas.append(f"(+{resto} {'acepção' if resto == 1 else 'acepções'} no site)")
            linhas.extend(entrada.notas)
            item = Item(titulo, "\n".join(linhas), url, detalhe=", ".join(entrada.classes))
            if entrada.acepcoes:
                (exatos if iguais(entrada.palavra, palavra_da_pagina) else outros).append(item)
            locucoes.extend(_itens_de_locucao(entrada, termo, url))

        itens = exatos + locucoes + outros
        extra = len(itens) - self.max_itens
        mensagem = f"Há mais {extra} verbete{'s' if extra > 1 else ''} no site." if extra > 0 else ""
        if termo_exibido:
            mensagem = f"A grafia “{termo}” não consta no Aulete; veja acima a forma registrada. {mensagem}".strip()
        return self.resultado_ok(termo, itens, mensagem=mensagem, termo_exibido=termo_exibido)

    def locucoes(self, pagina: bytes | str, termo: str, palavra: str) -> list[Item]:
        """Locuções iguais ao termo dentro do verbete de `palavra`."""
        form = _area(pagina)
        if _NAO_ENCONTRADO in form.get_text():
            return []
        url = self.url_busca(palavra)
        itens: list[Item] = []
        for entrada in _entradas(form, palavra):
            itens.extend(_itens_de_locucao(entrada, termo, url))
        return itens


def _area(pagina: bytes | str) -> Tag:
    sopa = BeautifulSoup(pagina, "lxml", from_encoding="utf-8" if isinstance(pagina, bytes) else None)
    area = sopa.select_one("#definicao_verbete_homologado")
    if area is None:
        raise ValueError("Página do Aulete sem a área #definicao_verbete_homologado")
    return area.select_one("form") or area


def _verbete_mais_proximo(form: Tag) -> str:
    """Na página de 'não encontrado': o 2º negrito é o verbete mais próximo."""
    negritos = [limpar_espacos(s.get_text()) for s in form.select(":scope > span.textodef > strong")]
    return negritos[1] if len(negritos) > 1 else ""


def _entradas(form: Tag, palavra_padrao: str) -> list[_Entrada]:
    entradas: list[_Entrada] = []
    atual: _Entrada | None = None
    for p in form.find_all("p", recursive=False):
        classes = p.get("class") or []
        tem_acepcao = p.select_one(".numdef") is not None
        negrito = p.find("strong", recursive=False)
        if negrito is not None and not tem_acepcao and "marginNoloc" not in classes:
            numero = p.find("sup")
            atual = _Entrada(limpar_espacos(negrito.get_text()), limpar_espacos(numero.get_text()) if numero else "")
            entradas.append(atual)
            continue
        if atual is None:
            atual = _Entrada(palavra_padrao)
            entradas.append(atual)
        if "classificacao1" in classes:
            classe = limpar_espacos(p.get_text())
            if classe:
                atual.classes.append(CLASSES.get(classe, classe))
        elif "notaverb" in classes:
            nota = limpar_espacos(p.get_text(" "))
            if nota and not nota.startswith("[F.:"):  # etimologia fica no site
                atual.notas.append(re.sub(r"\s+([.,;:\]])", r"\1", nota))
        elif "marginNoloc" in classes:
            nome = texto_de_html(p.select_one(".noloc"))
            if nome:
                atual.locucoes.append((nome, _sentidos(p)))
        elif tem_acepcao:
            numero = limpar_espacos(p.select_one(".numdef").get_text()).rstrip(".")
            texto = _texto_sem_exemplos(p, ".numdef")
            if texto:
                atual.acepcoes.append(encurtar(f"{numero}. {texto}", TAMANHO_ACEPCAO))
    return entradas


def _texto_sem_exemplos(p: Tag, *tirar: str) -> str:
    copia = BeautifulSoup(str(p), "lxml").p
    for sobra in copia.select(", ".join((".ex", ".cochete", "a[rel=lightbox]", *tirar))):
        sobra.decompose()
    texto = limpar_espacos(copia.get_text(" "))
    return re.sub(r"\s+([.,;:])", r"\1", texto).strip(" :")


def _sentidos(p: Tag) -> list[str]:
    """Sentidos de uma locução: o texto depois de cada número."""
    sentidos = []
    for numero in p.select(".numdef"):
        partes = []
        for irmao in numero.next_siblings:
            if isinstance(irmao, Tag) and ("numdef" in (irmao.get("class") or []) or irmao.name == "br"):
                break
            if isinstance(irmao, Tag) and (irmao.get("class") or [""])[0] in ("ex", "cochete"):
                continue
            partes.append(irmao.get_text(" ") if isinstance(irmao, Tag) else str(irmao))
        texto = limpar_espacos(" ".join(partes))
        if texto:
            sentidos.append(encurtar(f"{limpar_espacos(numero.get_text())}. {texto}", TAMANHO_ACEPCAO))
    return sentidos


def _formas(nome: str) -> set[str]:
    """Formas de uma locução: 'A fim (de)' -> {'A fim', 'A fim de'}; 'Fim de/do mundo' -> 2 formas."""
    formas = {re.sub(r"\s*\([^)]*\)", "", nome), re.sub(r"[()]", "", nome)}
    resultado = set()
    for forma in formas:
        palavras = [p.split("/") for p in forma.split()]
        combinacoes = [[]]
        for opcoes in palavras:
            combinacoes = [c + [o] for c in combinacoes for o in opcoes]
        resultado.update(" ".join(c) for c in combinacoes)
    return resultado


def _itens_de_locucao(entrada: _Entrada, termo: str, url: str) -> list[Item]:
    achadas = [
        (nome, sentidos)
        for nome, sentidos in entrada.locucoes
        if any(iguais(forma, termo) for forma in _formas(nome))
    ]
    achadas.sort(key=lambda par: not iguais(par[0], termo))  # o nome exato vem primeiro
    return [
        Item(nome, "\n".join(sentidos), url, detalhe=f"locução, no verbete {entrada.palavra}")
        for nome, sentidos in achadas
    ]
