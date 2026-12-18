"""Merriam-Webster (inglês), pela API oficial (dictionaryapi.com).

Como a API funciona (documentação oficial, conferida em dez/2026):
- endereço: https://www.dictionaryapi.com/api/v3/references/collegiate/json/<termo>?key=<chave>;
- achou: lista de verbetes (objetos) com `hwi.hw` (palavra, sílabas separadas
  por *), `fl` (classe gramatical) e `shortdef` (até 3 definições curtas, feitas
  justamente para prévias como a do app);
- não achou: lista de textos com sugestões de grafia (ou lista vazia);
- chave ausente ou inválida: texto puro, não JSON.

A chave é gratuita para uso não comercial (até 1000 consultas por dia) e fica
em MW_API_KEY, fora do código (veja o README). Sem chave, a fonte mostra só o link.
O site merriam-webster.com recusa acesso automático, por isso o app usa a API.
"""

from __future__ import annotations

import json
from urllib.parse import quote

from fontes.base import Fonte, Item, Resultado
from utils.http import ErroDeAcesso, baixar
from utils.segredos import obter_segredo
from utils.texto import iguais

API = "https://www.dictionaryapi.com/api/v3/references/collegiate/json/"

CLASSES = {
    "noun": "substantivo",
    "verb": "verbo",
    "adjective": "adjetivo",
    "adverb": "advérbio",
    "pronoun": "pronome",
    "preposition": "preposição",
    "conjunction": "conjunção",
    "interjection": "interjeição",
    "abbreviation": "abreviatura",
    "idiom": "expressão idiomática",
    "noun phrase": "locução substantiva",
    "phrasal verb": "verbo frasal",
    "prefix": "prefixo",
    "suffix": "sufixo",
}


class MerriamWebster(Fonte):
    id = "mw"
    nome = "Merriam-Webster"
    tipo = "ingles"
    descricao = "Dicionário de inglês Merriam-Webster (Collegiate), pela API oficial."
    site = "https://www.merriam-webster.com/"
    obra = "Merriam-Webster's Collegiate Dictionary"
    tem_nivel2 = True

    def url_busca(self, termo: str) -> str:
        return "https://www.merriam-webster.com/dictionary/" + quote(termo, safe="")

    def _consultar(self, termo: str) -> Resultado:
        chave = obter_segredo("MW_API_KEY")
        if not chave:
            return Resultado(
                self.id,
                "so_link",
                termo,
                self.url_busca(termo),
                mensagem="Para ver as definições aqui, configure a chave gratuita da API (instruções no README).",
            )
        resposta = baixar(API + quote(termo, safe=""), params={"key": chave})
        return self.interpretar(resposta.text, termo)

    # --- Leitura da resposta (sem internet: é o que os testes usam) --------------

    def interpretar(self, texto: str, termo: str) -> Resultado:
        try:
            dados = json.loads(texto)
        except ValueError:
            # A API responde texto puro quando a chave falta ou é inválida.
            raise ErroDeAcesso(
                "A API do Merriam-Webster recusou a chave. Confira MW_API_KEY (veja o README)."
            ) from None
        if not isinstance(dados, list):
            raise ValueError("Resposta inesperada da API do Merriam-Webster")
        if not dados:
            return self.resultado_vazio(termo)
        if all(isinstance(d, str) for d in dados):
            return self.resultado_vazio(termo, sugestoes=dados)

        exatos: list[Item] = []
        outros: list[Item] = []
        for verbete in dados:
            if not isinstance(verbete, dict) or not verbete.get("shortdef"):
                continue  # remissões sem definição própria
            palavra = (verbete.get("hwi") or {}).get("hw", "").replace("*", "")
            if not palavra:
                palavra = (verbete.get("meta") or {}).get("id", "").split(":")[0]
            numero = verbete.get("hom")
            titulo = f"{palavra} ({numero})" if numero else palavra
            classe = verbete.get("fl", "")
            detalhe = CLASSES.get(classe, classe)
            if (verbete.get("meta") or {}).get("offensive"):
                detalhe = f"{detalhe} · ofensivo" if detalhe else "ofensivo"
            trecho = "\n".join(f"{n}. {d}" for n, d in enumerate(verbete["shortdef"], start=1))
            item = Item(titulo, trecho, self.url_busca(palavra), detalhe=detalhe)
            (exatos if iguais(palavra, termo) else outros).append(item)

        itens = exatos + outros
        if not itens:
            return self.resultado_vazio(termo)
        return self.resultado_ok(termo, itens)
