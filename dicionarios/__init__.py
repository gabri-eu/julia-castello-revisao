"""Dicionários locais: obras extraídas de PDF e guardadas no próprio projeto.

Todos seguem o MESMO contrato, para que a busca funcione igual em qualquer um
sem conhecer a estrutura da obra. Cada dicionário é um arquivo JSON nesta pasta:

    {
      "obra": "Manual de Comunicação",
      "autor": "BRASIL. Senado Federal. Secretaria de Comunicação Social",
      "local_editora_ano": "Brasília, DF: Senado Federal, 2023",
      "pdf": "https://.../manual_comunicacao.pdf",
      "categorias": {"estilo": "Redação e estilo", "vocabulário": "Vocabulário"},
      "verbetes": [
        {"titulo": "A fim de/afim", "categoria": "estilo",
         "conteudo": "A locução a fim de ...", "paginas": [46]},
        ...
      ]
    }

- titulo: o título do verbete, como na obra;
- categoria: o agrupamento do verbete na obra (ex.: estilo, vocabulário); o nome
  mostrado na tela vem de "categorias";
- conteudo: o texto do verbete, numa linha só;
- paginas: as páginas IMPRESSAS onde o verbete está, [início, fim] ou [página];
- pagina_pdf (só quando difere da impressa): a página do ARQUIVO onde o verbete
  começa, para o link abrir no lugar certo.

Para criar um JSON a partir de uma extração nova, veja `dicionarios/importar.py`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from utils.texto import dobrar, limpar_espacos

PASTA = Path(__file__).parent

# Palavras que sozinhas não servem para achar nada ("a", "de"...): numa busca de
# várias palavras, só as outras contam.
_VAZIAS = {
    "a", "o", "as", "os", "e", "de", "da", "do", "das", "dos", "em", "no", "na",
    "nos", "nas", "um", "uma", "para", "por", "com", "que", "se", "ao", "aos", "ou",
}


@dataclass(frozen=True)
class Verbete:
    titulo: str
    categoria: str
    conteudo: str
    paginas: tuple[int, ...] = ()
    pagina_pdf: int | None = None  # quando a numeração do arquivo difere da impressa

    @property
    def paginas_texto(self) -> str:
        """(46,) -> '46'; (46, 47, 48) -> '46-48'."""
        if not self.paginas:
            return ""
        primeira, ultima = min(self.paginas), max(self.paginas)
        return str(primeira) if primeira == ultima else f"{primeira}-{ultima}"


@dataclass(frozen=True)
class Dicionario:
    obra: str
    autor: str
    local_editora_ano: str
    pdf: str
    verbetes: tuple[Verbete, ...]
    categorias: tuple[tuple[str, str], ...] = ()  # (chave, nome na tela)

    def nome_da_categoria(self, verbete: Verbete) -> str:
        return dict(self.categorias).get(verbete.categoria, verbete.categoria.capitalize())

    def url_da_pagina(self, verbete: Verbete) -> str:
        """Link para o PDF já aberto na página do verbete."""
        if not self.pdf or not verbete.paginas:
            return self.pdf
        return f"{self.pdf}#page={verbete.pagina_pdf or min(verbete.paginas)}"

    def buscar(self, termo: str) -> list[Verbete]:
        """Verbetes que tratam do termo, do mais ao menos relevante.

        Ordem: título igual ao termo (ou a uma das formas: "A fim de/afim"),
        depois título que contém o termo, depois verbetes que citam o termo no
        texto (mais citações primeiro). Ignora acentos, maiúsculas e hífens.
        """
        alvo = _forma_de_busca(termo)
        if not alvo:
            return []
        palavras = [p for p in alvo.split() if p not in _VAZIAS]
        so_no_titulo = not palavras  # "a", "de": no texto, casaria com tudo

        pontuados: list[tuple[int, Verbete]] = []
        for verbete, titulo, formas, conteudo in _indice(self):
            pontos = 0
            if alvo in formas:
                pontos = 1000
            elif _contem(titulo, alvo):
                pontos = 500 - min(len(titulo), 100)  # títulos mais curtos primeiro
            elif not so_no_titulo:
                vezes = len(_achar(alvo).findall(conteudo))
                if vezes:
                    pontos = 100 + min(vezes, 20)
                elif len(palavras) > 1 and all(_contem(conteudo, p) for p in palavras):
                    pontos = 10
            if pontos:
                pontuados.append((pontos, verbete))
        pontuados.sort(key=lambda par: (-par[0], dobrar(par[1].titulo)))
        return [verbete for _, verbete in pontuados]


def carregar(nome: str) -> Dicionario:
    """Lê dicionarios/<nome>.json (só uma vez por execução do app)."""
    return _carregar(nome)


@lru_cache(maxsize=None)
def _carregar(nome: str) -> Dicionario:
    dados = json.loads((PASTA / f"{nome}.json").read_text(encoding="utf-8"))
    verbetes = tuple(
        Verbete(v["titulo"], v["categoria"], v["conteudo"], tuple(v.get("paginas", ())), v.get("pagina_pdf"))
        for v in dados["verbetes"]
    )
    return Dicionario(
        obra=dados["obra"],
        autor=dados.get("autor", ""),
        local_editora_ano=dados.get("local_editora_ano", ""),
        pdf=dados.get("pdf", ""),
        verbetes=verbetes,
        categorias=tuple(dados.get("categorias", {}).items()),
    )


# --- Comparação de textos -----------------------------------------------------------


def _forma_de_busca(texto: str) -> str:
    """'Abaixo-Assinado!' -> 'abaixo assinado' (sem acentos, hífens nem pontuação)."""
    texto = dobrar(texto or "")
    texto = re.sub(r"[-‐‑‒–—/]", " ", texto)
    texto = re.sub(r"[^\w\s]", " ", texto)
    return limpar_espacos(texto)


@lru_cache(maxsize=512)
def _achar(trecho: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(trecho) + r"(?!\w)")


def _contem(texto: str, trecho: str) -> bool:
    return _achar(trecho).search(texto) is not None


def _formas_do_titulo(titulo: str) -> set[str]:
    """'A fim de/afim' -> {'a fim de/afim', 'a fim de', 'afim'}; ignora '(APP)'."""
    sem_parenteses = re.sub(r"\([^)]*\)", " ", titulo)
    partes = [titulo, sem_parenteses, *re.split(r"[/,]", sem_parenteses)]
    return {f for f in (_forma_de_busca(p) for p in partes) if f}


@lru_cache(maxsize=None)
def _indice(dicionario: Dicionario) -> tuple[tuple[Verbete, str, frozenset[str], str], ...]:
    """Formas já normalizadas de cada verbete (calculadas uma vez só)."""
    return tuple(
        (v, _forma_de_busca(v.titulo), frozenset(_formas_do_titulo(v.titulo)), _forma_de_busca(v.conteudo))
        for v in dicionario.verbetes
    )
