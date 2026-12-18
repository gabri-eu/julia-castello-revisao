"""Funções de texto usadas no app inteiro.

- limpar o termo digitado;
- comparar palavras sem ligar para acentos e maiúsculas;
- recortar um trecho curto em volta do termo procurado;
- marcar o termo dentro do trecho (para destacar na tela).
"""

from __future__ import annotations

import html
import re
import unicodedata
from functools import lru_cache

from bs4 import BeautifulSoup, Tag

_ESPACOS = re.compile(r"\s+")

# Pontuação que costuma vir "grudada" quando se copia uma palavra de um texto.
# Pontos e hífens ficam de fora de propósito: "a.C.", "etc.", "pré-".
_PONTAS = "\"'“”‘’«»‹›,;:!?()[]{}<>…*_`´ "


@lru_cache(maxsize=4096)
def _dobrar_letra(letra: str) -> str:
    """'É' -> 'e'. Devolve sempre 1 caractere (para manter as posições)."""
    base = "".join(
        c for c in unicodedata.normalize("NFD", letra) if not unicodedata.combining(c)
    )
    if len(base) != 1:
        base = letra
    minuscula = base.lower()
    return minuscula if len(minuscula) == 1 else base


def dobrar(texto: str) -> str:
    """Minúsculas e sem acentos, com o MESMO tamanho do texto original.

    Por manter o tamanho, a posição de uma palavra em `dobrar(texto)` é a
    mesma no texto original — útil para recortar e destacar trechos.
    """
    return "".join(_dobrar_letra(c) for c in texto)


def sem_acentos(texto: str) -> str:
    """'Exceção' -> 'Excecao' (mantém maiúsculas)."""
    return "".join(
        c
        for c in unicodedata.normalize("NFD", texto)
        if not unicodedata.combining(c)
    )


def limpar_espacos(texto: str) -> str:
    """Troca qualquer sequência de espaços/quebras por um espaço só."""
    return _ESPACOS.sub(" ", texto or "").strip()


def normalizar(texto: str) -> str:
    """Forma de comparação: 'À  Toa' -> 'a toa'."""
    return limpar_espacos(dobrar(unicodedata.normalize("NFC", texto or "")))


def iguais(a: str, b: str) -> bool:
    """Compara ignorando acentos, maiúsculas e espaços extras."""
    return normalizar(a) == normalizar(b)


def limpar_termo(termo: str) -> str:
    """Prepara o que foi digitado para a busca.

    Tira espaços extras e aspas/pontuação das pontas (comum ao copiar de um
    texto): '“exceção”,' -> 'exceção'.
    """
    termo = unicodedata.normalize("NFC", termo or "")
    return limpar_espacos(termo).strip(_PONTAS)


def primeira_letra(termo: str) -> str:
    """Letra inicial sem acento, em minúscula ('Ônibus' -> 'o'); '' se não for letra."""
    for c in dobrar(termo):
        if c.isalpha():
            return c if "a" <= c <= "z" else ""
        if not c.isspace():
            return ""
    return ""


def localizar(texto: str, termo: str) -> int:
    """Posição da 1ª ocorrência do termo (ignorando acentos/maiúsculas), ou -1.

    Prefere a palavra inteira ('fim' não casa com 'confim'); se não houver,
    aceita como parte de palavra.
    """
    alvo = normalizar(termo)
    if not alvo:
        return -1
    base = dobrar(texto)
    achado = re.search(r"(?<!\w)" + re.escape(alvo) + r"(?!\w)", base)
    if achado:
        return achado.start()
    return base.find(alvo)


def encurtar(texto: str, limite: int) -> str:
    """Corta em até `limite` caracteres, sem partir palavras, com reticências."""
    texto = limpar_espacos(texto)
    if len(texto) <= limite:
        return texto
    corte = texto.rfind(" ", 0, limite)
    if corte < limite * 0.6:
        corte = limite
    return texto[:corte].rstrip(" ,;:") + " …"


def trecho_com_termo(texto: str, termo: str, tamanho: int = 320) -> str:
    """Recorta cerca de `tamanho` caracteres em volta da 1ª ocorrência do termo.

    Tenta começar no início da frase; se o termo não aparece, devolve o começo
    do texto. Os cortes são marcados com reticências.
    """
    texto = limpar_espacos(texto)
    if len(texto) <= tamanho:
        return texto
    pos = localizar(texto, termo)
    if pos < 0:
        return encurtar(texto, tamanho)

    # Início: preferir o começo da frase onde o termo está, se não for longe.
    inicio = max(0, pos - tamanho // 3)
    fim_frase = max(texto.rfind(sep, inicio, pos) for sep in (". ", "! ", "? ", ": "))
    if fim_frase != -1:
        inicio = fim_frase + 2
    elif inicio > 0:
        espaco = texto.find(" ", inicio, pos)
        inicio = espaco + 1 if espaco != -1 else inicio

    fim = min(len(texto), inicio + tamanho)
    if fim < len(texto):
        espaco = texto.rfind(" ", pos + len(termo), fim)
        if espaco != -1:
            fim = espaco

    trecho = texto[inicio:fim].strip()
    if inicio > 0:
        trecho = "… " + trecho
    if fim < len(texto):
        trecho = trecho.rstrip(" ,;:") + " …"
    return trecho


def destacar_html(texto: str, termo: str) -> str:
    """Escapa o texto para HTML e envolve as ocorrências do termo em <mark>.

    A comparação ignora acentos e maiúsculas: buscar 'excecao' destaca
    'exceção'. Quebras de linha viram <br>.
    """
    alvo = normalizar(termo)
    if not texto:
        return ""
    if not alvo:
        return html.escape(texto).replace("\n", "<br>")
    base = dobrar(texto)
    # Espaços do termo casam com qualquer espaço do texto.
    padrao = r"(?<!\w)" + r"\s+".join(re.escape(p) for p in alvo.split(" ")) + r"(?!\w)"
    partes: list[str] = []
    ultimo = 0
    for achado in re.finditer(padrao, base):
        partes.append(html.escape(texto[ultimo : achado.start()]))
        partes.append("<mark>" + html.escape(texto[achado.start() : achado.end()]) + "</mark>")
        ultimo = achado.end()
    partes.append(html.escape(texto[ultimo:]))
    return "".join(partes).replace("\n", "<br>")


# Tags que separam blocos de texto (viram espaço/quebra ao extrair o texto).
_BLOCOS = [
    "p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
    "tr", "td", "th", "table", "blockquote", "section", "article", "dd", "dt",
]


def texto_de_html(fragmento: str | Tag | None) -> str:
    """Extrai o texto de um pedaço de HTML, em uma linha só.

    Diferente de `get_text(" ")`, não cria espaços no meio de palavras
    ('ex<i>ce</i>ção' continua 'exceção'), mas separa parágrafos.
    """
    if fragmento is None:
        return ""
    sopa = BeautifulSoup(str(fragmento), "lxml")
    for lixo in sopa.find_all(["script", "style", "noscript"]):
        lixo.decompose()
    for quebra in sopa.find_all("br"):
        quebra.replace_with("\n")
    for bloco in sopa.find_all(_BLOCOS):
        bloco.insert_after("\n")
    return limpar_espacos(sopa.get_text(""))
