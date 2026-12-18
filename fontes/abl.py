"""ABL: Vocabulário Ortográfico da Língua Portuguesa (VOLP).

Como o site funciona (conferido em dez/2026):
- a página de busca não aceita o termo pelo endereço (é preciso digitar lá);
- por trás, ela consulta /ajax/abl/buscar-palavras?form=vocabulario&palavra=<termo>,
  que devolve JSON simples: {"header": [...], "rows": [{"palavra": "<html>"}]};
- cada linha tem a palavra (`.item-palavra`), a classe e observações (`.descricao`)
  e, às vezes, a marca de estrangeirismo (`.palavra-estrangeira`) ou de topônimo;
- a busca ignora acentos ("idéia" acha "ideia") e funciona por prefixo ("fim" traz
  também "fim de século"), até 100 linhas;
- grafias que o Acordo Ortográfico aboliu não aparecem ("auto-estima", "idéia").

O VOLP não traz definições: serve para confirmar a grafia oficial e a classe.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace

from bs4 import BeautifulSoup

from fontes.base import Fonte, Item, Resultado
from utils.http import baixar
from utils.texto import normalizar, texto_de_html

API = "https://www.academia.org.br/ajax/abl/buscar-palavras"

# Abreviaturas do VOLP mais comuns.
ABREVIATURAS = {
    "s.m.": "substantivo masculino",
    "s.f.": "substantivo feminino",
    "s.2g.": "substantivo de dois gêneros",
    "s.m.2n.": "substantivo masculino de dois números",
    "s.f.2n.": "substantivo feminino de dois números",
    "s.2g.2n.": "substantivo de dois gêneros e de dois números",
    "s.m.pl.": "substantivo masculino plural",
    "s.f.pl.": "substantivo feminino plural",
    "adj.": "adjetivo",
    "adj.2g.": "adjetivo de dois gêneros",
    "adj.2g.2n.": "adjetivo de dois gêneros e de dois números",
    "adv.": "advérbio",
    "v.": "verbo",
    "prep.": "preposição",
    "conj.": "conjunção",
    "interj.": "interjeição",
    "pron.": "pronome",
    "num.": "numeral",
    "art.": "artigo",
    "top.": "topônimo",
    "pref.": "prefixo",
    "suf.": "sufixo",
}
IDIOMAS = {
    "ing.": "inglês",
    "fr.": "francês",
    "it.": "italiano",
    "esp.": "espanhol",
    "al.": "alemão",
    "lat.": "latim",
    "rus.": "russo",
    "jap.": "japonês",
}


class ABL(Fonte):
    id = "abl"
    nome = "ABL · VOLP"
    tipo = "ortografia"
    descricao = (
        "Vocabulário Ortográfico da Língua Portuguesa, da Academia Brasileira "
        "de Letras: grafia oficial e classe gramatical."
    )
    site = "https://www.academia.org.br/nossa-lingua/busca-no-vocabulario"
    obra = "Vocabulário Ortográfico da Língua Portuguesa (VOLP)"
    tem_nivel2 = True
    # A página da ABL não aceita o termo pelo endereço: é preciso digitar lá.
    link_leva_termo = False

    def url_busca(self, termo: str) -> str:
        return self.site

    def _consultar(self, termo: str) -> Resultado:
        resultado = self.interpretar(self._baixar(termo), termo)
        # Grafia antiga com hífen ("auto-estima")? Tenta sem o hífen ("autoestima").
        if resultado.status == "sem_resultado" and "-" in termo:
            junto = termo.replace("-", "")
            sem_hifen = self.interpretar(self._baixar(junto), junto)
            if sem_hifen.status == "ok":
                return replace(
                    sem_hifen,
                    termo=termo,
                    termo_exibido=sem_hifen.termo_exibido or junto,
                    mensagem=f"“{termo}” não consta no VOLP; a forma registrada é sem hífen.",
                )
        return resultado

    def _baixar(self, termo: str) -> str:
        resposta = baixar(
            API,
            params={"form": "vocabulario", "palavra": termo},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        return resposta.text

    # --- Leitura da resposta (sem internet: é o que os testes usam) --------------

    def interpretar(self, texto: str, termo: str) -> Resultado:
        dados = json.loads(texto)
        if not isinstance(dados, dict) or not isinstance(dados.get("rows"), list):
            raise ValueError("Resposta inesperada do VOLP")
        entradas = [_ler_linha(linha.get("palavra", "")) for linha in dados["rows"]]
        entradas = [e for e in entradas if e["palavra"]]

        alvo = normalizar(termo)
        exatas = [e for e in entradas if normalizar(e["forma"]) == alvo]
        if not exatas:
            if " " in termo.strip():
                # O VOLP lista palavras; locuções (a fim de, haja vista) quase nunca aparecem.
                return self.resultado_vazio(
                    termo,
                    mensagem="O VOLP registra palavras isoladas; expressões como esta não costumam aparecer.",
                )
            return self.resultado_vazio(
                termo,
                sugestoes=[e["forma"] for e in entradas],
                mensagem="O VOLP não registra essa grafia.",
            )

        itens = [_item(e, self.site) for e in exatas]
        formas = {e["forma"].lower() for e in exatas}
        if termo.lower() in formas:
            return self.resultado_ok(termo, itens)
        # Digitou uma grafia que não existe (ex.: "idéia"): mostra a registrada.
        return self.resultado_ok(
            termo,
            itens,
            termo_exibido=exatas[0]["forma"],
            mensagem=f"A grafia “{termo}” não consta no VOLP; veja acima a forma registrada.",
        )


def _ler_linha(html: str) -> dict:
    sopa = BeautifulSoup(html, "lxml")
    palavra = texto_de_html(sopa.select_one(".item-palavra"))
    return {
        "palavra": palavra,
        # Sem a indicação de pronúncia: "ideia (é)" -> "ideia".
        "forma": re.sub(r"\s*\(.*?\)", "", palavra).strip(),
        "descricao": texto_de_html(sopa.select_one(".descricao")),
        "estrangeira": sopa.select_one(".palavra-estrangeira") is not None,
        "toponimo": sopa.select_one(".palavra-toponimo") is not None,
    }


def _item(entrada: dict, url: str) -> Item:
    classes: list[str] = []
    idioma = ""
    primeira_parte = entrada["descricao"].split(";")[0]
    for pedaco in re.sub(r'"[^"]*"', " ", primeira_parte).split():
        if pedaco in ABREVIATURAS:
            classes.append(ABREVIATURAS[pedaco])
        elif pedaco in IDIOMAS:
            idioma = IDIOMAS[pedaco]
    detalhe = ", ".join(dict.fromkeys(classes))
    if entrada["estrangeira"]:
        detalhe += f" · estrangeirismo ({idioma})" if idioma else " · estrangeirismo"
    linhas = [f"Registro no VOLP: {entrada['descricao']}" if entrada["descricao"] else "Registrada no VOLP."]
    if entrada["estrangeira"]:
        linhas.append("Faz parte do Vocabulário de Estrangeirismos da ABL.")
    if entrada["toponimo"]:
        linhas.append("Faz parte do Vocabulário de Topônimos e Gentílicos da ABL.")
    return Item(entrada["palavra"], "\n".join(linhas), url, detalhe=detalhe.strip(" ·"))
