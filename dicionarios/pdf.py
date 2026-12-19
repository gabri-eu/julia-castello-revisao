"""O que a importação aproveita do PDF original de uma obra (só na hora de importar).

Usa o `pdftotext` (pacote poppler-utils) para ler o texto do PDF e tirar dele:
- a página IMPRESSA de cada página do PDF (o número no rodapé/cabeçalho). Nem
  sempre coincidem: o PDF da Câmara, por exemplo, não tem as páginas em branco
  antes de cada capítulo, e a p. 49 impressa é a 46ª do arquivo;
- as palavras do texto, para decidir se "obri" + quebra de linha + "gatoriedade"
  é uma palavra partida ("obrigatoriedade") ou duas ("de" + "ser");
- os títulos das seções numeradas ("6.2 Exposição de Motivos"), para dar nome
  completo a subseções de título genérico ("Definição e finalidade").
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


def _dobrar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in texto if not unicodedata.combining(c))


@dataclass
class TextoDoPdf:
    paginas: list[str]  # texto de cada página (índice 0 = página 1 do arquivo)
    impressas: dict[int, int] = field(default_factory=dict)  # página do PDF -> impressa
    palavras: set[str] = field(default_factory=set)
    corrido: str = ""  # o texto todo, minúsculo e com espaços simples
    secoes: dict[str, str] = field(default_factory=dict)  # "6.2" -> "Exposição de Motivos"

    @classmethod
    def ler(cls, caminho: Path) -> "TextoDoPdf":
        saida = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", str(caminho), "-"], capture_output=True, check=True
        ).stdout.decode("utf-8")
        return cls.de_texto(saida.split("\f"))

    @classmethod
    def de_texto(cls, paginas: list[str]) -> "TextoDoPdf":
        texto = "\n".join(paginas)
        pdf = cls(
            paginas=paginas,
            impressas=_numeracao(paginas),
            palavras={p.casefold() for p in re.findall(r"\w+", texto)},
            corrido=re.sub(r"\s+", " ", texto.casefold()),
            secoes=_secoes("\n".join(paginas[: max(3, len(paginas) * 15 // 100)])),
        )
        return pdf

    def impressa(self, pagina_pdf: int) -> int:
        return self.impressas.get(pagina_pdf, pagina_pdf)

    def e_palavra(self, palavra: str) -> bool:
        return palavra.casefold() in self.palavras

    def tem_sequencia(self, *palavras: str) -> bool:
        return " ".join(p.casefold() for p in palavras) in self.corrido


def _numeracao(paginas: list[str]) -> dict[int, int]:
    """Página do PDF -> página impressa, lida do número sozinho numa linha.

    A diferença entre as duas só cresce (páginas em branco omitidas), então,
    entre os candidatos de cada página, vale o mais perto da diferença anterior;
    páginas sem número herdam a diferença da anterior.
    """
    impressas: dict[int, int] = {}
    diferenca = 0
    for indice, texto in enumerate(paginas, start=1):
        numeros = [int(n) for n in re.findall(r"(?m)^\s*(\d{1,4})\s*$", texto)]
        candidatos = [n - indice for n in numeros if 0 <= n - indice - diferenca <= 4]
        if candidatos:
            diferenca = min(candidatos, key=lambda d: d - diferenca)
        impressas[indice] = indice + diferenca
    return impressas


def _secoes(texto: str) -> dict[str, str]:
    """Títulos das seções numeradas, lidos do sumário (nas primeiras páginas).

    O sumário às vezes corta títulos longos; serve para reconhecer a seção, e o
    título completo sai do próprio texto.
    """
    secoes: dict[str, str] = {}
    padrao = re.compile(r"(?m)^\s*(\d{1,2}(?:\.\d{1,2}){0,3})\.?[ \t]+([A-ZÀ-Ý“\"][^\n]{2,100}?)[\s.\ufffd]*\d*\s*$")
    for numero, titulo in padrao.findall(texto):
        titulo = re.sub(r"[\s.\ufffd_]+$", "", titulo).strip()
        if numero not in secoes and not titulo.startswith(("Disponível", "Sobre o assunto")):
            secoes[numero] = titulo
    return secoes
