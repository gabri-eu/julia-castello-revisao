"""Converte uma extração de PDF (arquivo .py com DICIONARIO) no JSON do contrato.

Uso (na pasta do projeto):

    python -m dicionarios.importar extracao.py nome_da_obra --pdf obra.pdf
    python -m dicionarios.importar manual_comunicacao.py senado_manual --ajuste-paginas -2

O .py de entrada tem o formato DICIONARIO[categoria][titulo] = {"conteudo", "paginas"}
("paginas_pdf" também serve; [ini, fim] é lido como intervalo).
O JSON sai em dicionarios/<nome>.json. Os dados da obra (título, autor, PDF,
nomes das categorias) ficam no JSON que já existe; num JSON novo, preencha-os à mão.

`--pdf` (recomendado): o PDF original, lido com o pdftotext, serve para
- converter a página do arquivo na página IMPRESSA (que vai na referência ABNT);
  quando não coincidem, o verbete guarda também a do arquivo, para o link;
- desfazer com segurança as palavras partidas no fim da linha: "obri" +
  "gatoriedade" vira uma palavra só porque "obrigatoriedade" existe no PDF;
- dar nome às seções numeradas (veja dicionarios/ajustes.py).
`--ajuste-paginas N`: soma N às páginas da extração para chegar às do PDF (a
extração do manual do Senado contou 2 páginas a mais).

Na limpeza geral:
- marcadores de lista viram "•"; some o hífen invisível (U+00AD);
- palavras partidas no fim da linha voltam a ficar inteiras;
- verbetes de título partido em dois e conteúdo vazio são juntados ao seguinte;
- títulos genéricos repetidos ("Objeto") ganham o nome da seção-mãe.
Ajustes próprios de cada obra ficam em dicionarios/ajustes.py.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import unicodedata
from pathlib import Path

from dicionarios.ajustes import AJUSTES
from dicionarios.pdf import TextoDoPdf

PASTA = Path(__file__).parent
_MARCADORES = re.compile(r"[\u0084\u2022»\ue000-\uf8ff]")  # •, », e símbolos de fontes (Wingdings)


def limpar(texto: str, pdf: TextoDoPdf | None = None) -> str:
    """Texto do verbete numa linha só, sem os vícios da extração."""
    texto = texto.replace("\u00ad", "").replace("\t", " ")
    texto = _MARCADORES.sub("•", texto)
    texto = re.sub(r"•[\s•]*", "• ", texto)
    texto = re.sub(r"(\w)-[ ]*\n[ ]*-(\w)", r"\1-\2", texto)  # "decreto-/-lei"
    texto = re.sub(r"(\w)[ ]*\n[ ]*-(\w)", r"\1-\2", texto)  # "reservando" + "-se"
    if pdf is not None:
        texto = re.sub(r"(\w+)(-?)[ ]*\n[ ]*(\w+)", lambda m: _quebra(m, pdf), texto)
    else:
        texto = re.sub(r"(\w)- -(\w)", r"\1-\2", texto)  # hífen repetido na quebra de linha
        texto = re.sub(r"([A-ZÀ-Ý])- ([A-ZÀ-Ý]{2})", r"\1\2", texto)  # "SEGUN- DA-FEIRA"
        texto = re.sub(r"(\w)- ([a-zà-ÿ])", r"\1\2", texto)  # "obriga- tório"
        texto = re.sub(r"(\w)- ([A-ZÀ-Ý])", r"\1-\2", texto)  # "Sars- CoV-2"
    return re.sub(r"\s+", " ", texto).strip()


def _quebra(achado: re.Match, pdf: TextoDoPdf) -> str:
    """Fim de linha entre duas palavras: uma palavra partida ou duas palavras?"""
    antes, hifen, depois = achado[1], achado[2], achado[3]
    junta = antes + depois
    if hifen:  # "obriga-" + "tório", mas "pós-" + "graduação"
        return junta if pdf.e_palavra(junta) else f"{antes}-{depois}"
    if depois[0].islower() and pdf.e_palavra(junta) and not (
        pdf.e_palavra(antes) and pdf.e_palavra(depois) and pdf.tem_sequencia(antes, depois)
    ):
        return junta  # "obri" + "gatoriedade"
    return f"{antes} {depois}"


def ler_entradas(dicionario: dict, ajuste_paginas: int = 0) -> list[dict]:
    """DICIONARIO[categoria][titulo] -> entradas com as páginas do PDF."""
    entradas = []
    for categoria, itens in dicionario.items():
        for titulo, dados in itens.items():
            paginas = [p + ajuste_paginas for p in dados.get("paginas", dados.get("paginas_pdf", []))]
            if len(paginas) == 2 and paginas[1] > paginas[0] + 1:
                paginas = list(range(paginas[0], paginas[1] + 1))
            entradas.append({
                "titulo": titulo.strip(),
                "categoria": categoria,
                "texto": dados.get("conteudo", ""),
                "paginas": sorted(set(paginas)),
            })
    return entradas


def converter(
    dicionario: dict, ajuste_paginas: int = 0, pdf: TextoDoPdf | None = None, nome: str = ""
) -> list[dict]:
    """DICIONARIO[categoria][titulo] -> lista de verbetes no contrato, em ordem alfabética."""
    entradas = ler_entradas(dicionario, ajuste_paginas)
    if nome in AJUSTES:
        entradas = AJUSTES[nome](entradas, pdf)
    verbetes = []
    for entrada in entradas:
        verbete = {
            "titulo": re.sub(r"\s+", " ", entrada["titulo"]).strip(),
            "categoria": entrada["categoria"],
            "conteudo": limpar(entrada["texto"], pdf),
            "paginas": entrada["paginas"],
        }
        if entrada.get("numero"):
            verbete["numero"] = entrada["numero"]
        verbetes.append(verbete)
    _juntar_titulos_partidos(verbetes)
    verbetes = [v for v in verbetes if v["conteudo"]]
    _completar_titulos_repetidos(verbetes, pdf.secoes if pdf else {})
    for verbete in verbetes:
        _paginas_impressas(verbete, pdf)
        verbete.pop("numero", None)
    verbetes.sort(key=lambda v: (_ordem(v["titulo"]), v["titulo"]))
    return verbetes


def _juntar_titulos_partidos(verbetes: list[dict]) -> None:
    # Título partido em duas linhas ("Siglas que podem ... sem explicação do" +
    # "significado"): a 1ª parte fica sem conteúdo; a 2ª começa em minúscula e
    # está na mesma página ou na seguinte, às vezes em outra categoria.
    for vazio in [v for v in verbetes if not v["conteudo"] and v["paginas"]]:
        ultima = max(vazio["paginas"])
        for resto in verbetes:
            if (
                resto is not vazio
                and resto["conteudo"]
                and re.match(r"[a-zà-ÿ]+( |$)", resto["titulo"])  # "significado", mas não "ePub"
                and resto["paginas"]
                and min(resto["paginas"]) in (ultima, ultima + 1)
            ):
                vazio["titulo"] = f"{vazio['titulo']} {resto['titulo']}"
                vazio["conteudo"] = resto["conteudo"]
                vazio["paginas"] = sorted(set(vazio["paginas"]) | set(resto["paginas"]))
                resto["conteudo"] = ""
                break


def _completar_titulos_repetidos(verbetes: list[dict], secoes: dict[str, str]) -> None:
    """'Objeto' aparece em várias seções: vira 'Lei complementar: objeto'."""
    contagem: dict[str, int] = {}
    for verbete in verbetes:
        contagem[_ordem(verbete["titulo"])] = contagem.get(_ordem(verbete["titulo"]), 0) + 1
    for verbete in verbetes:
        numero = verbete.get("numero", "")
        mae = secoes.get(numero.rpartition(".")[0]) if "." in numero else None
        if contagem[_ordem(verbete["titulo"])] > 1 and mae:
            titulo = verbete["titulo"]
            verbete["titulo"] = f"{mae}: {titulo[0].lower()}{titulo[1:]}"


def _paginas_impressas(verbete: dict, pdf: TextoDoPdf | None) -> None:
    do_pdf = verbete["paginas"]
    if not do_pdf:
        return
    converter_pagina = pdf.impressa if pdf else (lambda p: p)
    impressas = sorted({converter_pagina(min(do_pdf)), converter_pagina(max(do_pdf))})
    verbete["paginas"] = impressas
    if min(impressas) != min(do_pdf):
        verbete["pagina_pdf"] = min(do_pdf)  # o link abre o arquivo nesta página


def _ordem(titulo: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", titulo.casefold()) if not unicodedata.combining(c))


def _ler_py(caminho: Path) -> dict:
    spec = importlib.util.spec_from_file_location("extracao", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.DICIONARIO


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("entrada", type=Path, help="arquivo .py com DICIONARIO")
    parser.add_argument("nome", help="nome do JSON de saída (sem .json), ex.: senado_manual")
    parser.add_argument("--pdf", type=Path, help="o PDF original da obra (recomendado)")
    parser.add_argument("--ajuste-paginas", type=int, default=0, help="somado a cada página (ex.: -2)")
    args = parser.parse_args()

    saida = PASTA / f"{args.nome}.json"
    cabecalho = {"obra": "", "autor": "", "local_editora_ano": "", "pdf": "", "categorias": {}}
    if saida.exists():
        antigo = json.loads(saida.read_text(encoding="utf-8"))
        cabecalho = {chave: antigo.get(chave, vazio) for chave, vazio in cabecalho.items()}
    pdf = TextoDoPdf.ler(args.pdf) if args.pdf else None
    verbetes = converter(_ler_py(args.entrada), args.ajuste_paginas, pdf, args.nome)
    saida.write_text(
        json.dumps({**cabecalho, "verbetes": verbetes}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(f"{len(verbetes)} verbetes gravados em {saida}")


if __name__ == "__main__":
    main()
