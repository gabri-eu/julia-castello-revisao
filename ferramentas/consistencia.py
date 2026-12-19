"""Verificador de consistência editorial.

Procura, num texto ou em vários materiais da mesma publicação, o que foi escrito
de mais de um jeito: nomes e termos (Petrobras/Petrobrás, e-mail/email), maiúsculas
(Presidente/presidente), siglas e abreviações, números, datas, horas, valores,
unidades de medida, títulos e legendas. Com um glossário do projeto, aponta também
as formas que o cliente ou a editora pediu para evitar.

Não decide qual forma está certa: mostra as variações, quantas vezes cada uma
aparece e onde, e sugere a mais frequente (ou a do glossário).
Tudo é feito aqui mesmo, sem internet.
"""

from __future__ import annotations

import bisect
import csv
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ferramentas.contador import preparar
from utils.texto import dobrar

CATEGORIAS = {
    "glossario": "Glossário do projeto",
    "grafia": "Grafia de nomes e termos",
    "maiusculas": "Maiúsculas e minúsculas",
    "siglas": "Siglas e abreviações",
    "termos": "Termos alternados",
    "numeros": "Números e valores",
    "datas": "Datas e horas",
    "unidades": "Unidades de medida",
    "titulos": "Títulos e legendas",
}


@dataclass(frozen=True)
class Material:
    nome: str
    texto: str


@dataclass(frozen=True)
class Ocorrencia:
    material: int
    inicio: int
    fim: int


@dataclass
class Forma:
    rotulo: str
    ocorrencias: list[Ocorrencia] = field(default_factory=list)
    nao_recomendada: bool = False

    @property
    def vezes(self) -> int:
        return len(self.ocorrencias)


@dataclass
class Achado:
    categoria: str
    titulo: str
    mensagem: str
    formas: list[Forma]
    sugestao: str = ""
    chave: str = ""  # para não repetir o que o glossário já aponta

    @property
    def total(self) -> int:
        return sum(f.vezes for f in self.formas)


@dataclass(frozen=True)
class EntradaGlossario:
    preferida: str
    evitar: tuple[str, ...] = ()
    nota: str = ""


# --- Preparação dos textos ----------------------------------------------------------------

_PALAVRA = re.compile(r"[^\W\d_]+(?:[-‐'’][^\W\d_]+)*")
_MARCADOR_DE_LISTA = re.compile(r"\s*(?:[-–—•*▪◦·]|\d+(?:\.\d+)*[.)]?|[a-zA-Z][.)])\s+")
_ABRE = set(" \t\"“‘'«([{—–-•*")
_LEGENDA = re.compile(
    r"(?i)\s*(figura|fig\.|tabela|tab\.|gráfico|graf\.|quadro|imagem|foto|mapa|ilustração)\s*(\d+)\s*([-–—:.]?)"
)
_TIPOS_DE_LEGENDA = {
    "figura": "figura", "fig.": "figura", "tabela": "tabela", "tab.": "tabela", "gráfico": "gráfico",
    "graf.": "gráfico", "quadro": "quadro", "imagem": "imagem", "foto": "foto", "mapa": "mapa",
    "ilustração": "ilustração",
}
_CONECTORES = frozenset("de da do das dos e d’ d' para em a o à ao".split())
_CLITICOS = frozenset("se me te lhe lhes o a os as lo la los las no na nos nas vos á ão ia iam ei".split())
_FUNCIONAIS = frozenset(
    """a o as os um uma de da do das dos em na no nas nos por pela pelo com sem se que e ou à ao
    aos às mal bem não mas mais menos tão sob sobre para pra me te lhe lhes lo la los las vos""".split()
)


@dataclass
class _Paragrafo:
    inicio: int
    fim: int
    conteudo: int  # onde começa o texto, depois de um marcador de lista
    tipo: str  # texto, titulo, legenda, caixa_alta, lista


@dataclass
class _Token:
    doc: int
    indice: int
    inicio: int
    fim: int
    forma: str
    inicial: bool  # começo de frase: a maiúscula não diz nada
    ambiguo: bool  # começo de frase, título, legenda ou caixa-alta
    em_caixa_alta: bool = False  # trecho todo em maiúsculas ("TÍTULO V DA DEFESA DO ESTADO")


@dataclass
class _Doc:
    indice: int
    nome: str
    texto: str
    dobrado: str
    paragrafos: list[_Paragrafo]
    tokens: list[_Token] = field(default_factory=list)
    inicios: list[int] = field(default_factory=list)

    def paragrafo_em(self, pos: int) -> _Paragrafo:
        if not self.inicios:
            self.inicios = [p.inicio for p in self.paragrafos]
        i = bisect.bisect_right(self.inicios, pos) - 1
        return self.paragrafos[max(i, 0)]


def _classificar(texto: str) -> list[_Paragrafo]:
    brutos, pos = [], 0
    for linha in texto.split("\n"):
        ini = pos + (len(linha) - len(linha.lstrip()))
        fim = pos + len(linha.rstrip())
        if fim > ini:
            brutos.append((ini, fim))
        pos += len(linha) + 1

    def curto_sem_ponto(ini: int, fim: int) -> bool:
        trecho = texto[ini:fim].rstrip("\"'”’»)] ")
        return len(trecho.split()) <= 12 and not re.search(r"[.!?…:;,]$", trecho)

    paragrafos = []
    for n, (ini, fim) in enumerate(brutos):
        trecho = texto[ini:fim]
        marcador = _MARCADOR_DE_LISTA.match(trecho)
        conteudo = ini + (marcador.end() if marcador else 0)
        letras = [c for c in trecho if c.isalpha()]
        if _LEGENDA.match(trecho) or re.match(r"(?i)\s*fonte\s*[:–—-]", trecho):
            tipo = "legenda"
        elif len(letras) >= 4 and sum(c.isupper() for c in letras) >= 0.7 * len(letras):
            tipo = "caixa_alta"
        elif marcador and not re.match(r"\s*\d+(?:\.\d+)*\.?\s+[A-ZÀ-Ý]", trecho):
            tipo = "lista"
        elif curto_sem_ponto(ini, fim):
            # Três ou mais linhas curtas seguidas são itens de lista, não títulos.
            vizinhos = sum(
                1 for j in (n - 1, n + 1) if 0 <= j < len(brutos) and curto_sem_ponto(*brutos[j])
            )
            tipo = "lista" if vizinhos == 2 else "titulo"
        else:
            tipo = "texto"
        paragrafos.append(_Paragrafo(ini, fim, conteudo, tipo))
    return paragrafos or [_Paragrafo(0, 0, 0, "texto")]


def _preparar(materiais: list[Material]) -> list[_Doc]:
    docs = []
    for i, material in enumerate(materiais):
        texto = preparar(material.texto)
        doc = _Doc(i, material.nome, texto, dobrar(texto), _classificar(texto))
        for m in _PALAVRA.finditer(texto):
            paragrafo = doc.paragrafo_em(m.start())
            inicial = _e_inicial(texto, paragrafo, m.start())
            doc.tokens.append(
                _Token(i, len(doc.tokens), m.start(), m.end(), m.group(), inicial,
                       inicial or paragrafo.tipo in ("titulo", "legenda", "caixa_alta"))
            )
        _marcar_caixa_alta(doc)
        docs.append(doc)
    return docs


def _marcar_caixa_alta(doc: _Doc) -> None:
    """Sequências de palavras em maiúsculas não são siglas nem escolhas de maiúscula."""
    def maiuscula(t):
        return t.forma.isupper() and t.forma.isalpha()

    tokens = doc.tokens
    i = 0
    while i < len(tokens):
        if not maiuscula(tokens[i]):
            i += 1
            continue
        j = i
        while j + 1 < len(tokens) and maiuscula(tokens[j + 1]) and not doc.texto[tokens[j].fim:tokens[j + 1].inicio].strip(" ,–—-"):
            j += 1
        corrida = tokens[i:j + 1]
        longas = [t for t in corrida if len(t.forma) >= 2]  # "A ONU", "O IBGE": o artigo não conta
        if len(longas) >= 3 or (len(longas) == 2 and any(t.forma.lower() in _FUNCIONAIS for t in longas)):
            for t in corrida:
                t.em_caixa_alta = t.ambiguo = True
        i = j + 1


_MARCADOR_NO_MEIO = re.compile(r"(?:^|[\s;:(])(?:[a-zA-Z]|\d{1,3}|[IVXLC]{1,5})[).]?\s*[–—-]?\s*$")


def _e_inicial(texto: str, paragrafo: _Paragrafo, pos: int) -> bool:
    j = pos - 1
    while j >= paragrafo.inicio and texto[j] in _ABRE:
        j -= 1
    if j < paragrafo.conteudo:
        return True
    if texto[j] in ".!?…:":
        return True
    if texto[j] in "”’»)]\"'" and j > paragrafo.inicio:
        k = j - 1
        while k >= paragrafo.inicio and texto[k] in "”’»)]\"' ":
            k -= 1
        if k >= paragrafo.inicio and texto[k] in ".!?…:":
            return True  # “... fim.” Começo
    # Item no meio da linha: "a) Não", "II – Que", "1. Para".
    return bool(_MARCADOR_NO_MEIO.search(texto, max(paragrafo.inicio, pos - 12), pos)) and texto[j] in ").–—-"


def _chave(forma: str) -> str:
    return re.sub(r"[-‐'’\s.]", "", dobrar(forma))


def _forma_mais_comum(tokens: list[_Token]) -> str:
    preferidos = [t.forma for t in tokens if not t.ambiguo] or [t.forma for t in tokens]
    return Counter(preferidos).most_common(1)[0][0]


def _ocorrencia(t: _Token) -> Ocorrencia:
    return Ocorrencia(t.doc, t.inicio, t.fim)


def _achado_de_grupos(categoria, mensagem, grupos: dict[str, list[_Token]], chave="") -> Achado:
    """Achado com uma forma por grupo, da mais frequente para a menos (empate: a que vem antes)."""
    formas = [
        Forma(rotulo, [_ocorrencia(t) for t in sorted(toks, key=lambda t: (t.doc, t.inicio))])
        for rotulo, toks in grupos.items()
    ]
    formas.sort(key=lambda f: (-f.vezes, f.ocorrencias[0].material, f.ocorrencias[0].inicio))
    titulo = " / ".join(f.rotulo for f in formas)
    return Achado(categoria, titulo, mensagem, formas, sugestao=formas[0].rotulo, chave=chave)


# --- Grafia, hífen e maiúsculas -----------------------------------------------------------


def _vizinho(doc: _Doc, t: _Token, passo: int, pular_conectores: bool) -> _Token | None:
    i = t.indice + passo
    anterior = t
    while 0 <= i < len(doc.tokens):
        v = doc.tokens[i]
        entre = doc.texto[min(anterior.fim, v.fim):max(anterior.inicio, v.inicio)]
        if entre.strip():
            return None  # pontuação no meio
        if pular_conectores and v.forma.lower() in _CONECTORES:
            anterior, i = v, i + passo
            continue
        return v
    return None


def _maiusculo(t: _Token | None) -> bool:
    return bool(t) and t.forma[0].isupper() and not t.inicial


def _grupos_de_palavras(docs: list[_Doc]) -> dict[str, list[_Token]]:
    grupos: dict[str, list[_Token]] = defaultdict(list)
    for doc in docs:
        for t in doc.tokens:
            grupos[_chave(t.forma)].append(t)

    # Formas com hífen ou juntas também podem aparecer separadas: "bem-vindo" / "bem vindo".
    com_hifen = {
        chave: len(re.split(r"[-‐]", toks[0].forma))
        for chave, toks in grupos.items()
        if any(re.search(r"[-‐]", t.forma) for t in toks)
        and not any(p.lower() in _CLITICOS for t in toks for p in re.split(r"[-‐]", t.forma)[1:])
    }
    for doc in docs:
        tokens = doc.tokens
        for n in (2, 3, 4):
            for i in range(len(tokens) - n + 1):
                janela = tokens[i:i + n]
                if any(doc.texto[a.fim:b.inicio] != " " for a, b in zip(janela, janela[1:])):
                    continue
                partes = [t.forma.lower() for t in janela]
                if any(re.search(r"[-‐'’]", p) or p in _CLITICOS or len(p) == 1 for p in partes):
                    continue  # "pode se", "atendeu o": não são "pode-se", "atendeu-o"
                chave = _chave("".join(partes))
                if com_hifen.get(chave) == n or (
                    n == 2 and chave in grupos and len(chave) >= 6 and not set(partes) & _FUNCIONAIS
                ):
                    forma = doc.texto[janela[0].inicio:janela[-1].fim]
                    grupos[chave].append(
                        _Token(doc.indice, -1, janela[0].inicio, janela[-1].fim, forma,
                               janela[0].inicial, janela[0].ambiguo)
                    )
    return grupos


def _separadores(forma: str) -> str:
    return "".join("-" if c in "-‐" else " " for c in forma if c in "-‐ ")


def _verificar_grafia(docs: list[_Doc]) -> list[Achado]:
    achados = []
    for chave, toks in _grupos_de_palavras(docs).items():
        if len(toks) < 2 or len(chave) < 3:
            continue
        por_grafia: dict[str, list[_Token]] = defaultdict(list)
        for t in toks:
            por_grafia[t.forma.lower()].append(t)

        if len(por_grafia) > 1:
            hifen = len({_separadores(f) for f in por_grafia}) > 1
            todas_maiusculas = all(t.forma[0].isupper() for t in toks)
            nome_proprio = todas_maiusculas and any(not t.ambiguo for t in toks)
            if not (hifen or nome_proprio):
                continue  # "esta/está", "publico/público": palavras diferentes
            if all(re.fullmatch(r"[A-ZÀ-Ý]{2,}(?:['’]s|s)?", f) for ts in por_grafia.values() for f in {t.forma for t in ts}):
                continue  # ONG's / ONGs: regra do plural de siglas
            grupos = {_forma_mais_comum(ts): ts for ts in por_grafia.values()}
            mensagem = (
                "O mesmo termo aparece com e sem hífen (ou junto e separado)."
                if hifen
                else "O mesmo nome aparece escrito de formas diferentes (acentos ou letras)."
            )
            achados.append(
                _achado_de_grupos("grafia", mensagem, grupos, chave)
            )
            continue

        achado = _verificar_maiusculas(docs, chave, [t for t in toks if not t.ambiguo and t.indice >= 0])
        if achado:
            achados.append(achado)
    return achados


_DETERMINANTES = frozenset(
    """o a os as um uma uns umas do da dos das no na nos nas pelo pela pelos pelas ao à aos às este esta
    estes estas esse essa esses essas aquele aquela aqueles aquelas deste desta destes destas neste nesta
    desse dessa nesse nessa daquele daquela cada seu sua seus suas nosso nossa nossos nossas novo nova""".split()
)


def _uso_como_nome(doc: _Doc, t: _Token) -> bool:
    """"o Presidente", "a internet": palavra usada como substantivo, não referência numerada."""
    anterior = _vizinho(doc, t, -1, False)
    if not anterior or anterior.forma.lower() not in _DETERMINANTES:
        return False
    return not re.match(r"\s*(?:nº|n\.º|n°|\d|[IVXLC]+\b)", doc.texto[t.fim:t.fim + 8])


def _verificar_maiusculas(docs: list[_Doc], chave: str, toks: list[_Token]) -> Achado | None:
    por_forma: dict[str, list[_Token]] = defaultdict(list)
    for t in toks:
        por_forma[t.forma].append(t)
    if len(por_forma) < 2:
        return None
    sigla = any(f.isupper() and len(f) >= 2 for f in por_forma) and any(not f.isupper() for f in por_forma)

    if not sigla:
        # Só comparamos usos como substantivo: "o Presidente" × "o presidente".
        usos = [t for t in toks if _uso_como_nome(docs[t.doc], t)]
        minusculas = [t for t in usos if t.forma.islower()]

        def continuacao(t):
            v = _vizinho(docs[t.doc], t, 1, True)
            return v.forma.lower() if v else ""

        seguintes = {continuacao(t) for t in minusculas} - {""}
        maiusculas = [
            t for t in usos
            if not t.forma.islower()
            # "o Estado de São Paulo" é nome próprio; só conta se "o estado de São Paulo" também aparece.
            and (not _maiusculo(_vizinho(docs[t.doc], t, 1, True)) or continuacao(t) in seguintes)
        ]
        if not minusculas or not maiusculas:
            return None
        por_forma = defaultdict(list)
        for t in minusculas + maiusculas:
            por_forma[t.forma].append(t)

    if sigla:
        mensagem = (
            "A mesma sigla aparece em caixa-alta e só com a inicial maiúscula. Muitos manuais "
            "usam só a inicial nas siglas que se leem como palavra e têm mais de três letras "
            "(Ibama, Unesco) e caixa-alta nas demais (IBGE, ONU)."
        )
        return _achado_de_grupos("siglas", mensagem, dict(por_forma), chave)
    mensagem = (
        "A mesma palavra aparece com inicial maiúscula e minúscula (“o Presidente”, “o presidente”). "
        "Confira se é o mesmo sentido (cargo, instituição, área) e padronize. "
        "Começos de frase, títulos e referências numeradas (Lei nº 8.112) não contam."
    )
    return _achado_de_grupos("maiusculas", mensagem, dict(por_forma), chave)


# --- Siglas e abreviações ------------------------------------------------------------------

_ROMANO = re.compile(r"^[IVXLCDM]+$")
_SIGLAS_CONHECIDAS = frozenset(
    """CPF RG CEP CNPJ PIB TV DVD CD PDF URL HTML OK EUA DNA RNA HIV AIDS USB GPS SMS PC CEO RH TI
    ISBN ISSN QR LED UTI ONG""".split()
)
_SIGLA_ENTRE_PARENTESES = re.compile(r"\(([A-ZÀ-Ý][A-Za-zÀ-ÿ0-9]{1,11})\)")
_SIGLA_ANTES = re.compile(r"\b([A-ZÀ-Ý]{2,10})\s*\(([A-ZÀ-Ý][^()\n]{5,150})\)")
_SIGLA_COM_PONTOS = re.compile(r"(?<![\w.])((?:[A-ZÀ-Ý]\.){2,})")


def _e_sigla(forma: str) -> bool:
    letras = forma[:-1] if forma.endswith("s") else forma
    return (
        2 <= len(letras) <= 10 and letras.isupper() and letras.isalpha()
        and not _ROMANO.match(letras) and letras not in {"A", "O", "E"}
    )


def _expansao_antes(texto: str, abre: int, sigla: str) -> tuple[int, str] | None:
    """Nome por extenso que vem antes de "(SIGLA)": Organização das Nações Unidas (ONU)."""
    inicio_linha = max(texto.rfind("\n", 0, abre), max(texto.rfind(c, 0, abre) for c in ".;:()")) + 1
    palavras = list(_PALAVRA.finditer(texto, inicio_linha, abre))[-14:]
    if not palavras:
        return None
    alvo = sum(c.isupper() for c in sigla)
    alvo = alvo if alvo >= 2 else min(len(sigla), 5)
    melhor = None
    for k, p in enumerate(palavras):
        if not p.group()[0].isupper() or dobrar(p.group()[0]) != dobrar(sigla[0]):
            continue
        significativas = [w for w in palavras[k:] if w.group().lower() not in _CONECTORES]
        distancia = abs(len(significativas) - alvo)
        if melhor is None or distancia <= melhor[0]:
            melhor = (distancia, p.start())
    if melhor is None or melhor[0] > 3:
        return None
    return melhor[1], texto[melhor[1]:abre].strip()


def _nome_da_sigla(forma: str) -> str:
    """ONGs -> ONG; Ibama -> IBAMA (a chave é sempre em caixa-alta)."""
    if re.fullmatch(r"[A-ZÀ-Ý]{2,}s", forma):
        forma = forma[:-1]
    return forma.upper()


@dataclass
class _Sigla:
    usos: list[_Token] = field(default_factory=list)
    definicoes: list[tuple[Ocorrencia, str]] = field(default_factory=list)
    escritas: Counter = field(default_factory=Counter)  # como a sigla foi apresentada (Ibama)


def _verificar_siglas(docs: list[_Doc]) -> list[Achado]:
    siglas: dict[str, _Sigla] = defaultdict(_Sigla)
    trechos_de_definicao: set[tuple[int, int]] = set()

    for doc in docs:
        texto = doc.texto
        for m in _SIGLA_ENTRE_PARENTESES.finditer(texto):
            sigla = m.group(1)
            if sum(c.isupper() for c in sigla) < 2 and not sigla[0].isupper():
                continue
            achado = _expansao_antes(texto, m.start(), sigla)
            if not achado:
                continue
            inicio, expansao = achado
            if len(expansao.split()) < 2:
                continue
            siglas[_nome_da_sigla(sigla)].definicoes.append(
                (Ocorrencia(doc.indice, inicio, m.end()), expansao)
            )
            siglas[_nome_da_sigla(sigla)].escritas[sigla.rstrip("s") if _e_sigla(sigla) else sigla] += 1
            trechos_de_definicao.add((doc.indice, m.start(1)))
        for m in _SIGLA_ANTES.finditer(texto):
            sigla, expansao = m.group(1), m.group(2).strip()
            palavras = expansao.split()
            if len(palavras) < 2 or dobrar(palavras[0][0]) != dobrar(sigla[0]) or not _e_sigla(sigla):
                continue
            siglas[_nome_da_sigla(sigla)].definicoes.append((Ocorrencia(doc.indice, m.start(), m.end()), expansao))
            siglas[_nome_da_sigla(sigla)].escritas[sigla] += 1
            trechos_de_definicao.add((doc.indice, m.start(1)))

    for doc in docs:
        for t in doc.tokens:
            if t.em_caixa_alta or doc.paragrafo_em(t.inicio).tipo in ("titulo", "caixa_alta"):
                continue
            nome = _nome_da_sigla(t.forma)
            if _e_sigla(t.forma):
                if t.forma.lower() in _FUNCIONAIS and nome not in siglas:
                    continue  # "DE", "EM" soltos em maiúsculas
            elif nome not in siglas or t.forma not in siglas[nome].escritas:
                continue  # "Ibama" só é sigla quando o texto a apresenta assim; "em" nunca é "EM"
            if (t.doc, t.inicio) in trechos_de_definicao:
                continue
            siglas[nome].usos.append(t)

    achados = []
    sem_definicao: dict[str, list[_Token]] = {}
    for chave, s in sorted(siglas.items()):
        nome = s.escritas.most_common(1)[0][0] if s.escritas else chave
        if not s.definicoes:
            if s.usos and nome not in _SIGLAS_CONHECIDAS:
                sem_definicao[nome] = s.usos
            continue
        primeira_def = min(s.definicoes, key=lambda d: (d[0].material, d[0].inicio))[0]
        antes = [t for t in s.usos if (t.doc, t.inicio) < (primeira_def.material, primeira_def.inicio)]
        if antes:
            achados.append(Achado(
                "siglas", f"{nome}: usada antes de ser apresentada",
                "A sigla aparece antes do nome por extenso. O costume é apresentar o nome completo "
                "na primeira vez e a sigla depois.",
                [Forma("uso antes da apresentação", [_ocorrencia(t) for t in antes]),
                 Forma("apresentação", [primeira_def])],
                sugestao="", chave=_chave(nome),
            ))
        expansoes: dict[str, list[tuple[Ocorrencia, str]]] = defaultdict(list)
        for ocorrencia, expansao in s.definicoes:
            expansoes[dobrar(re.sub(r"\s+", " ", expansao))].append((ocorrencia, expansao))
        if len(expansoes) > 1:
            formas = [Forma(lista[0][1], [o for o, _ in lista]) for lista in expansoes.values()]
            formas.sort(key=lambda f: -f.vezes)
            achados.append(Achado(
                "siglas", f"{nome}: nomes por extenso diferentes",
                "A mesma sigla foi apresentada com nomes diferentes.", formas,
                sugestao=formas[0].rotulo, chave=_chave(nome),
            ))
        repetidas = Counter(o.material for o, _ in s.definicoes)
        if any(n > 1 for n in repetidas.values()):
            achados.append(Achado(
                "siglas", f"{nome}: apresentada mais de uma vez",
                "A sigla é apresentada (nome por extenso + sigla) mais de uma vez no mesmo material.",
                [Forma(f"{nome} apresentada", [o for o, _ in s.definicoes])], chave=_chave(nome),
            ))
        # Nome por extenso que volta depois da apresentação.
        expansao = s.definicoes[0][1]
        padrao = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, dobrar(expansao).split())) + r"(?!\w)")
        depois = []
        for doc in docs:
            for m in padrao.finditer(doc.dobrado):
                ocorrencia = Ocorrencia(doc.indice, m.start(), m.end())
                if (doc.indice, m.start()) > (primeira_def.material, primeira_def.inicio) and not any(
                    o.material == doc.indice and o.inicio <= m.start() < o.fim for o, _ in s.definicoes
                ):
                    depois.append(ocorrencia)
        if depois:
            achados.append(Achado(
                "siglas", f"{nome}: nome por extenso repetido",
                "Depois de apresentar a sigla, o texto volta ao nome por extenso. Confira se é "
                "intencional (variar a leitura) ou se a sigla basta.",
                [f for f in (Forma(expansao, depois), Forma(nome, [_ocorrencia(t) for t in s.usos])) if f.vezes],
                sugestao=nome, chave=_chave(nome),
            ))

    if sem_definicao:
        formas = [Forma(nome, [_ocorrencia(t) for t in usos]) for nome, usos in sem_definicao.items()]
        formas.sort(key=lambda f: -f.vezes)
        achados.append(Achado(
            "siglas", "Siglas sem o nome por extenso",
            "Estas siglas não são apresentadas em nenhum lugar. Confira se o público as conhece "
            "ou se o padrão do projeto pede o nome completo na primeira vez. "
            "(Siglas de uso geral, como CPF e PIB, ficam de fora.)",
            formas,
        ))

    # Plural com apóstrofo (ONG's) e siglas com pontos (O.N.U.).
    plurais: dict[str, list[Ocorrencia]] = defaultdict(list)
    for doc in docs:
        for m in re.finditer(r"\b([A-ZÀ-Ý]{2,10})(['’]s|s)\b", doc.texto):
            plurais["com apóstrofo" if m.group(2) != "s" else "sem apóstrofo"].append(
                Ocorrencia(doc.indice, m.start(), m.end())
            )
    if plurais.get("com apóstrofo"):
        formas = [
            Forma("com apóstrofo (ONG's)", plurais["com apóstrofo"], nao_recomendada=True),
            Forma("sem apóstrofo (ONGs)", plurais.get("sem apóstrofo", [])),
        ]
        achados.append(Achado(
            "siglas", "Plural de siglas",
            "Em português, o plural da sigla se faz só com “s” minúsculo, sem apóstrofo: ONGs, PMs.",
            [f for f in formas if f.vezes], sugestao="sem apóstrofo (ONGs)",
        ))
    com_pontos: dict[str, list[Ocorrencia]] = defaultdict(list)
    for doc in docs:
        for m in _SIGLA_COM_PONTOS.finditer(doc.texto):
            com_pontos[m.group(1).replace(".", "")].append(Ocorrencia(doc.indice, m.start(), m.end()))
    for nome, ocorrencias in com_pontos.items():
        if len(nome) >= 2 and nome.upper() in siglas and siglas[nome.upper()].usos:
            usos = siglas[nome.upper()].usos
            achados.append(Achado(
                "siglas", f"{nome}: com e sem pontos",
                "A mesma sigla aparece com pontos entre as letras e sem eles.",
                [Forma(nome, [_ocorrencia(t) for t in usos]),
                 Forma(".".join(nome) + ".", ocorrencias)],
                sugestao=nome, chave=_chave(nome),
            ))

    achados += _verificar_abreviacoes(docs)
    return achados


_ABREVIACOES = (
    (
        "Número (nº)",
        "Abreviatura de “número” escrita de jeitos diferentes. A forma mais usada no Brasil é “nº”, "
        "com o indicador ordinal (º), não o símbolo de grau (°).",
        (
            ("nº", r"\b[nN]º(?=\s?\d)", False),
            ("n.º", r"\b[nN]\.º(?=\s?\d)", False),
            ("n° (símbolo de grau)", r"\b[nN]\.?°(?=\s?\d)", True),
            ("no.", r"\b[nN]o\.(?=\s?\d)", True),
            ("núm.", r"\b[nN]úm\.(?=\s?\d)", False),
        ),
    ),
    (
        "Artigo (art.)",
        "“Artigo” aparece abreviado e por extenso antes do número.",
        (("art.", r"\b[aA]rt\.(?=\s?\d)", False), ("artigo", r"\b[aA]rtigo(?=\s\d)", False)),
    ),
    (
        "Página (p.)",
        "Abreviatura de “página” escrita de jeitos diferentes.",
        (
            ("p.", r"(?<![\w.])p{1,2}\.(?=\s?\d)", False),
            ("pág.", r"\bpágs?\.(?=\s?\d)", False),
            ("pg.", r"\bpgs?\.(?=\s?\d)", False),
        ),
    ),
)


def _estilos(docs: list[_Doc], estilos) -> list[Forma]:
    formas = []
    for rotulo, padrao, ruim in estilos:
        regex = re.compile(padrao) if isinstance(padrao, str) else padrao
        ocorrencias = [Ocorrencia(d.indice, m.start(), m.end()) for d in docs for m in regex.finditer(d.texto)]
        if ocorrencias:
            formas.append(Forma(rotulo, ocorrencias, nao_recomendada=ruim))
    return formas


def _achado_de_estilos(categoria, titulo, mensagem, formas: list[Forma], sugestao="") -> Achado | None:
    formas = [f for f in formas if f.vezes]
    if len(formas) > 1 or any(f.nao_recomendada for f in formas):
        formas.sort(key=lambda f: (f.nao_recomendada, -f.vezes))
        boas = [f for f in formas if not f.nao_recomendada]
        return Achado(categoria, titulo, mensagem, formas, sugestao=sugestao or (boas[0].rotulo if boas else ""))
    return None


def _verificar_abreviacoes(docs: list[_Doc]) -> list[Achado]:
    achados = []
    for titulo, mensagem, estilos in _ABREVIACOES:
        achado = _achado_de_estilos("siglas", titulo, mensagem, _estilos(docs, estilos))
        if achado:
            achados.append(achado)
    return achados


# --- Números, valores, datas, horas e unidades ---------------------------------------------

_MESES = "janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_EXTENSO_ATE_DEZ = "zero|dois|duas|três|quatro|cinco|seis|sete|oito|nove|dez"
_ANTES_DE_NUMERO_FIXO = re.compile(
    r"(?i)(?:art\.|arts\.|nº|n\.º|inciso|item|itens|p\.|pág\.|capítulo|cap\.|seção|figura|fig\.|tabela|"
    r"gráfico|quadro|anexo|lei|versão|nota|r\$|us\$|§|dia|dias|página|páginas|número|edição|ed\.|"
    r"volume|vol\.|parte|fase|nível|etapa|n\.|às|as|das|até)\s*$"
)


def _numeros_pequenos(docs: list[_Doc]) -> Achado | None:
    extenso = re.compile(rf"(?i)(?<![\w-])(?:{_EXTENSO_ATE_DEZ})(?=\s+[a-zà-ÿ])")
    algarismo = re.compile(r"(?<![\w.,/:\-ºª°$§])(?:\d|10)(?=\s+[a-zà-ÿ])")
    formas = {"por extenso (três dias)": [], "em algarismos (3 dias)": []}
    for doc in docs:
        for m in extenso.finditer(doc.texto):
            depois = doc.texto[m.end():m.end() + 12].lower()
            if doc.paragrafo_em(m.start()).tipo != "texto" or depois.lstrip().startswith(("de ", "horas")):
                continue
            formas["por extenso (três dias)"].append(Ocorrencia(doc.indice, m.start(), m.end()))
        for m in algarismo.finditer(doc.texto):
            paragrafo = doc.paragrafo_em(m.start())
            depois = doc.texto[m.end():m.end() + 14].lower().lstrip()
            if (
                paragrafo.tipo != "texto" or m.start() < paragrafo.conteudo
                or _ANTES_DE_NUMERO_FIXO.search(doc.texto[max(paragrafo.inicio, m.start() - 14):m.start()])
                or re.match(rf"(?:de\s+(?:{_MESES})|horas?\b|h\b|min|%|por cento|mil\b|milh|bilh)", depois)
            ):
                continue
            formas["em algarismos (3 dias)"].append(Ocorrencia(doc.indice, m.start(), m.end()))
    if all(formas.values()):
        return Achado(
            "numeros", "Números de zero a dez",
            "Os números pequenos aparecem ora por extenso, ora em algarismos. Muitos manuais "
            "escrevem de zero a dez por extenso e usam algarismos a partir de 11.",
            sorted((Forma(r, o) for r, o in formas.items()), key=lambda f: -f.vezes),
            sugestao="por extenso (três dias)",
        )
    return None


def _numeros_grandes(docs: list[_Doc]) -> Achado | None:
    com_grupos = re.compile(r"(?<![\d.,/:\-])\d{1,3}(?:([. \u00a0\u202f])\d{3})+(?:,\d+)?(?![\d/:\-]|[.,]\d)")
    sem_grupos = re.compile(r"(?<![\d.,/:\-])\d{4,}(?:,\d+)?(?![\d/:\-]|[.,]\d)")
    com_palavra = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d+)?\s(?:mil|milhão|milhões|bilhão|bilhões|trilhão|trilhões)\b")
    nomes = {".": "com ponto (1.000)", " ": "com espaço (1 000)"}
    grupos: dict[str, list[Ocorrencia]] = defaultdict(list)
    redondos = []
    for doc in docs:
        for m in com_grupos.finditer(doc.texto):
            grupos[nomes.get(m.group(1), nomes[" "])].append(Ocorrencia(doc.indice, m.start(), m.end()))
            if m.group().replace(m.group(1), "").endswith("000"):
                redondos.append(Ocorrencia(doc.indice, m.start(), m.end()))
        for m in sem_grupos.finditer(doc.texto):
            valor = m.group().split(",")[0]
            antes = doc.texto[max(0, m.start() - 8):m.start()].lower()
            if len(valor) == 4 and 1000 <= int(valor) <= 2199 or re.search(r"(?:cep|tel\.?|nº|n\.º)\s*$", antes):
                continue  # ano, CEP, telefone
            grupos["sem separador (1000)"].append(Ocorrencia(doc.indice, m.start(), m.end()))
            if valor.endswith("000"):
                redondos.append(Ocorrencia(doc.indice, m.start(), m.end()))
        for m in com_palavra.finditer(doc.texto):
            grupos["com palavra (10 mil)"].append(Ocorrencia(doc.indice, m.start(), m.end()))
    numericos = [k for k in grupos if k != "com palavra (10 mil)"]
    if len(numericos) > 1 or (grupos.get("com palavra (10 mil)") and redondos):
        formas = [Forma(r, o) for r, o in grupos.items()]
        if grupos.get("com palavra (10 mil)") and redondos and len(numericos) <= 1:
            formas = [Forma("com palavra (10 mil)", grupos["com palavra (10 mil)"]), Forma("só algarismos (10.000)", redondos)]
        formas.sort(key=lambda f: -f.vezes)
        return Achado(
            "numeros", "Números a partir de mil",
            "Os números grandes aparecem em formatos diferentes. O padrão brasileiro separa os "
            "milhares com ponto (1.000); para números redondos, muitos manuais preferem a "
            "palavra (10 mil, 2 milhões).",
            formas, sugestao=formas[0].rotulo,
        )
    return None


def _verificar_numeros(docs: list[_Doc]) -> list[Achado]:
    achados = [a for a in (_numeros_pequenos(docs), _numeros_grandes(docs)) if a]
    regras = (
        (
            "Porcentagens",
            "O símbolo de porcentagem aparece colado ao número e separado dele, ou por extenso.",
            (
                ("30% (colado)", r"\d%", False),
                ("30 % (com espaço)", r"\d[ \u00a0]%", False),
                ("30 por cento", r"\d\s+por\s+cento\b", False),
            ),
        ),
        (
            "Valores em reais",
            "Os valores em reais aparecem em formatos diferentes. O padrão é “R$” seguido de espaço: R$ 10,00.",
            (
                ("R$ 10 (com espaço)", r"R\$[ \u00a0]\d", False),
                ("R$10 (sem espaço)", r"R\$\d", False),
                ("10 reais (por extenso)", r"(?<![\w$])\d[\d.,]*(?:\s(?:mil|milhões|milhão|bilhões|bilhão)(?:\sde)?)?\sreais\b", False),
                ("RS 10 (letra S no lugar do cifrão)", r"\bRS\s?\d", True),
            ),
        ),
        (
            "Centavos em valores redondos",
            "Alguns valores redondos têm “,00” e outros não.",
            (
                ("com ,00 (R$ 10,00)", r"R\$\s?\d[\d.]*,00\b", False),
                ("sem centavos (R$ 10)", r"R\$\s?\d+(?:\.\d{3})*(?![\d,.]|\s(?:mil|milh|bilh))", False),
            ),
        ),
        (
            "Dólar",
            "O símbolo do dólar americano aparece de jeitos diferentes. O padrão é US$.",
            (("US$", r"\bUS\$", False), ("U$ (incompleto)", r"(?<![\w$])U\$", True)),
        ),
        (
            "Ordinais",
            "Os ordinais aparecem com sinais diferentes. O padrão é o indicador ordinal: 1º, 2ª.",
            (
                ("1º / 1ª", r"\b\d{1,3}[ºª](?![\w])", False),
                ("1.º (com ponto)", r"\b\d{1,3}\.[ºª]", False),
                ("1° (símbolo de grau)", r"\b(?:[1-9]|[12]\d|3[01])°(?=\s+[a-zà-ÿ])(?!\s+de\s)", True),
                ("1o / 1a (letra)", r"\b\d{1,2}[oa](?=\s+[a-zà-ÿ])", True),
            ),
        ),
        (
            "Separador decimal",
            "No Brasil, o separador decimal é a vírgula (3,5%). O ponto é o padrão em inglês.",
            (
                ("vírgula (3,5)", r"(?<![\d.,])\d+,\d{1,2}(?![\d,.])", False),
                (
                    "ponto (3.5)",
                    r"(?<![\d.,])\d+\.\d{1,2}(?![\d.,])(?=\s?(?:%|por cento|mil\b|milh|bilh|km|kg|m\b|cm|mm|g\b))",
                    True,
                ),
            ),
        ),
    )
    padroes = {"Valores em reais": "R$ 10 (com espaço)", "Dólar": "US$", "Ordinais": "1º / 1ª",
               "Separador decimal": "vírgula (3,5)"}
    for titulo, mensagem, estilos in regras:
        formas = _estilos(docs, estilos)
        if titulo == "Separador decimal" and not any(f.nao_recomendada for f in formas):
            continue  # só vírgula: está certo
        achado = _achado_de_estilos("numeros", titulo, mensagem, formas, padroes.get(titulo, ""))
        if achado:
            achados.append(achado)
    return achados


def _verificar_datas(docs: list[_Doc]) -> list[Achado]:
    achados = []
    numerica = re.compile(r"(?<![\d/.\-])(\d{1,2})([/.\-])(\d{1,2})\2(\d{4}|\d{2})(?![\d/.\-]\d)")
    formatos: dict[str, list[Ocorrencia]] = defaultdict(list)
    zeros: dict[str, list[Ocorrencia]] = defaultdict(list)
    for doc in docs:
        for m in numerica.finditer(doc.texto):
            dia, sep, mes, ano = m.groups()
            if not (1 <= int(dia) <= 31 and 1 <= int(mes) <= 12):
                continue
            o = Ocorrencia(doc.indice, m.start(), m.end())
            formatos[f"dd{sep}mm{sep}{'aaaa' if len(ano) == 4 else 'aa'}"].append(o)
            zeros["com zero (05/03)" if len(dia) == 2 and len(mes) == 2 else "sem zero (5/3)"].append(o)
        for m in re.finditer(r"\b\d{4}-\d{2}-\d{2}\b", doc.texto):
            formatos["aaaa-mm-dd"].append(Ocorrencia(doc.indice, m.start(), m.end()))
    if len(formatos) > 1:
        achados.append(Achado(
            "datas", "Datas em algarismos",
            "As datas em algarismos aparecem em formatos diferentes (separador ou ano com 2 e 4 dígitos).",
            sorted((Forma(k, v) for k, v in formatos.items()), key=lambda f: -f.vezes),
        ))
        achados[-1].sugestao = achados[-1].formas[0].rotulo
    if len(zeros) > 1:
        formas = sorted((Forma(k, v) for k, v in zeros.items()), key=lambda f: -f.vezes)
        achados.append(Achado(
            "datas", "Zero à esquerda nas datas",
            "Algumas datas têm zero à esquerda no dia ou no mês e outras não.", formas, sugestao=formas[0].rotulo,
        ))

    regras = (
        (
            "Primeiro dia do mês",
            "O primeiro dia do mês se escreve com o ordinal: 1º de maio.",
            (
                ("1º de", rf"(?i)\b1º\s+de\s+(?:{_MESES})\b", False),
                ("1 de (sem ordinal)", rf"(?i)(?<![\d.,])1\s+de\s+(?:{_MESES})\b", True),
            ),
        ),
        (
            "Meses com maiúscula",
            "Desde o Acordo Ortográfico de 1990, os meses se escrevem com minúscula: 19 de dezembro.",
            (
                ("mês com minúscula", rf"\b\d{{1,2}}º?\s+de\s+(?:{_MESES})\b", False),
                ("mês com maiúscula", rf"\b\d{{1,2}}º?\s+de\s+(?:{_MESES.title()})\b", True),
            ),
        ),
        (
            "Horas",
            "As horas aparecem em formatos diferentes. O padrão brasileiro é 14h e 14h30 "
            "(sem ponto, sem plural e sem espaço).",
            (
                ("14h / 14h30", r"\b(?:[01]?\d|2[0-3])h(?:[0-5]\d)?(?!\w)", False),
                ("14h30min", r"\b(?:[01]?\d|2[0-3])h[0-5]\dmin\b", False),
                ("14:30", r"(?<![\d:])(?:[01]?\d|2[0-3]):[0-5]\d(?![\d:])", False),
                ("14 horas", r"(?i)\b(?:às|as|das|até)\s(?:[01]?\d|2[0-3])\shoras\b", False),
                ("14 h (com espaço)", r"\b(?:[01]?\d|2[0-3])\sh\b(?!\w)", True),
                ("14hs (com plural)", r"\b(?:[01]?\d|2[0-3])\s?hs\b", True),
                ("14hrs", r"\b(?:[01]?\d|2[0-3])\s?hrs?\b", True),
            ),
        ),
    )
    for titulo, mensagem, estilos in regras:
        formas = _estilos(docs, estilos)
        if titulo == "Primeiro dia do mês" or titulo == "Meses com maiúscula":
            if not any(f.nao_recomendada for f in formas):
                continue
        if titulo == "Horas":
            # "14h30min" também casa com "14h30": desconta para não contar duas vezes.
            longas = {(o.material, o.inicio) for f in formas if f.rotulo == "14h30min" for o in f.ocorrencias}
            for f in formas:
                if f.rotulo == "14h / 14h30":
                    f.ocorrencias = [o for o in f.ocorrencias if (o.material, o.inicio) not in longas]
        padrao = {"Horas": "14h / 14h30", "Primeiro dia do mês": "1º de", "Meses com maiúscula": "mês com minúscula"}
        achado = _achado_de_estilos("datas", titulo, mensagem, formas, padrao.get(titulo, ""))
        if achado:
            achados.append(achado)
    return achados


# Unidade: (símbolo padrão, variações aceitas como iguais, nome por extenso).
_UNIDADES = (
    ("km/h", ("km/h",), r"quil[ôo]metros?\s+por\s+hora"),
    ("km²", ("km²", "km2"), r"quil[ôo]metros?\s+quadrados?"),
    ("m²", ("m²", "m2"), r"metros?\s+quadrados?"),
    ("km", ("km",), r"quil[ôo]metros?"),
    ("cm", ("cm",), r"cent[íi]metros?"),
    ("mm", ("mm",), r"mil[íi]metros?"),
    ("m", ("m",), r"metros?"),
    ("kg", ("kg",), r"quilos?|quilogramas?"),
    ("mg", ("mg",), r"miligramas?"),
    ("g", ("g",), r"gramas?"),
    ("t", ("t",), r"toneladas?"),
    ("mL", ("ml", "mL"), r"mililitros?"),
    ("L", ("l", "L"), r"litros?"),
    ("ha", ("ha",), r"hectares?"),
    ("°C", ("°C",), r"graus\s+Celsius"),
    ("kWh", ("kWh",), r"quilowatts?-hora"),
    ("GB", ("GB",), r"gigabytes?"),
    ("MB", ("MB",), r"megabytes?"),
)


def _verificar_unidades(docs: list[_Doc]) -> list[Achado]:
    achados = []
    ja_usado: set[tuple[int, int]] = set()  # "km/h" não pode contar também como "km"
    for simbolo, aceitos, extenso in _UNIDADES:
        base = re.escape(aceitos[0]).replace("²", "[²2]")
        if simbolo == "°C":
            base = r"[°º]\s?[cC]"
        abreviada = re.compile(rf"(?i)(?<![\w,.])(\d[\d.,]*)(\s?)({base})(s?)(\.?)(?![\w²/])")
        por_extenso = re.compile(rf"(?i)(?<![\w,.])\d[\d.,]*\s+(?:{extenso})\b")
        formas: dict[str, Forma] = {}

        def anotar(rotulo, ocorrencia, ruim=False):
            formas.setdefault(rotulo, Forma(rotulo, nao_recomendada=ruim)).ocorrencias.append(ocorrencia)

        for doc in docs:
            for m in abreviada.finditer(doc.texto):
                if (doc.indice, m.start()) in ja_usado:
                    continue
                numero, espaco, unidade, plural, ponto = m.groups()
                o = Ocorrencia(doc.indice, m.start(), m.start(1) + len(numero) + len(espaco) + len(unidade) + len(plural))
                ja_usado.add((doc.indice, m.start()))
                if simbolo == "°C" and "º" in unidade:
                    anotar("ºC (indicador ordinal no lugar do grau)", o, True)
                elif plural:
                    anotar(f"{simbolo}s (com plural)", o, True)
                elif unidade not in aceitos:
                    anotar(f"{unidade} (maiúsculas trocadas)", o, True)
                elif "2" in unidade:
                    anotar(f"{unidade} (2 em vez de ²)", o)
                elif espaco:
                    anotar(f"10 {simbolo}", o)
                else:
                    anotar(f"10{simbolo} (sem espaço)", o)
            for m in por_extenso.finditer(doc.texto):
                anotar("por extenso", Ocorrencia(doc.indice, m.start(), m.end()))
        if simbolo in ("m", "g", "t"):
            # Letra solta depois de número é ambígua ("3 g" pode ser item); só conta com outra forma.
            if len(formas) < 2:
                continue
        achado = _achado_de_estilos(
            "unidades", f"Unidade: {simbolo}",
            f"A unidade aparece escrita de jeitos diferentes. No padrão do Sistema Internacional, "
            f"o símbolo vem separado do número por espaço, sem ponto e sem plural: 10 {simbolo}.",
            list(formas.values()), sugestao=f"10 {simbolo}",
        )
        if achado:
            achados.append(achado)
    return achados


# --- Termos alternados ---------------------------------------------------------------------

TERMOS_ALTERNADOS = (
    ("E-mail", (("e-mail / email", ("e-mail", "e-mails", "email", "emails")),
                ("correio eletrônico", ("correio eletrônico", "correios eletrônicos")))),
    ("Site", (("site", ("site", "sites")), ("sítio eletrônico", ("sítio eletrônico", "sítios eletrônicos")),
              ("website", ("website", "websites", "web site", "web sites")))),
    ("Página inicial", (("home page", ("home page", "homepage", "home-page")), ("página inicial", ("página inicial",)))),
    ("Login", (("login", ("login", "logins")), ("log-in / log in", ("log-in", "log in")))),
    ("Pessoa com deficiência", (
        ("pessoa com deficiência", ("pessoa com deficiência", "pessoas com deficiência")),
        ("portador de deficiência", ("portador de deficiência", "portadora de deficiência", "portadores de deficiência",
                                     "portadoras de deficiência", "pessoa portadora de deficiência",
                                     "pessoas portadoras de deficiência")),
    )),
)


def _padrao(termo: str, exato: bool = False, plural: bool = False) -> re.Pattern:
    alvo = termo if exato else dobrar(termo)
    corpo = r"\s+".join(re.escape(p) for p in alvo.split())
    if plural and alvo[-1:].isalpha():
        corpo += "(?:s|es)?"  # "funcionário" também acha "funcionários"
    return re.compile(rf"(?<![\w-]){corpo}(?![\w-])")


def _buscar(docs: list[_Doc], termo: str, exato: bool = False, plural: bool = False) -> list[Ocorrencia]:
    padrao = _padrao(termo, exato, plural)
    return [
        Ocorrencia(d.indice, m.start(), m.end())
        for d in docs
        for m in padrao.finditer(d.texto if exato else d.dobrado)
    ]


def _verificar_termos(docs: list[_Doc]) -> list[Achado]:
    achados = []
    for titulo, alternativas in TERMOS_ALTERNADOS:
        formas = []
        for rotulo, variantes in alternativas:
            ocorrencias = sorted({o for v in variantes for o in _buscar(docs, v)}, key=lambda o: (o.material, o.inicio))
            if ocorrencias:
                formas.append(Forma(rotulo, ocorrencias))
        if len(formas) > 1:
            formas.sort(key=lambda f: -f.vezes)
            achados.append(Achado(
                "termos", titulo,
                "O texto alterna termos que dizem a mesma coisa. Numa publicação, vale escolher um "
                "e mantê-lo (cadastre a escolha no glossário do projeto).",
                formas, sugestao=formas[0].rotulo,
            ))
    return achados


# --- Glossário do projeto -------------------------------------------------------------------


def _verificar_glossario(docs: list[_Doc], glossario: list[EntradaGlossario]) -> list[Achado]:
    achados = []
    for entrada in glossario:
        preferida = entrada.preferida.strip()
        if not preferida:
            continue
        formas: dict[str, list[Ocorrencia]] = defaultdict(list)
        vistas: set[tuple[int, int]] = set()
        for variante in entrada.evitar:
            variante = variante.strip()
            if not variante or variante == preferida:
                continue
            exato = dobrar(variante) == dobrar(preferida)
            so_maiuscula = variante.lower() == preferida.lower()
            for o in _buscar(docs, variante, exato, plural=True):
                doc = docs[o.material]
                paragrafo = doc.paragrafo_em(o.inicio)
                if so_maiuscula and (
                    _e_inicial(doc.texto, paragrafo, o.inicio) or paragrafo.tipo in ("titulo", "caixa_alta", "legenda")
                ):
                    continue  # "Presidente" em começo de frase não contraria "presidente"
                if (o.material, o.inicio) not in vistas:
                    vistas.add((o.material, o.inicio))
                    formas[docs[o.material].texto[o.inicio:o.fim]].append(o)
        certas = 0
        for o in _buscar(docs, preferida, plural=True):
            doc = docs[o.material]
            escrita = doc.texto[o.inicio:o.fim]
            if (o.material, o.inicio) in vistas:
                continue
            if re.sub(r"\s+", " ", escrita) in (preferida, preferida + "s", preferida + "es"):
                certas += 1
                continue
            paragrafo = doc.paragrafo_em(o.inicio)
            inicial = _e_inicial(doc.texto, paragrafo, o.inicio)
            if inicial and escrita[1:].startswith(preferida[1:]) and escrita[0].upper() == preferida[0].upper():
                certas += 1
                continue  # maiúscula de começo de frase
            if paragrafo.tipo in ("titulo", "caixa_alta") and escrita.upper() == preferida.upper():
                certas += 1
                continue
            formas[escrita].append(o)
        if not formas:
            continue
        lista = sorted((Forma(rotulo, ocs) for rotulo, ocs in formas.items()), key=lambda f: -f.vezes)
        mensagem = entrada.nota or f"O glossário do projeto pede “{preferida}”."
        if certas:
            mensagem += f" A forma do glossário aparece {certas} {'vez' if certas == 1 else 'vezes'}."
        achados.append(Achado("glossario", preferida, mensagem, lista, sugestao=preferida, chave=_chave(preferida)))
    return achados


# --- Títulos e legendas ----------------------------------------------------------------------


def _estilo_de_titulo(titulo: str) -> str | None:
    titulo = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", titulo)
    letras = [c for c in titulo if c.isalpha()]
    if len(letras) >= 4 and all(c.isupper() for c in letras):
        return "CAIXA ALTA"
    palavras = [p for p in _PALAVRA.findall(titulo)[1:] if p.lower() not in _FUNCIONAIS and len(p) > 2]
    if not palavras:
        return None
    maiusculas = sum(p[0].isupper() for p in palavras)
    if maiusculas == len(palavras) and len(palavras) >= 2:
        return "Todas as Iniciais Maiúsculas"
    if maiusculas <= len(palavras) / 2:
        return "Só a primeira maiúscula"
    return None


def _verificar_titulos(docs: list[_Doc]) -> list[Achado]:
    achados = []
    estilos: dict[str, list[Ocorrencia]] = defaultdict(list)
    numeracao: list[Forma] = []
    for doc in docs:
        ultimo: list[int] = []
        for p in doc.paragrafos:
            if p.tipo not in ("titulo", "caixa_alta"):
                continue
            texto = doc.texto[p.inicio:p.fim]
            estilo = _estilo_de_titulo(texto)
            if estilo:
                estilos[estilo].append(Ocorrencia(doc.indice, p.inicio, p.fim))
            m = re.match(r"\s*(\d+(?:\.\d+)*)\.?\s+\S", texto)
            if not m:
                continue
            numero = [int(n) for n in m.group(1).split(".")]
            nivel = len(numero)
            esperado = (ultimo[:nivel - 1] + [ultimo[nivel - 1] + 1]) if len(ultimo) >= nivel else ultimo[:nivel - 1] + [1]
            if len(ultimo) < nivel - 1:
                esperado = numero  # pulou nível: não dá para saber o esperado
            if numero != esperado and ultimo:
                rotulo = f"{m.group(1)} depois de {'.'.join(map(str, ultimo))}"
                numeracao.append(Forma(rotulo, [Ocorrencia(doc.indice, p.inicio, p.fim)]))
            ultimo = numero
    if len(estilos) > 1:
        formas = sorted((Forma(k, v) for k, v in estilos.items()), key=lambda f: -f.vezes)
        achados.append(Achado(
            "titulos", "Maiúsculas nos títulos",
            "Os títulos (linhas curtas sem ponto final) seguem padrões diferentes de maiúsculas.",
            formas, sugestao=formas[0].rotulo,
        ))
    if numeracao:
        achados.append(Achado(
            "titulos", "Numeração dos títulos",
            "A numeração dos títulos pula ou repete números.", numeracao,
        ))

    legendas = []
    for doc in docs:
        for p in doc.paragrafos:
            if p.tipo != "legenda":
                continue
            texto = doc.texto[p.inicio:p.fim]
            m = _LEGENDA.match(texto)
            if not m:
                continue
            legendas.append((doc, p, m, texto))

    rotulos: dict[str, dict[str, list[Ocorrencia]]] = defaultdict(lambda: defaultdict(list))
    separadores: dict[str, list[Ocorrencia]] = defaultdict(list)
    pontos: dict[str, list[Ocorrencia]] = defaultdict(list)
    numeros: dict[tuple[int, str], list[tuple[int, Ocorrencia]]] = defaultdict(list)
    for doc, p, m, texto in legendas:
        o = Ocorrencia(doc.indice, p.inicio, p.fim)
        tipo = _TIPOS_DE_LEGENDA[m.group(1).lower()]
        rotulos[tipo][m.group(1)].append(o)
        nomes = {"–": "travessão (–)", "—": "travessão (—)", "-": "hífen (-)", ":": "dois-pontos (:)", ".": "ponto (.)"}
        separadores[nomes.get(m.group(3), "sem sinal")].append(o)
        pontos["com ponto final" if texto.rstrip().endswith(".") else "sem ponto final"].append(o)
        numeros[(doc.indice, tipo)].append((int(m.group(2)), o))
    for tipo, formas_rotulo in rotulos.items():
        if len(formas_rotulo) > 1:
            formas = sorted((Forma(k, v) for k, v in formas_rotulo.items()), key=lambda f: -f.vezes)
            achados.append(Achado(
                "titulos", f"Legendas: “{tipo}” escrito de jeitos diferentes",
                "O rótulo das legendas varia (por extenso, abreviado, caixa-alta).", formas, sugestao=formas[0].rotulo,
            ))
    for titulo, grupo, mensagem in (
        ("Legendas: sinal depois do número", separadores, "Depois do número da legenda, o sinal varia (Figura 1 – / Figura 1:)."),
        ("Legendas: ponto final", pontos, "Algumas legendas terminam com ponto e outras não."),
    ):
        if len(grupo) > 1:
            formas = sorted((Forma(k, v) for k, v in grupo.items()), key=lambda f: -f.vezes)
            achados.append(Achado("titulos", titulo, mensagem, formas, sugestao=formas[0].rotulo))

    problemas = []
    for (_, tipo), lista in numeros.items():
        esperado = 1
        vistos = set()
        for numero, o in lista:
            if numero in vistos:
                problemas.append(Forma(f"{tipo} {numero} repetida", [o]))
            elif numero != esperado:
                problemas.append(Forma(f"{tipo} {numero} (esperava {esperado})", [o]))
            vistos.add(numero)
            esperado = numero + 1
    if problemas:
        achados.append(Achado("titulos", "Numeração das legendas", "A numeração das legendas pula ou repete números.", problemas))

    citacao = re.compile(r"(?i)\b(figura|fig\.|tabela|tab\.|gráfico|quadro|mapa|imagem|ilustração)\s+(\d+)\b")
    sem_legenda = []
    for doc in docs:
        tipos_com_legenda = {tipo for (indice, tipo) in numeros if indice == doc.indice}
        numeros_do_doc = {(tipo, n) for (indice, tipo), lista in numeros.items() if indice == doc.indice for n, _ in lista}
        for m in citacao.finditer(doc.texto):
            if doc.paragrafo_em(m.start()).tipo == "legenda":
                continue
            tipo = _TIPOS_DE_LEGENDA[m.group(1).lower()]
            if tipo in tipos_com_legenda and (tipo, int(m.group(2))) not in numeros_do_doc:
                sem_legenda.append(Forma(f"{m.group(1)} {m.group(2)}", [Ocorrencia(doc.indice, m.start(), m.end())]))
    if sem_legenda:
        achados.append(Achado(
            "titulos", "Citadas no texto, sem legenda",
            "O texto cita figuras ou tabelas cujo número não aparece em nenhuma legenda do mesmo material.",
            sem_legenda,
        ))

    fontes = _estilos(docs, (
        ("Fonte:", r"(?m)^\s*Fonte\s*:", False),
        ("FONTE:", r"(?m)^\s*FONTE\s*:", False),
        ("Fonte –", r"(?m)^\s*Fonte\s*[–—-]", False),
    ))
    achado = _achado_de_estilos("titulos", "Linhas de fonte", "A linha de fonte das figuras e tabelas varia.", fontes)
    if achado:
        achados.append(achado)
    return achados


# --- Tudo junto -----------------------------------------------------------------------------


def verificar(
    materiais: list[Material],
    categorias: list[str] | None = None,
    glossario: list[EntradaGlossario] | None = None,
) -> list[Achado]:
    """Achados de consistência, por categoria (na ordem de CATEGORIAS) e frequência."""
    materiais = [m for m in materiais if m.texto.strip()]
    if not materiais:
        return []
    categorias = list(categorias or CATEGORIAS)
    docs = _preparar(materiais)
    achados: list[Achado] = []
    if "glossario" in categorias and glossario:
        achados += _verificar_glossario(docs, glossario)
    if "grafia" in categorias or "maiusculas" in categorias or "siglas" in categorias:
        achados += [a for a in _verificar_grafia(docs) if a.categoria in categorias]
    if "siglas" in categorias:
        achados += _verificar_siglas(docs)
    if "termos" in categorias:
        achados += _verificar_termos(docs)
    if "numeros" in categorias:
        achados += _verificar_numeros(docs)
    if "datas" in categorias:
        achados += _verificar_datas(docs)
    if "unidades" in categorias:
        achados += _verificar_unidades(docs)
    if "titulos" in categorias:
        achados += _verificar_titulos(docs)

    # O que o glossário já aponta não se repete em outra categoria.
    cobertas = {_chave(e.preferida) for e in glossario or []} | {
        _chave(v) for e in glossario or [] for v in e.evitar
    }
    achados = [a for a in achados if a.categoria == "glossario" or not a.chave or a.chave not in cobertas]
    ordem = list(CATEGORIAS)
    achados.sort(key=lambda a: (ordem.index(a.categoria), -a.total))
    return achados


def nome_do_material(materiais: list[Material], ocorrencia: Ocorrencia) -> str:
    return materiais[ocorrencia.material].nome if 0 <= ocorrencia.material < len(materiais) else ""


# --- Glossários: arquivo .csv e pasta do app --------------------------------------------------

PASTA_GLOSSARIOS = Path(__file__).resolve().parent.parent / "dados" / "glossarios"
COLUNAS = ("Use", "Em vez de", "Observação")


def _variantes(celula: str) -> tuple[str, ...]:
    return tuple(v.strip() for v in re.split(r"[;|,\n]", celula or "") if v.strip())


def _celula(valor) -> str:
    """Texto de uma célula da tabela (vazia pode vir como None ou NaN)."""
    if valor is None or (isinstance(valor, float) and valor != valor):
        return ""
    return str(valor).strip()


def glossario_de_linhas(linhas) -> list[EntradaGlossario]:
    """Linhas como dicionários com as COLUNAS (as da tabela da tela)."""
    entradas = []
    for linha in linhas:
        preferida = _celula(linha.get(COLUNAS[0]))
        if preferida:
            entradas.append(
                EntradaGlossario(preferida, _variantes(_celula(linha.get(COLUNAS[1]))), _celula(linha.get(COLUNAS[2])))
            )
    return entradas


def glossario_para_linhas(entradas: list[EntradaGlossario]) -> list[dict]:
    return [{COLUNAS[0]: e.preferida, COLUNAS[1]: ", ".join(e.evitar), COLUNAS[2]: e.nota} for e in entradas]


def glossario_de_csv(dados: bytes | str) -> list[EntradaGlossario]:
    """Lê um .csv (do Excel ou do próprio app): Use; Em vez de; Observação."""
    texto = dados.decode("utf-8-sig", errors="replace") if isinstance(dados, bytes) else dados
    try:
        dialeto = csv.Sniffer().sniff(texto[:2000], delimiters=";,\t")
        separador = dialeto.delimiter
    except csv.Error:
        separador = ";"
    linhas = list(csv.reader(io.StringIO(texto), delimiter=separador))
    if linhas and dobrar(linhas[0][0].strip()) in ("use", "usar", "preferida", "forma preferida", "termo"):
        linhas = linhas[1:]
    return glossario_de_linhas(
        {COLUNAS[i]: (linha[i] if i < len(linha) else "") for i in range(3)} for linha in linhas if linha
    )


def glossario_para_csv(entradas: list[EntradaGlossario]) -> bytes:
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(COLUNAS)
    for linha in glossario_para_linhas(entradas):
        escritor.writerow(linha.values())
    return saida.getvalue().encode("utf-8-sig")  # o Excel abre com acentos


def _arquivo(nome: str, pasta: Path) -> Path:
    base = re.sub(r"[^a-z0-9]+", "-", dobrar(nome)).strip("-") or "glossario"
    return pasta / f"{base}.json"


def listar_glossarios(pasta: Path = PASTA_GLOSSARIOS) -> list[str]:
    if not pasta.is_dir():
        return []
    nomes = []
    for arquivo in sorted(pasta.glob("*.json")):
        try:
            nomes.append(json.loads(arquivo.read_text(encoding="utf-8"))["nome"])
        except (OSError, ValueError, KeyError):
            continue
    return sorted(nomes, key=dobrar)


def carregar_glossario(nome: str, pasta: Path = PASTA_GLOSSARIOS) -> list[EntradaGlossario]:
    try:
        dados = json.loads(_arquivo(nome, pasta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return glossario_de_linhas(dados.get("entradas", []))


def salvar_glossario(nome: str, entradas: list[EntradaGlossario], pasta: Path = PASTA_GLOSSARIOS) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    dados = {"nome": nome.strip(), "entradas": glossario_para_linhas(entradas)}
    _arquivo(nome, pasta).write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def apagar_glossario(nome: str, pasta: Path = PASTA_GLOSSARIOS) -> None:
    _arquivo(nome, pasta).unlink(missing_ok=True)
