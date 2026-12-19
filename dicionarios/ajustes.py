"""Ajustes próprios de cada obra, aplicados na importação antes da limpeza geral.

Cada extração de PDF tem seus vícios (cabeçalhos repetidos, notas de rodapé no
meio do texto, seções que ficaram grudadas na anterior...). O que é comum a
todas fica em importar.py; aqui fica o que é de uma obra só.

Cada ajuste recebe e devolve a lista de entradas:
    {"titulo", "categoria", "texto" (com as quebras de linha), "paginas" (do PDF)}
e pode acrescentar "numero" (a numeração da seção, ex.: "6.2.1"), usada para
dar nome completo a títulos genéricos ("Definição e finalidade").
"""

from __future__ import annotations

import re
from typing import Callable

from dicionarios.pdf import TextoDoPdf, _dobrar

Entrada = dict
Ajuste = Callable[[list[Entrada], "TextoDoPdf | None"], list[Entrada]]


def separar_numero(entrada: Entrada) -> Entrada:
    """'1.1 Impessoalidade' -> titulo 'Impessoalidade', numero '1.1'."""
    achado = re.match(r"(\d{1,2}(?:\.\d{1,2})*)\s+(\S.*)", entrada["titulo"])
    if achado:
        entrada = {**entrada, "numero": achado[1], "titulo": achado[2].strip()}
    return entrada


def _sem_folios(texto: str, folios: set[int]) -> str:
    """Tira as linhas que são só o número de uma das páginas do verbete."""
    return "\n".join(
        linha for linha in texto.split("\n") if not (linha.strip().isdigit() and int(linha.strip()) in folios)
    )


# --- Câmara dos Deputados: Manual de redação: documentos administrativos (2023) ---------


def camara(entradas: list[Entrada], pdf: TextoDoPdf | None) -> list[Entrada]:
    saida = []
    for entrada in entradas:
        texto = entrada["texto"]
        if entrada["titulo"].startswith("Capítulo") or entrada["titulo"] == "Introdução":
            # Abertura de capítulo: tira o número da página e o título em maiúsculas.
            texto = re.sub(r"^\s*\d+\s*\n(CAPÍTULO \d+|INTRODUÇÃO)\s*\n([A-ZÀ-Ý ]+\n)?", "", texto)
        else:
            texto = re.split(r"\nCAPÍTULO \d+\n", texto)[0]  # a abertura do capítulo seguinte
        texto = texto.replace("A Linguagem na\nComunicação Oficial", "")  # cabeçalho corrente
        texto = re.sub(r"MODELO DE DIAGRAMAÇÃO PADRÃO[\s\S]*?Fonte: elaboração própria\.", "", texto)
        texto = texto.split("\nREFERÊNCIAS\n")[0]  # a bibliografia veio junto do último item
        if pdf:
            texto = _sem_folios(texto, {pdf.impressa(p) for p in range(min(entrada["paginas"]), max(entrada["paginas"]) + 1)})
        saida.append(separar_numero({**entrada, "texto": texto}))
    return saida


# --- Presidência da República: Manual de Redação, 3ª ed. (2018) -------------------------

_CAPITULO = re.compile(r"Capítulo [IVX]+\s*_{3,}[\s\S]*?_{3,}[ \t]*\n(?:[ \t]*\d*[ \t]*\n)*")
_NOTA = re.compile(r"\n[ \t]{20,}\n\d{1,2} [\s\S]*?(?=\n[ \t]*\d{1,3}[ \t]*\n|\Z)")
_EXEMPLOS_DE_LEIAUTE = ("Seguem exemplos de Ofício:", "Exemplo de exposição de motivos:", "Exemplo de mensagem:")
# Títulos que se repetem no manual e precisam do nome da seção-mãe.
_INTRODUCOES = {"4": "Comunicações oficiais: introdução", "26": "Processo legislativo: introdução"}


def presidencia(entradas: list[Entrada], pdf: TextoDoPdf | None) -> list[Entrada]:
    secoes = pdf.secoes if pdf else {}
    saida: list[Entrada] = []
    for entrada in entradas:
        if entrada["titulo"] == "2 O que é redação oficial":
            continue  # a extração repetiu aqui as seções 1 a 3, que já vêm do item 1
        texto = _CAPITULO.sub("\n", entrada["texto"])
        texto = texto.split("\nBibliografia")[0]
        for marca in _EXEMPLOS_DE_LEIAUTE:  # modelos de página, sem texto corrido
            texto = texto.split(marca)[0]
        texto = _NOTA.sub("\n", texto)
        numero = separar_numero(entrada).get("numero", "")
        nota_no_inicio = re.match(r"\s*(\d{1,2}) \S", texto)
        if nota_no_inicio and nota_no_inicio[1] != numero.split(".")[0]:
            # A entrada começou numa nota de rodapé: o texto dela vem depois.
            texto = re.split(r"\n[ \t]*\d{1,3}[ \t]*\n", texto, maxsplit=1)[-1] if re.search(
                r"\n[ \t]*\d{1,3}[ \t]*\n", texto
            ) else ""
        for parte in _dividir_por_secoes({**entrada, "texto": texto}, secoes):
            if parte.get("numero") in ("12.1", "12.2"):
                saida.extend(_dividir_lista(parte))
            else:
                saida.append(parte)
    for entrada in saida:
        entrada.pop("linhas", None)
        entrada["texto"] = _ordinais(entrada["texto"])
        if entrada.get("numero") in _INTRODUCOES and entrada["titulo"] == "Introdução":
            entrada["titulo"] = _INTRODUCOES[entrada["numero"]]
    return saida


def _ordinais(texto: str) -> str:
    """O PDF perdeu o sobrescrito: 'Lei no 11.662', '1o de maio', '3a pessoa'."""
    texto = re.sub(r"\b([Nn])o(?= \d)", r"\1º", texto)
    texto = re.sub(r"(?<!\d)(\d{1,2})o\b", r"\1º", texto)
    texto = re.sub(r"(?<!\d)(\d{1,2})a\b", r"\1ª", texto)
    return re.sub(r"(?<=[a-zà-ÿ)])\d{1,2}(?=[:.,;]?\s)", "", texto)  # chamadas de nota: "exemplo1 de"


def _linhas_com_pagina(entrada: Entrada) -> list[tuple[str, int]]:
    """(linha, página) do texto, sem as linhas que são só o número da página."""
    if "linhas" in entrada:  # já separadas, com a página de cada uma
        return entrada["linhas"]
    inicio, fim = min(entrada["paginas"]), max(entrada["paginas"])
    pagina = inicio
    linhas = []
    for linha in entrada["texto"].split("\n"):
        valor = linha.strip()
        if valor.isdigit() and pagina <= int(valor) <= fim:
            pagina = int(valor)
            continue
        linhas.append((linha, pagina))
    return linhas


def _simples(texto: str) -> str:
    return re.sub(r"\s+", " ", _dobrar(texto)).strip()


def _chave(numero: str) -> tuple[int, ...]:
    return tuple(int(n) for n in numero.split(".")) if numero else ()


def _dividir_por_secoes(entrada: Entrada, secoes: dict[str, str]) -> list[Entrada]:
    """Separa as seções que a extração deixou dentro de outra ("15.2.5", "34 Publicação").

    Só conta como seção o número que vem DEPOIS do atual e cujo título confere
    com o do sumário do PDF; assim, listas numeradas ("1.1 Qual é o objetivo?")
    ficam no texto.
    """
    atual = separar_numero(entrada)
    partes = [{**atual, "linhas": []}]
    linhas = _linhas_com_pagina(entrada)
    i = 0
    while i < len(linhas):
        linha, pagina = linhas[i]
        achado = re.match(r"\s*(\d{1,2}(?:\.\d{1,2}){0,3})\s*(.*)$", linha)
        numero = achado[1] if achado else ""
        titulo = secoes.get(numero, "")
        na_linha = achado[2].strip() if achado else ""
        if not na_linha and i + 1 < len(linhas):
            na_linha, consumidas = linhas[i + 1][0].strip(), 2
        else:
            consumidas = 1
        if titulo and na_linha and _chave(numero) > _chave(atual.get("numero", "")) and (
            _simples(titulo).startswith(_simples(na_linha)[:18])
        ):
            lido = na_linha
            i += consumidas
            # Título que continua na linha de baixo ("... e à" + "coisa julgada").
            while i < len(linhas) and re.fullmatch(r"\s*[a-zà-ÿ][^.:;?]{0,40}", linhas[i][0]):
                lido = f"{lido} {linhas[i][0].strip()}"
                i += 1
            atual = {**entrada, "numero": numero, "titulo": re.sub(r"\s+", " ", lido).strip()}
            partes.append({**atual, "linhas": []})
            continue
        partes[-1]["linhas"].append((linha, pagina))
        i += 1
    saida = []
    for parte in partes:
        if any(linha.strip() for linha, _ in parte["linhas"]):
            paginas = [p for _, p in parte["linhas"]]
            parte["texto"] = "\n".join(linha for linha, _ in parte["linhas"]).strip()
            parte["paginas"] = [min(paginas), max(paginas)]
            saida.append(parte)
    return saida


# --- Listas de palavras (12.1 Homônimos e parônimos; 12.2 Expressões...) ----------------

_NAO_SAO_TERMOS = {
    "exemplo", "exemplos", "prefira", "o correto e", "uso equivocado", "atencao", "observacao",
    "certo", "errado", "claro", "ambiguo",
}
_COMECOS_DE_INSTRUCAO = ("para ", "o correto", "alterne", "use ", "empregue", "utilize", "varie", "evite", "prefira", "exemplo")


def _termo(linha: str) -> str:
    """'Afim: que apresenta afinidade' -> 'Afim'; linhas que não definem termo -> ''."""
    achado = re.match(r"\s*([A-Za-zÀ-ÿ“\"][^:\n]{0,60}?)\s*:\s*(.*)$", linha)
    if not achado:
        return ""
    termo = achado[1].strip()
    simples = _dobrar(termo)
    if (
        simples in _NAO_SAO_TERMOS
        or simples.startswith(_COMECOS_DE_INSTRUCAO)
        or simples.endswith("prefira")
        or ". " in re.sub(r"\([^)]*\)", "", termo)  # "Vultuoso (p. us.)" é termo
        or re.match(r"[a-z]\)", simples)
        or len(termo.split()) > 8
    ):
        return ""
    return termo


def _dividir_lista(entrada: Entrada) -> list[Entrada]:
    """Cada grupo de palavras parecidas ("Absolver/Absorver") vira um verbete.

    Um grupo começa num termo definido ("Absolver: inocentar...") depois de uma
    linha em branco ou depois dos exemplos do grupo anterior.
    """
    introducao: list[str] = []
    grupos: list[dict] = []
    em_exemplos = True
    linha_em_branco = True
    anterior = ""  # a última linha com texto
    for linha, pagina in _linhas_com_pagina(entrada):
        if re.match(r"\s*\d{1,2}\.\d", linha) and not grupos:
            continue  # o próprio título da seção
        termo = _termo(linha)
        if termo and termo[0].islower() and anterior and not anterior.endswith((".", "!", "?", ")")):
            termo = ""  # continuação da frase de cima ("... dispensa o uso da" + "palavra atrás:")
        sozinho_na_pagina_anterior = (
            grupos and len(grupos[-1]["termos"]) == 1 and not em_exemplos and pagina != grupos[-1]["paginas"][-1]
        )  # "Espiar:" no pé da página e "Expiar:" no alto da seguinte
        if termo and (not grupos or em_exemplos or linha_em_branco) and not sozinho_na_pagina_anterior:
            grupos.append({"termos": [termo], "linhas": [linha], "paginas": [pagina]})
            em_exemplos = False
        elif grupos:
            grupo = grupos[-1]
            if termo and not em_exemplos:
                grupo["termos"].append(termo)
            if re.match(r"\s*Exemplos?\s*:", linha):
                em_exemplos = True
            grupo["linhas"].append(linha)
            grupo["paginas"].append(pagina)
        else:
            introducao.append(linha)
        linha_em_branco = not linha.strip()
        if linha.strip():
            anterior = linha.strip()
    inicio = min(entrada["paginas"])
    saida = [{**entrada, "texto": "\n".join(introducao).strip(), "paginas": [inicio, inicio]}]
    for grupo in grupos:
        saida.append({
            "titulo": "/".join(dict.fromkeys(grupo["termos"])),
            "categoria": "vocabulário",
            "texto": "\n".join(grupo["linhas"]).strip(),
            "paginas": [min(grupo["paginas"]), max(grupo["paginas"])],
        })
    return saida


AJUSTES: dict[str, Ajuste] = {
    "camara_manual": camara,
    "presidencia_manual": presidencia,
}
