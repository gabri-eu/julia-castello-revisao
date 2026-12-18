"""Priberam: Dicionário Priberam da Língua Portuguesa.

Como a página funciona (conferido em dez/2026):
- endereço: https://dicionario.priberam.org/pt-br/<termo> (variante do Brasil);
- palavra inexistente: código 404, com "Será que queria dizer ...?";
- cada verbete é um `div.dp-definicao` dentro de `#resultados`;
- `.varpt` marca o texto da norma de Portugal e `.aAO` a grafia anterior ao
  Acordo Ortográfico: os dois são descartados (ficamos com a grafia atual do Brasil);
- acepções numeradas e locuções ("a fim de") ficam em `div.dp-definicao-linha`;
  as locuções têm o nome num `h3`.
"""

from __future__ import annotations

import re
from dataclasses import replace
from urllib.parse import quote

from bs4 import BeautifulSoup, Tag

from fontes.base import MAX_ITENS, Fonte, Item, Resultado
from utils.http import baixar
from utils.texto import encurtar, iguais, limpar_espacos, texto_de_html

MAX_ACEPCOES = 5  # acepções mostradas por verbete
TAMANHO_ACEPCAO = 240  # caracteres por acepção, no máximo


class Priberam(Fonte):
    id = "priberam"
    nome = "Priberam"
    tipo = "dicionario"
    descricao = "Dicionário Priberam da Língua Portuguesa, na variante do Brasil."
    site = "https://dicionario.priberam.org/"
    obra = "Dicionário Priberam da Língua Portuguesa"
    tem_nivel2 = True

    def url_busca(self, termo: str) -> str:
        # /pt-br/ mostra a norma brasileira (sem isso o site escolhe pt-PT).
        return "https://dicionario.priberam.org/pt-br/" + quote(termo, safe="")

    def _consultar(self, termo: str) -> Resultado:
        resposta = baixar(self.url_busca(termo), aceitar=(200, 404))
        resultado = self.interpretar(resposta.content, termo)

        # Digitou sem acento ("excecao")? Se a sugestão principal for a mesma
        # palavra com acento, já mostramos o verbete dela.
        if resultado.status == "sem_resultado" and resultado.sugestoes:
            sugestao = resultado.sugestoes[0]
            if iguais(sugestao, termo) and sugestao != termo:
                resposta = baixar(self.url_busca(sugestao), aceitar=(200, 404))
                corrigido = self.interpretar(resposta.content, sugestao)
                if corrigido.status == "ok":
                    return replace(corrigido, termo=termo, termo_exibido=sugestao)
        return resultado

    # --- Leitura da página (sem internet: é o que os testes usam) ---------------

    def interpretar(self, pagina: bytes | str, termo: str) -> Resultado:
        sopa = BeautifulSoup(pagina, "lxml")
        area = sopa.select_one("#resultados")
        if area is None:
            raise ValueError("Página do Priberam sem a área #resultados")

        # Fica só a grafia atual do Brasil.
        for sobra in area.select(".varpt, .aAO"):
            sobra.decompose()

        # Verbetes e notas, na ordem da página; cada nota pertence ao verbete anterior.
        entradas: list[tuple[Tag, list[str]]] = []
        for bloco in area.select("div.dp-definicao, div.dp-notas"):
            if "dp-notas" in (bloco.get("class") or []):
                if entradas:
                    entradas[-1][1].append(_texto_nota(bloco))
            else:
                entradas.append((bloco, []))

        if not entradas:
            sugestoes = [
                limpar_espacos(a.get_text())
                for a in area.select(".pb-sugestoes-proximas a, .pb-sugestoes-afastadas a")
            ]
            return self.resultado_vazio(termo, sugestoes=sugestoes)

        url = self.url_busca(termo)
        exatos: list[Item] = []  # verbete com o próprio termo
        locucoes: list[Item] = []  # locução igual ao termo ("a fim de")
        outros: list[Item] = []
        for entrada, notas in entradas:
            palavra = _palavra(entrada)
            acepcoes, achadas = _ler_linhas(entrada, termo)
            for nome, definicoes in achadas:
                locucoes.append(
                    Item(nome, "\n".join(definicoes), url, detalhe=f"locução, no verbete {palavra}")
                )
            linhas = acepcoes[:MAX_ACEPCOES]
            resto = len(acepcoes) - MAX_ACEPCOES
            if resto > 0:
                linhas.append(f"(+{resto} {'acepção' if resto == 1 else 'acepções'} no site)")
            linhas.extend(n for n in notas if n)
            item = Item(palavra, "\n".join(linhas), url, detalhe=_classe(entrada))
            sem_numero = palavra.split(" (")[0]
            (exatos if iguais(sem_numero, termo) else outros).append(item)

        itens = exatos + locucoes + outros
        extra = len(itens) - MAX_ITENS
        mensagem = f"Há mais {extra} verbete{'s' if extra > 1 else ''} no site." if extra > 0 else ""
        return self.resultado_ok(termo, itens, mensagem=mensagem)


def _ler_linhas(entrada: Tag, termo: str) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """Separa as acepções numeradas das locuções.

    Uma locução começa numa linha com `h3` (o nome) e pode continuar nas linhas
    seguintes que começam com "•" (outros sentidos). Devolve as acepções do
    verbete e as locuções iguais ao termo buscado, com seus sentidos.
    """
    acepcoes: list[str] = []
    achadas: list[tuple[str, list[str]]] = []
    sentidos_atuais: list[str] | None = None  # sentidos da locução em andamento
    dentro_de_locucao = False
    for linha in entrada.select("div.dp-definicao-linha"):
        nome_locucao = linha.find("h3")
        if nome_locucao is not None:
            nome = texto_de_html(nome_locucao)
            nome_locucao.decompose()
            dentro_de_locucao = True
            sentidos_atuais = None
            if iguais(nome, termo):
                sentidos_atuais = []
                achadas.append((nome, sentidos_atuais))
                sentidos_atuais.append(encurtar(_sem_marcador(texto_de_html(linha)), TAMANHO_ACEPCAO))
            continue
        texto = texto_de_html(linha)
        if not texto:
            continue
        if texto.startswith("•") and dentro_de_locucao:
            if sentidos_atuais is not None:
                sentidos_atuais.append(encurtar(_sem_marcador(texto), TAMANHO_ACEPCAO))
            continue
        dentro_de_locucao = False
        acepcoes.append(encurtar(texto, TAMANHO_ACEPCAO))
    return acepcoes, achadas


def _sem_marcador(texto: str) -> str:
    return texto.lstrip("•").strip()


def _texto_nota(nota: Tag) -> str:
    """Texto de uma nota ('Grafia em Portugal: facto.'), com os espaços certos."""
    partes = [limpar_espacos(parte.get_text(" ")) for parte in nota.select("h5, div.h5")]
    if not partes:
        partes = [limpar_espacos(nota.get_text(" "))]
    texto = " ".join(p for p in partes if p)
    return re.sub(r"\s+([.,;:])", r"\1", texto)


def _palavra(entrada: Tag) -> str:
    """Palavra do verbete, com o número do homônimo: 'manga (2)'."""
    cabecalho = entrada.select_one(".dp-definicao-header > div")
    if cabecalho is None:
        return ""
    numero = cabecalho.select_one(".dp-numeracao")
    num = limpar_espacos(numero.get_text()) if numero else ""
    if numero:
        numero.extract()
    palavra = texto_de_html(cabecalho)
    return f"{palavra} ({num})" if num else palavra


def _classe(entrada: Tag) -> str:
    """Classe gramatical ('substantivo feminino'): o 1º negrito fora das acepções."""
    for negrito in entrada.find_all("b", recursive=False):
        texto = limpar_espacos(negrito.get_text())
        if texto and not texto.endswith(":"):
            return texto
    return ""
