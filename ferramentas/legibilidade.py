"""Analisador de legibilidade e adequação ao público.

Tudo é calculado aqui mesmo, sem internet. São estimativas automáticas:
- frases e parágrafos: o texto é dividido nos finais de frase (. ! ? …), sem
  cortar abreviaturas comuns (Sr., art., p., nº...). Linhas curtas sem ponto
  final (títulos, itens de lista) ficam fora das médias;
- sílabas: contadas por regra (ditongos, hiatos, qu/gu), não por dicionário;
- voz passiva: "ser" + particípio (foi aprovado, são feitas), sem a passiva com
  "se" (vende-se), que é ambígua demais para contar automaticamente;
- orações encadeadas: conectivos de subordinação por frase (que, onde, quando,
  embora, o qual...). "Que" também aparece em comparações ("mais do que"), então
  é um indício, não uma análise sintática;
- índice de Flesch adaptado ao português por Martins et al. (1996):
  248,835 − 1,015 × (palavras por frase) − 84,6 × (sílabas por palavra).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ferramentas.contador import preparar
from utils.texto import dobrar

# --- Públicos ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Perfil:
    nome: str
    descricao: str
    media_frase: int  # palavras por frase, em média
    frase_longa: int  # a partir de quantas palavras uma frase é marcada como longa
    paragrafo_longo: int  # palavras
    flesch_minimo: int
    passiva_maxima: int  # % das frases
    palavras_longas_maximo: int  # % de palavras com 4 sílabas ou mais
    conectivos_por_frase: int  # a partir de quantos a frase é marcada
    jargao_tolerado: bool


PERFIS: dict[str, Perfil] = {
    "infantil": Perfil(
        "Didático · anos iniciais (6 a 10 anos)",
        "Frases curtas e diretas, uma ideia por frase, vocabulário do dia a dia.",
        media_frase=12, frase_longa=18, paragrafo_longo=50, flesch_minimo=75,
        passiva_maxima=5, palavras_longas_maximo=10, conectivos_por_frase=2, jargao_tolerado=False,
    ),
    "juvenil": Perfil(
        "Didático · anos finais (11 a 14 anos)",
        "Frases ainda curtas; termos novos explicados quando aparecem.",
        media_frase=16, frase_longa=25, paragrafo_longo=70, flesch_minimo=50,
        passiva_maxima=10, palavras_longas_maximo=15, conectivos_por_frase=3, jargao_tolerado=False,
    ),
    "medio": Perfil(
        "Didático · ensino médio (15 a 17 anos)",
        "Períodos mais longos são aceitáveis, mas sem encadear muitas orações.",
        media_frase=20, frase_longa=30, paragrafo_longo=90, flesch_minimo=40,
        passiva_maxima=15, palavras_longas_maximo=20, conectivos_por_frase=3, jargao_tolerado=False,
    ),
    "publicidade": Perfil(
        "Publicitário",
        "Texto curto e direto: a primeira frase precisa ser entendida de imediato.",
        media_frase=12, frase_longa=18, paragrafo_longo=40, flesch_minimo=60,
        passiva_maxima=5, palavras_longas_maximo=15, conectivos_por_frase=2, jargao_tolerado=False,
    ),
    "editorial": Perfil(
        "Editorial · público geral",
        "Livros, revistas e jornais para leitores adultos: clareza e fluidez.",
        media_frase=22, frase_longa=35, paragrafo_longo=120, flesch_minimo=35,
        passiva_maxima=20, palavras_longas_maximo=22, conectivos_por_frase=4, jargao_tolerado=False,
    ),
    "tecnico": Perfil(
        "Técnico ou acadêmico",
        "Leitor especializado: termos técnicos são esperados; o risco é a frase interminável.",
        media_frase=28, frase_longa=45, paragrafo_longo=180, flesch_minimo=20,
        passiva_maxima=30, palavras_longas_maximo=30, conectivos_por_frase=5, jargao_tolerado=True,
    ),
}

# Faixas do índice de Flesch adaptado (Martins et al., 1996).
FAIXAS_FLESCH = (
    (75, "Muito fácil", "anos iniciais do ensino fundamental"),
    (50, "Fácil", "anos finais do ensino fundamental"),
    (25, "Difícil", "ensino médio e superior"),
    (-10_000, "Muito difícil", "textos acadêmicos e especializados"),
)


def faixa_flesch(indice: float) -> tuple[str, str]:
    for minimo, nome, escolaridade in FAIXAS_FLESCH:
        if indice >= minimo:
            return nome, escolaridade
    return FAIXAS_FLESCH[-1][1:]


# --- Contagem de sílabas ----------------------------------------------------------------

_VOGAIS = frozenset("aeiouáéíóúâêôãõàüy")
# Ditongos decrescentes e nasais: a segunda vogal fica na mesma sílaba (pai, mãe, pão).
_DITONGOS = frozenset(
    "ai au ei eu oi ou ui iu ão ãe õe ãi éi éu ói êi ôi âi".split()
)
_U_SEMIVOGAL = re.compile(r"(?<=[qg])[uü](?=[aeioáéíóâêôãõ])")


def silabas(palavra: str) -> int:
    """Número de sílabas de uma palavra (regra aproximada: ideia = 3, quando = 2)."""
    total = 0
    for parte in re.split(r"[-’']", palavra.lower()):
        parte = _U_SEMIVOGAL.sub("", parte)
        anterior = ""
        contagem = 0
        for letra in parte:
            if letra in _VOGAIS:
                if anterior and anterior + letra in _DITONGOS:
                    anterior = ""  # a vogal seguinte já começa outra sílaba (i-dei-a)
                    continue
                contagem += 1
                anterior = letra
            else:
                anterior = ""
        total += max(contagem, 1) if parte else 0
    return max(total, 1)


# --- Frases e parágrafos ----------------------------------------------------------------

_PALAVRA = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*")
_FIM_POSSIVEL = re.compile(r"[.!?…]+[\"'”’»)\]]*(?=\s|$)")
_ABREVIATURAS = frozenset(
    """sr sra srs sras srta dr dra drs dras prof profa profs sto sta av r art arts inc incs
    al p pp pág págs pg n nº núm vol vols ed eds cap caps fig figs tab ex obs cia ltda eng
    adv min máx mín aprox cf op cit tel jan fev mar abr mai jun jul ago set out nov dez séc
    v vv vs exmo exma ilmo ilma sec dep gov pres ver""".split()
)
_ABRE_FRASE = "\"“'‘«—–-([" + "•"


def _ponto_e_fim_de_frase(texto: str, comeco: int, marca: re.Match) -> bool:
    final = marca.group()
    resto = texto[marca.end():].lstrip(" \t")
    if resto and not (resto[0].isupper() or resto[0].isdigit() or resto[0] in _ABRE_FRASE or resto[0] == "\n"):
        return False  # "Ele disse... e saiu": continua a mesma frase
    if final.rstrip("\"'”’»)]") != ".":
        return True
    antes = re.search(r"([^\W_]+)$", texto[comeco:marca.start()])
    if not antes:
        return True
    palavra = antes.group(1).lower()
    if palavra in _ABREVIATURAS or (len(palavra) == 1 and palavra.isalpha()):
        return False  # Sr. Silva, art. 5º, J. R. R. Tolkien
    if palavra.isdigit() and not texto[comeco:antes.start()].strip():
        return False  # "1. Introdução": número de item, não fim de frase
    return True


@dataclass
class Frase:
    inicio: int
    fim: int
    palavras: int
    silabas: int
    longas: int  # palavras de 4 sílabas ou mais
    conectivos: list[tuple[int, int]] = field(default_factory=list)
    passivas: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class Paragrafo:
    inicio: int
    fim: int
    palavras: int
    frases: list[Frase]
    titulo: bool  # linha curta sem ponto final: título ou item de lista


_SEM_PONTO_FINAL = re.compile(r"[^.!?…:;\"'”’»)\]]\s*$")


def _paragrafos(texto: str) -> list[tuple[int, int]]:
    trechos, pos = [], 0
    for linha in texto.split("\n"):
        ini = pos + (len(linha) - len(linha.lstrip()))
        fim = pos + len(linha.rstrip())
        if fim > ini:
            trechos.append((ini, fim))
        pos += len(linha) + 1
    return trechos


def dividir_frases(texto: str, inicio: int, fim: int) -> list[tuple[int, int]]:
    """Frases de um parágrafo, como (início, fim) no texto."""
    frases, comeco = [], inicio
    trecho = texto[:fim]
    for marca in _FIM_POSSIVEL.finditer(trecho, inicio):
        if _ponto_e_fim_de_frase(trecho, comeco, marca):
            frases.append((comeco, marca.end()))
            comeco = marca.end()
    if trecho[comeco:fim].strip():
        frases.append((comeco, fim))
    ajustadas = []
    for ini, f in frases:
        bruto = texto[ini:f]
        ini += len(bruto) - len(bruto.lstrip())
        if ini < f:
            ajustadas.append((ini, f))
    return ajustadas


# --- Conectivos, passiva, jargão, densidade -----------------------------------------------

# Em `dobrar` (sem acentos, minúsculas): a posição é a mesma do texto original.
_CONECTIVOS = re.compile(
    r"\b(?:que|quem|cujos?|cujas?|onde|quando|porque|embora|conquanto|caso|conforme|enquanto"
    r"|(?:o|a|os|as|no|na|nos|nas|do|da|dos|das|pelo|pela|pelos|pelas|ao|aos)\s+(?:qual|quais))\b"
)
_SER = (
    r"(?:e|sao|foi|foram|era|eram|sera|serao|seria|seriam|seja|sejam|fosse|fossem|for|forem|ser|serem"
    r"|sido|sendo)"
)
_PARTICIPIOS_IRREGULARES = (
    "feit dit post abert escrit vist cobert eleit aceit pag ganh gast pres mort suspens impress "
    "express aces entregue eleit extint frit solt envolt absolt"
).split()
_PASSIVA = re.compile(
    rf"\b{_SER}\s+(?:(?:ja|nao|tambem|ainda|muito|bem|logo|sempre|entao|depois|\w+mente)\s+)?"
    rf"(?:[a-zç]{{2,}}(?:ad|id)[oa]s?|[a-zç]+uid[oa]s?|(?:{'|'.join(_PARTICIPIOS_IRREGULARES)})(?:[oa]s?)?)\b"
)
# Palavras em -ado/-ido que não são particípio (o soldado, o advogado, o partido...).
_NAO_PARTICIPIOS = frozenset(
    """soldado advogado deputado delegado aliado mercado estado senado reinado bispado eleitorado
    partido sentido ruido apelido vestido marido tecido sentidos partidos ouvido ouvidos
    rapido valido timido solido liquido arido acido lucido palido humido umido candido
    cuidado obrigado obrigada pecado lado lados fado gado dado dados""".split()
)

JARGAO: dict[str, tuple[str, ...]] = {
    "Burocratês e juridiquês": (
        "outrossim", "destarte", "isto posto", "isso posto", "supracitado", "supracitada",
        "supracitados", "supracitadas", "supramencionado", "supramencionada", "retromencionado",
        "retromencionada", "retrocitado", "retrocitada", "em epígrafe", "em tela", "em comento",
        "no bojo", "data venia", "in casu", "ex vi", "no tocante", "no que tange",
        "no que concerne", "a nível de", "ao nível de", "via de regra", "sob a égide", "à guisa de",
        "mormente", "precipuamente", "porquanto", "hodiernamente", "diapasão", "em sede de",
        "por oportuno", "por meio desta", "cumpre salientar", "cumpre ressaltar", "insta salientar",
        "impende", "faz-se mister", "doravante", "ínsito", "nesta senda", "nessa senda",
    ),
    "Corporativês e anglicismos": (
        "alavancar", "alavancagem", "sinergia", "agregar valor", "mitigar", "operacionalizar",
        "disponibilizar", "empoderar", "empoderamento", "proativo", "proativa", "proatividade",
        "expertise", "know-how", "budget", "feedback", "stakeholder", "stakeholders", "deadline",
        "insight", "insights", "benchmark", "benchmarking", "brainstorm", "briefing", "follow-up",
        "kickoff", "mindset", "networking", "target", "compliance", "core business", "entregável",
        "entregáveis", "ressignificar", "customizar", "customização",
        "performar", "case de sucesso", "player", "players",
    ),
}

_PALAVRAS_FUNCIONAIS = frozenset(
    """a o as os um uma uns umas de da do das dos em na no nas nos por pela pelo pelas pelos para pra
    com sem sob sobre entre até ante após desde contra perante e ou mas nem que se como quando onde
    porque pois porém contudo todavia entretanto também já não sim mais menos muito muita muitos muitas
    pouco pouca tão tanto ao aos à às este esta estes estas esse essa esses essas aquele aquela aqueles
    aquelas isto isso aquilo eu tu ele ela nós vós eles elas me te lhe nos vos lhes meu minha meus
    minhas seu sua seus suas nosso nossa nossos nossas o qual a qual quem cujo cuja ser é são foi foram
    era eram será serão seria estar está estão estava estavam ter tem têm tinha tinham haver há havia
    vai vão ir""".split()
)
_NOMINALIZACAO = re.compile(r"\w{3,}(?:ção|ções|mento|mentos|idade|idades|ância|âncias|ência|ências|ismo|ismos)\b")
_SIGLA = re.compile(r"\b[A-ZÀ-Ý]{2,}s?\b")


def _termos_de_jargao(extras: tuple[str, ...]) -> list[tuple[str, str]]:
    termos = [(t, grupo) for grupo, lista in JARGAO.items() for t in lista]
    termos += [(t.strip(), "Termos técnicos do projeto") for t in extras if t.strip()]
    vistos, unicos = set(), []
    for termo, grupo in termos:
        chave = dobrar(termo)
        if chave not in vistos:
            vistos.add(chave)
            unicos.append((termo, grupo))
    return unicos


# --- Análise ----------------------------------------------------------------------------


@dataclass
class Jargao:
    termo: str
    grupo: str
    posicoes: list[tuple[int, int]]


@dataclass
class Analise:
    texto: str
    paragrafos: list[Paragrafo]
    palavras: int
    silabas: int
    palavras_longas: int
    palavras_de_conteudo: int
    nominalizacoes: int
    siglas: int
    jargao: list[Jargao]

    @property
    def frases(self) -> list[Frase]:
        return [f for p in self.paragrafos if not p.titulo for f in p.frases]

    @property
    def paragrafos_de_texto(self) -> list[Paragrafo]:
        return [p for p in self.paragrafos if not p.titulo]

    @property
    def titulos(self) -> int:
        return sum(1 for p in self.paragrafos if p.titulo)

    @property
    def palavras_por_frase(self) -> float:
        frases = self.frases
        return sum(f.palavras for f in frases) / len(frases) if frases else 0.0

    @property
    def palavras_por_paragrafo(self) -> float:
        ps = self.paragrafos_de_texto
        return sum(p.palavras for p in ps) / len(ps) if ps else 0.0

    @property
    def frases_por_paragrafo(self) -> float:
        ps = self.paragrafos_de_texto
        return sum(len(p.frases) for p in ps) / len(ps) if ps else 0.0

    @property
    def silabas_por_palavra(self) -> float:
        frases = self.frases
        palavras = sum(f.palavras for f in frases)
        return sum(f.silabas for f in frases) / palavras if palavras else 0.0

    @property
    def flesch(self) -> float:
        if not self.frases:
            return 0.0
        return 248.835 - 1.015 * self.palavras_por_frase - 84.6 * self.silabas_por_palavra

    @property
    def percentual_palavras_longas(self) -> float:
        return 100 * self.palavras_longas / self.palavras if self.palavras else 0.0

    @property
    def frases_na_passiva(self) -> list[Frase]:
        return [f for f in self.frases if f.passivas]

    @property
    def percentual_passiva(self) -> float:
        frases = self.frases
        return 100 * len(self.frases_na_passiva) / len(frases) if frases else 0.0

    @property
    def conectivos_por_frase(self) -> float:
        frases = self.frases
        return sum(len(f.conectivos) for f in frases) / len(frases) if frases else 0.0

    @property
    def densidade_lexical(self) -> float:
        return 100 * self.palavras_de_conteudo / self.palavras if self.palavras else 0.0

    def por_cem_palavras(self, quantidade: int) -> float:
        return 100 * quantidade / self.palavras if self.palavras else 0.0

    @property
    def ocorrencias_de_jargao(self) -> int:
        return sum(len(j.posicoes) for j in self.jargao)


def analisar(texto: str, termos_tecnicos: tuple[str, ...] = ()) -> Analise:
    texto = preparar(texto)
    dobrado = dobrar(texto)
    paragrafos: list[Paragrafo] = []
    total_palavras = total_silabas = longas = conteudo = 0

    for ini, fim in _paragrafos(texto):
        palavras_par = list(_PALAVRA.finditer(texto, ini, fim))
        titulo = len(palavras_par) <= 12 and bool(_SEM_PONTO_FINAL.search(texto[ini:fim]))
        frases = []
        for f_ini, f_fim in ([(ini, fim)] if titulo else dividir_frases(texto, ini, fim)):
            palavras = list(_PALAVRA.finditer(texto, f_ini, f_fim))
            if not palavras:
                continue
            contagens = [silabas(p.group()) for p in palavras]
            frase = Frase(
                f_ini, f_fim, len(palavras), sum(contagens), sum(1 for c in contagens if c >= 4)
            )
            trecho = dobrado[:f_fim]
            frase.conectivos = [m.span() for m in _CONECTIVOS.finditer(trecho, f_ini)]
            frase.passivas = [
                m.span() for m in _PASSIVA.finditer(trecho, f_ini)
                if m.group().split()[-1] not in _NAO_PARTICIPIOS
            ]
            frases.append(frase)
        if not frases:
            continue
        n = sum(f.palavras for f in frases)
        paragrafos.append(Paragrafo(ini, fim, n, frases, titulo))
        if not titulo:
            total_palavras += n
            total_silabas += sum(f.silabas for f in frases)
            longas += sum(f.longas for f in frases)
            conteudo += sum(1 for p in palavras_par if p.group().lower() not in _PALAVRAS_FUNCIONAIS)

    corpo = "\n".join(texto[p.inicio:p.fim] for p in paragrafos if not p.titulo)
    jargao = []
    for termo, grupo in _termos_de_jargao(termos_tecnicos):
        padrao = re.compile(r"(?<![\w-])" + r"\s+".join(map(re.escape, dobrar(termo).split())) + r"(?![\w-])")
        posicoes = [m.span() for m in padrao.finditer(dobrado)]
        if posicoes:
            jargao.append(Jargao(termo, grupo, posicoes))
    jargao.sort(key=lambda j: -len(j.posicoes))

    return Analise(
        texto=texto,
        paragrafos=paragrafos,
        palavras=total_palavras,
        silabas=total_silabas,
        palavras_longas=longas,
        palavras_de_conteudo=conteudo,
        nominalizacoes=len(_NOMINALIZACAO.findall(corpo)),
        siglas=len(_SIGLA.findall(corpo)),
        jargao=jargao,
    )


# --- Avaliação para um público ------------------------------------------------------------


@dataclass(frozen=True)
class Indicador:
    nome: str
    valor: str
    referencia: str
    dentro: bool | None  # None: só informativo
    explicacao: str


def _br(n: float, casas: int = 1) -> str:
    return f"{n:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def avaliar(analise: Analise, perfil: Perfil) -> list[Indicador]:
    a = analise
    faixa, escolaridade = faixa_flesch(a.flesch)
    longas = [f for f in a.frases if f.palavras > perfil.frase_longa]
    paragrafos_longos = [p for p in a.paragrafos_de_texto if p.palavras > perfil.paragrafo_longo]
    encadeadas = [f for f in a.frases if len(f.conectivos) >= perfil.conectivos_por_frase]
    return [
        Indicador(
            "Índice de Flesch (adaptado)", f"{_br(a.flesch, 0)} · {faixa}", f"{perfil.flesch_minimo} ou mais",
            a.flesch >= perfil.flesch_minimo,
            f"Faixa “{faixa}”: costuma corresponder a {escolaridade}. Quanto maior, mais fácil.",
        ),
        Indicador(
            "Palavras por frase (média)", _br(a.palavras_por_frase), f"até {perfil.media_frase}",
            a.palavras_por_frase <= perfil.media_frase,
            "Frases longas obrigam o leitor a guardar muita informação antes do ponto.",
        ),
        Indicador(
            "Frases longas", f"{len(longas)} de {len(a.frases)}", f"acima de {perfil.frase_longa} palavras",
            not longas, "Frases que passam do limite do público; aparecem na lista de trechos.",
        ),
        Indicador(
            "Palavras por parágrafo (média)", _br(a.palavras_por_paragrafo),
            f"nenhum acima de {perfil.paragrafo_longo}",
            not paragrafos_longos,
            f"{len(paragrafos_longos)} parágrafo(s) acima do limite. Média de "
            f"{_br(a.frases_por_paragrafo)} frases por parágrafo.",
        ),
        Indicador(
            "Palavras longas (4 sílabas ou mais)", f"{_br(a.percentual_palavras_longas)}%",
            f"até {perfil.palavras_longas_maximo}%",
            a.percentual_palavras_longas <= perfil.palavras_longas_maximo,
            f"Complexidade do vocabulário. Média de {_br(a.silabas_por_palavra, 2)} sílabas por palavra.",
        ),
        Indicador(
            "Frases na voz passiva", f"{_br(a.percentual_passiva)}%", f"até {perfil.passiva_maxima}%",
            a.percentual_passiva <= perfil.passiva_maxima,
            "“Foi aprovado pelo conselho” em vez de “o conselho aprovou”: a passiva esconde ou adia quem age.",
        ),
        Indicador(
            "Orações encadeadas", f"{len(encadeadas)} frase(s)",
            f"menos de {perfil.conectivos_por_frase} conectivos por frase",
            not encadeadas,
            f"Frases com muitos “que”, “onde”, “o qual”, “embora”... "
            f"Média de {_br(a.conectivos_por_frase, 2)} por frase.",
        ),
        Indicador(
            "Jargão e termos técnicos", f"{a.ocorrencias_de_jargao} ocorrência(s)",
            "tolerado" if perfil.jargao_tolerado else "nenhum",
            None if perfil.jargao_tolerado else a.ocorrencias_de_jargao == 0,
            "Burocratês, corporativês e os termos que você cadastrou na barra lateral.",
        ),
        Indicador(
            "Densidade informacional", f"{_br(a.densidade_lexical, 0)}% de palavras de conteúdo",
            "informativo", None,
            f"{_br(a.por_cem_palavras(a.nominalizacoes))} nominalizações (-ção, -mento, -idade) e "
            f"{_br(a.por_cem_palavras(a.siglas))} siglas a cada 100 palavras. Quanto mais altos, "
            "mais concentrada a informação.",
        ),
    ]


def frases_longas(analise: Analise, perfil: Perfil) -> list[Frase]:
    return sorted((f for f in analise.frases if f.palavras > perfil.frase_longa), key=lambda f: -f.palavras)


def frases_encadeadas(analise: Analise, perfil: Perfil) -> list[Frase]:
    return sorted(
        (f for f in analise.frases if len(f.conectivos) >= perfil.conectivos_por_frase),
        key=lambda f: -len(f.conectivos),
    )


def paragrafos_longos(analise: Analise, perfil: Perfil) -> list[Paragrafo]:
    return [p for p in analise.paragrafos_de_texto if p.palavras > perfil.paragrafo_longo]
