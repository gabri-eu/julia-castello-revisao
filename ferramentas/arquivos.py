"""Leitura do texto de arquivos enviados (.docx e .txt), sem bibliotecas extras.

Um .docx é um .zip; o texto fica em word/document.xml, um parágrafo por <w:p>.
Texto apagado no controle de alterações (<w:delText>) fica de fora; texto
inserido entra. Notas de rodapé e caixas de texto não entram.
"""

from __future__ import annotations

import io
import zipfile

from lxml import etree

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ArquivoInvalido(Exception):
    """Arquivo que não deu para ler (mensagem pronta para mostrar)."""


def texto_de_docx(dados: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as pacote:
            xml = pacote.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as erro:
        raise ArquivoInvalido("Não consegui abrir este .docx. Ele foi salvo pelo Word?") from erro

    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
    raiz = etree.fromstring(xml, parser)
    paragrafos = []
    for p in raiz.iter(f"{_W}p"):
        partes = []
        for no in p.iter(f"{_W}t", f"{_W}tab", f"{_W}br", f"{_W}noBreakHyphen"):
            if no.tag == f"{_W}t":
                partes.append(no.text or "")
            elif no.tag == f"{_W}tab":
                partes.append("\t")
            elif no.tag == f"{_W}br":
                partes.append("\n")
            else:
                partes.append("-")
        paragrafos.append("".join(partes))
    return "\n".join(paragrafos).strip("\n")


def texto_de_arquivo(nome: str, dados: bytes) -> str:
    nome = nome.lower()
    if nome.endswith(".docx"):
        return texto_de_docx(dados)
    if nome.endswith(".txt"):
        for codificacao in ("utf-8-sig", "cp1252"):
            try:
                return dados.decode(codificacao)
            except UnicodeDecodeError:
                continue
    raise ArquivoInvalido("Envie um arquivo .docx (Word) ou .txt.")
