"""Contador: caracteres, palavras, laudas, tempo de leitura e limites de plataformas.

As contagens seguem o Word ("Revisão > Contar palavras"): quebras de linha
não contam como caractere; espaços contam em "com espaços".
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

# Não há lauda oficial; estes são os tamanhos mais usados (caracteres com espaços).
TAMANHOS_DE_LAUDA = (2100, 1800, 1400, 1250)
PALAVRAS_POR_MINUTO_LEITURA = 200  # leitura silenciosa, média de adultos
PALAVRAS_POR_MINUTO_FALA = 150  # leitura em voz alta, ritmo de locução


@dataclass(frozen=True)
class Limite:
    nome: str
    caracteres: int
    recomendado: bool = False  # True: recomendação (passar dela só corta o texto na exibição)


LIMITES = (
    Limite("Google Ads · título", 30),
    Limite("Google Ads · descrição", 90),
    Limite("Google Ads · caminho do link", 15),
    Limite("Meta Ads · texto principal", 125, recomendado=True),
    Limite("X (Twitter) · post", 280),
    Limite("Instagram · legenda", 2200),
    Limite("LinkedIn · post", 3000),
    Limite("Buscadores · título da página", 60, recomendado=True),
    Limite("Buscadores · descrição da página", 160, recomendado=True),
)

# Caracteres que não aparecem sozinhos: emendas de emoji, variações e tons de pele.
_INVISIVEIS = re.compile("[\u200b-\u200d\u2060\ufeff\ufe0e\ufe0f\U0001f3fb-\U0001f3ff]")
_FIM_DE_FRASE = re.compile(r"[.!?…]+[\"'”’)\]]*(?=\s|$)")
_TERMINA_EM_PONTO = re.compile(r"[.!?…][\"'”’)\]]*$")


def preparar(texto: str) -> str:
    """Padroniza o texto colado: acentos compostos, quebras de linha do Windows."""
    texto = unicodedata.normalize("NFC", texto or "")
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def caracteres(texto: str) -> int:
    """Caracteres 'com espaços', como no Word (emoji conta 1; quebra de linha não conta)."""
    texto = _INVISIVEIS.sub("", preparar(texto))
    return sum(1 for c in texto if c != "\n" and not unicodedata.combining(c))


def caracteres_sem_espacos(texto: str) -> int:
    texto = _INVISIVEIS.sub("", preparar(texto))
    return sum(1 for c in texto if not c.isspace() and not unicodedata.combining(c))


def palavras(texto: str) -> int:
    """Blocos separados por espaço que tenham ao menos uma letra ou algarismo."""
    return sum(1 for bloco in preparar(texto).split() if any(c.isalnum() for c in bloco))


def frases(texto: str) -> int:
    """Estimativa: conta finais de frase (. ! ? …) e um trecho final sem ponto."""
    total = 0
    for paragrafo in preparar(texto).split("\n"):
        paragrafo = paragrafo.strip()
        if not any(c.isalnum() for c in paragrafo):
            continue
        total += len(_FIM_DE_FRASE.findall(paragrafo))
        if not _TERMINA_EM_PONTO.search(paragrafo):
            total += 1  # título ou frase sem ponto final
    return total


def paragrafos(texto: str) -> int:
    return sum(1 for linha in preparar(texto).split("\n") if linha.strip())


@dataclass(frozen=True)
class Contagem:
    caracteres: int
    sem_espacos: int
    palavras: int
    frases: int
    paragrafos: int

    def laudas(self, tamanho: int) -> float:
        return self.caracteres / tamanho if tamanho else 0.0

    @property
    def leitura_s(self) -> int:
        return round(self.palavras / PALAVRAS_POR_MINUTO_LEITURA * 60)

    @property
    def fala_s(self) -> int:
        return round(self.palavras / PALAVRAS_POR_MINUTO_FALA * 60)


def contar(texto: str) -> Contagem:
    return Contagem(
        caracteres=caracteres(texto),
        sem_espacos=caracteres_sem_espacos(texto),
        palavras=palavras(texto),
        frases=frases(texto),
        paragrafos=paragrafos(texto),
    )


def linhas(texto: str) -> list[tuple[int, str, int]]:
    """Cada linha não vazia: (número da linha, texto, caracteres). Para títulos em lote."""
    return [
        (numero, linha.strip(), caracteres(linha.strip()))
        for numero, linha in enumerate(preparar(texto).split("\n"), start=1)
        if linha.strip()
    ]


# --- Formatação no padrão brasileiro --------------------------------------------------


def numero_br(n: float, casas: int = 0) -> str:
    """1234.5 -> '1.234,5'."""
    texto = f"{n:,.{casas}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def duracao(segundos: int) -> str:
    """75 -> '1 min 15 s'; 40 -> '40 s'."""
    if segundos < 60:
        return f"{segundos} s"
    minutos, resto = divmod(segundos, 60)
    if minutos >= 60:
        horas, minutos = divmod(minutos, 60)
        return f"{horas} h {minutos} min"
    return f"{minutos} min {resto} s" if resto else f"{minutos} min"


# --- SMS ---------------------------------------------------------------------------------
# SMS usa o alfabeto GSM (160 caracteres por mensagem). Basta UM caractere fora dele
# (como ç, ã, õ, á, ê) para o celular trocar de alfabeto e o limite cair para 70.

GSM_BASICO = frozenset(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM_EXTENSAO = frozenset("^{}\\[~]|€\f")  # valem 2 caracteres cada


@dataclass(frozen=True)
class Sms:
    caracteres: int  # como a operadora conta
    mensagens: int
    limite: int  # 160 (alfabeto GSM) ou 70 (com acentos como ç, ã)
    fora_do_gsm: tuple[str, ...]  # caracteres que derrubam o limite para 70


def sms(texto: str) -> Sms:
    texto = preparar(texto)
    fora = tuple(dict.fromkeys(c for c in texto if c not in GSM_BASICO and c not in GSM_EXTENSAO))
    if fora:
        unidades = len(texto.encode("utf-16-le")) // 2
        limite, por_parte = 70, 67
    else:
        unidades = sum(2 if c in GSM_EXTENSAO else 1 for c in texto)
        limite, por_parte = 160, 153
    if unidades == 0:
        mensagens = 0
    elif unidades <= limite:
        mensagens = 1
    else:
        mensagens = math.ceil(unidades / por_parte)  # mensagens longas perdem espaço com o cabeçalho
    return Sms(unidades, mensagens, limite, fora)


# --- Palavras que mais se repetem ---------------------------------------------------------

_PALAVRAS_COMUNS = frozenset(
    """
    a à ao aos as às o os um uma uns umas de da das do dos em na nas no nos num numa
    por pela pelas pelo pelos para pra com sem sob sobre entre até após e ou mas nem que
    se como mais menos muito muita muitos muitas já não sim também só ainda quando onde
    porque pois isso isto aquilo esse essa esses essas este esta estes estas aquele aquela
    aqueles aquelas ele ela eles elas eu tu você vocês nós me te lhe lhes vos seu sua seus
    suas meu minha meus minhas teu tua nosso nossa nossos nossas é são foi foram ser era
    eram está estão estava estavam tem têm ter há havia vai vão pode podem cada qual quais
    """.split()
)
_PALAVRA = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*")


def mais_frequentes(texto: str, quantas: int = 12, minimo: int = 2) -> list[tuple[str, int]]:
    """Palavras de 3+ letras que mais aparecem (sem artigos, preposições etc.)."""
    from collections import Counter

    contagem = Counter(
        p.lower()
        for p in _PALAVRA.findall(preparar(texto))
        if len(p) > 2 and p.lower() not in _PALAVRAS_COMUNS
    )
    return [(p, n) for p, n in contagem.most_common(quantas) if n >= minimo]
