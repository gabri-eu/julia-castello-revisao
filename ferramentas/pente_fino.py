"""Deslizes de escrita (o antigo Pente-fino): digitação, pontuação e grafia num texto.

Aparece na aba Consistência, junto das variações de forma.

Roda inteiro no app (nenhum site é consultado) e é conservador: só aponta o que
quase sempre é engano. Cada achado traz a explicação e, quando dá, a troca
sugerida. Quem decide é sempre a pessoa.

Para acrescentar um erro frequente: uma linha em ERROS_FREQUENTES.
Para acrescentar uma redundância: uma linha em REDUNDANCIAS.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from ferramentas.contador import preparar
from utils.texto import sem_acentos

CATEGORIAS = {
    "frequentes": "Erros frequentes",
    "acordo": "Grafia antiga (antes do Acordo de 1990)",
    "redundancias": "Redundâncias",
    "repeticao": "Palavras repetidas",
    "pontuacao": "Pontuação e maiúsculas",
    "pares": "Aspas e parênteses sem par",
    "aspas_tracos": "Aspas e travessões",
    "espacos": "Espaços",
}


@dataclass(frozen=True)
class Achado:
    inicio: int
    fim: int
    categoria: str
    mensagem: str
    sugestao: str | None = None  # o que vai no lugar de texto[inicio:fim]; None = só aviso
    conferir: str = ""  # termo para conferir na Busca de vocabulário


# --- Listas fáceis de ampliar ------------------------------------------------------------

# (forma errada, forma certa, explicação). Explicação vazia = "Grafia correta: <certa>."
# Palavras terminadas em vogal valem também no plural (excessões, previlégios...).
ERROS_FREQUENTES: list[tuple[str, str, str]] = [
    ("excessão", "exceção", ""),
    ("excessões", "exceções", ""),
    ("concerteza", "com certeza", "Escreve-se separado: com certeza."),
    ("derrepente", "de repente", "Escreve-se separado: de repente."),
    ("porisso", "por isso", "Escreve-se separado: por isso."),
    ("apartir", "a partir", "Escreve-se separado: a partir."),
    ("menas", "menos", "“Menos” não varia: menos pessoas."),
    ("seje", "seja", "Subjuntivo de “ser”: seja."),
    ("esteje", "esteja", "Subjuntivo de “estar”: esteja."),
    ("beneficiente", "beneficente", ""),
    ("cabelereiro", "cabeleireiro", ""),
    ("cabelereira", "cabeleireira", ""),
    ("mortandela", "mortadela", ""),
    ("asterístico", "asterisco", ""),
    ("previlégio", "privilégio", ""),
    ("previlegiado", "privilegiado", ""),
    ("previlegiada", "privilegiada", ""),
    ("impecilho", "empecilho", ""),
    ("mendingo", "mendigo", ""),
    ("metereologia", "meteorologia", ""),
    ("reinvindicação", "reivindicação", ""),
    ("reinvindicações", "reivindicações", ""),
    ("reinvindicar", "reivindicar", ""),
    ("frustado", "frustrado", ""),
    ("frustada", "frustrada", ""),
    ("losângulo", "losango", ""),
    ("bicabornato", "bicarbonato", ""),
    ("salchicha", "salsicha", ""),
    ("iorgute", "iogurte", ""),
    ("advinhar", "adivinhar", ""),
    ("advinha", "adivinha", ""),
    ("entertido", "entretido", ""),
    ("entertida", "entretida", ""),
    ("estrupo", "estupro", ""),
    ("cincoenta", "cinquenta", ""),
    ("quizer", "quiser", ""),
    ("quizerem", "quiserem", ""),
    ("quizesse", "quisesse", ""),
    ("quizessem", "quisessem", ""),
    ("conciência", "consciência", ""),
    ("ancioso", "ansioso", ""),
    ("anciosa", "ansiosa", ""),
    ("anciedade", "ansiedade", ""),
    ("paralizar", "paralisar", ""),
    ("paralizado", "paralisado", ""),
    ("paralizada", "paralisada", ""),
    ("paralização", "paralisação", ""),
    ("analizar", "analisar", ""),
    ("análize", "análise", ""),
    ("pesquizar", "pesquisar", ""),
    ("pesquiza", "pesquisa", ""),
    ("atravéz", "através", ""),
    ("atraz", "atrás", ""),
    ("previnir", "prevenir", ""),
    ("deslise", "deslize", ""),
    ("chingar", "xingar", ""),
    ("enchergar", "enxergar", ""),
    ("xuxu", "chuchu", ""),
    ("prazeiroso", "prazeroso", ""),
    ("prazeirosa", "prazerosa", ""),
    ("rúbrica", "rubrica", ""),
    ("gratuíto", "gratuito", ""),
    ("gratuíta", "gratuita", ""),
    ("ítem", "item", ""),
    ("ítens", "itens", ""),
    ("ruím", "ruim", ""),
    ("juíz", "juiz", ""),
    ("raíz", "raiz", ""),
    ("récorde", "recorde", ""),
    ("púdico", "pudico", ""),
    ("bandeija", "bandeja", ""),
    ("carangueijo", "caranguejo", ""),
    ("sombrancelha", "sobrancelha", ""),
    ("trabesseiro", "travesseiro", ""),
    ("imbigo", "umbigo", ""),
    ("célebro", "cérebro", ""),
    ("supertição", "superstição", ""),
    ("entitulado", "intitulado", ""),
    ("entitulada", "intitulada", ""),
    ("entitular", "intitular", ""),
    ("obcessão", "obsessão", ""),
    ("ascenção", "ascensão", ""),
    ("pretenção", "pretensão", ""),
    ("extenção", "extensão", ""),
    ("compreenção", "compreensão", ""),
    ("suspenção", "suspensão", ""),
    ("discução", "discussão", ""),
    ("possue", "possui", "Forma verbal correta: ele possui."),
    ("constroe", "constrói", "Forma verbal correta: ele constrói."),
    ("destroe", "destrói", "Forma verbal correta: ele destrói."),
    ("interviu", "interveio", "“Intervir” conjuga-se como “vir”: ele interveio."),
    ("deteu", "deteve", "“Deter” conjuga-se como “ter”: ele deteve."),
    ("manteu", "manteve", "“Manter” conjuga-se como “ter”: ele manteve."),
    ("autofalante", "alto-falante", "O certo é alto-falante (que fala alto)."),
    ("auto-falante", "alto-falante", "O certo é alto-falante (que fala alto)."),
    ("bemvindo", "bem-vindo", ""),
    ("bemvinda", "bem-vinda", ""),
    ("mau-humorado", "mal-humorado", "O adjetivo é mal-humorado."),
    ("mau-humorada", "mal-humorada", "O adjetivo é mal-humorada."),
    ("mal humor", "mau humor", "O substantivo é mau humor (o contrário de bom humor)."),
    ("mal-humor", "mau humor", "O substantivo é mau humor (o contrário de bom humor)."),
    ("boas vindas", "boas-vindas", "Boas-vindas leva hífen."),
    ("haja visto", "haja vista", "A expressão é invariável: haja vista."),
    ("ao meu ver", "a meu ver", "Forma recomendada pelos manuais: a meu ver."),
    ("meio-dia e meio", "meio-dia e meia", "Meio-dia e meia (hora)."),
    ("entre eu e", "entre mim e", "Depois de preposição usa-se “mim”: entre mim e você."),
    ("afim de", "a fim de", "Para indicar finalidade é “a fim de”; “afim” quer dizer semelhante."),
]

# Crase antes de verbo ou de palavra masculina: sempre errada nestas expressões.
_SEM_CRASE = ("partir", "seguir", "respeito", "pé", "cavalo", "prazo", "óleo", "lápis")

# (padrão, substituição com \1 etc., explicação)
REDUNDANCIAS: list[tuple[str, str, str]] = [
    (r"(su(?:b|bi)\w*|sob(?:e|em))\s+(?:para|pra)\s+cima", r"\1", "Quem sobe só pode ir para cima."),
    (r"(desc\w*)\s+(?:para|pra)\s+baixo", r"\1", "Quem desce só pode ir para baixo."),
    (r"(entr\w*)\s+(?:para|pra)\s+dentro", r"\1", "Quem entra só pode ir para dentro."),
    (r"(sa[iíe]\w*)\s+(?:para|pra)\s+fora", r"\1", "Quem sai só pode ir para fora."),
    (r"(elos?)\s+de\s+ligação", r"\1", "Elo já é ligação."),
    (r"(há\s+(?:\S+\s+){1,3}?)atrás", r"\1", "“Há” já indica tempo passado: há dois anos (ou dois anos atrás)."),
    (r"(acabamento)\s+final", r"\1", "Acabamento já é o final."),
    (r"(planej\w*)\s+antecipadamente", r"\1", "Planejar já é antecipar."),
    (r"(planejamento)\s+prévio", r"\1", "Planejamento já é prévio."),
    (r"(prev[eêiu]\w*)\s+antecipadamente", r"\1", "Prever já é antecipar."),
    (r"(surpresas?)\s+inesperadas?", r"\1", "Toda surpresa é inesperada."),
    (r"(encar\w*)\s+de\s+frente", r"\1", "Encarar já é olhar de frente."),
    (r"(repet\w*)\s+(?:de\s+novo|novamente)", r"\1", "Repetir já é fazer de novo."),
    (r"(consenso)\s+geral", r"\1", "Consenso já é geral."),
    (r"(brindes?)\s+grátis", r"\1", "Todo brinde é grátis."),
    (r"(grátis)\s+de\s+graça", r"\1", "Grátis e de graça são a mesma coisa."),
    (r"(multidão)\s+de\s+pessoas", r"\1", "Multidão já é de pessoas."),
    (r"(monopólio)\s+exclusivo", r"\1", "Monopólio já é exclusivo."),
    (r"(panorama)\s+geral", r"\1", "Panorama já é visão geral."),
    (r"(conviv\w*)\s+juntos?", r"\1", "Conviver já é viver junto."),
    (r"(metades)\s+iguais", r"\1", "Metades já são iguais."),
    (r"(habitat)\s+natural", r"\1", "Habitat já é o ambiente natural."),
    (r"(erário)\s+público", r"\1", "Erário já é dinheiro público."),
    (r"(hemorragia)\s+de\s+sangue", r"\1", "Hemorragia já é de sangue."),
    (r"(novidades?)\s+inéditas?", r"\1", "Novidade já é inédita."),
    (r"(critério)\s+pessoal", r"\1", "Critério já é pessoal."),
    (r"(opini(?:ão|ões))\s+pesso(?:al|ais)", r"\1", "Opinião já é pessoal."),
    (r"(exult\w*)\s+de\s+alegria", r"\1", "Exultar já é alegrar-se muito."),
    (r"todos\s+(foram|são|eram|estão|estavam|serão)\s+unânimes", r"\1 unânimes", "Unânimes já quer dizer todos."),
    (r"(superávit)\s+positivo", r"\1", "Superávit já é saldo positivo."),
    (r"(déficit)\s+negativo", r"\1", "Déficit já é saldo negativo."),
    (r"(anexos?)\s+juntos?", r"\1", "Anexo já vai junto."),
    (r"(estre(?:ar|ia|iam|ou|aram|ando|ará|arão|amos|ei))\s+pela\s+primeira\s+vez", r"\1", "Estrear já é a primeira vez."),
    (r"(abertura)\s+inaugural", r"\1", "Abertura já é inauguração."),
    (r"(amanhecer)\s+(?:do|o)\s+dia", r"\1", "Amanhecer já é o começo do dia."),
    (r"(empréstimos?)\s+temporários?", r"\1", "Todo empréstimo é temporário."),
    (r"(goteiras?)\s+(?:no|do)\s+teto", r"\1", "Goteira já vem do teto."),
    (r"(labaredas)\s+de\s+fogo", r"\1", "Labareda já é fogo."),
    (r"(conclus(?:ão|ões))\s+fina(?:l|is)", r"\1", "Conclusão já é o final."),
    (r"(detalhes)\s+minuciosos", r"\1", "Detalhe já é minúcia."),
]

# Prefixos terminados em vogal (regras do Acordo de 1990 para o hífen).
_PREFIXOS = (
    "anti", "auto", "contra", "extra", "infra", "intra", "macro", "micro", "mini", "multi",
    "neo", "pseudo", "semi", "supra", "ultra", "proto", "arqui", "maxi", "mega", "agro",
    "aero", "eletro", "foto", "geo", "hidro", "tele", "retro", "socio", "sócio",
)

# Abreviaturas comuns: depois delas o ponto não encerra a frase.
_ABREVIATURAS = {
    "etc", "sr", "sra", "srta", "dr", "dra", "prof", "profa", "av", "pág", "págs", "pp",
    "ex", "obs", "tel", "cel", "ltda", "cia", "aprox", "máx", "mín", "min", "art", "arts",
    "cap", "caps", "vol", "vols", "ed", "eds", "op", "cit", "fig", "figs", "ibid", "apud",
    "cf", "vs", "nº", "núm", "jan", "fev", "mar", "abr", "jun", "jul", "ago", "set", "out",
    "nov", "dez", "séc", "sto", "sta", "exmo", "exma", "ilmo", "ilma", "eng", "arq",
    "trad", "org", "orgs", "coord", "rev", "reimpr", "inc", "ref", "pça", "tv", "id",
}

_LIMITE = r"(?<![\w-])"
_FIM = r"(?![\w-])"
_VOGAIS = "aeiouáéíóúâêôãõà"


# --- Ajudantes -----------------------------------------------------------------------------


def _mesma_caixa(original: str, nova: str) -> str:
    """Copia maiúsculas do original: 'Excessão' -> 'Exceção', 'EXCESSÃO' -> 'EXCEÇÃO'."""
    letras = [c for c in original if c.isalpha()]
    if len(letras) > 1 and all(c.isupper() for c in letras):
        return nova.upper()
    if original[:1].isupper():
        return nova[:1].upper() + nova[1:]
    return nova


def _inicio_de_frase(texto: str, pos: int) -> bool:
    antes = texto[:pos].rstrip(" \t\u00a0“\"‘'(—–-")
    return not antes or antes.endswith(("\n", ".", "!", "?", "…", ":"))


def _paragrafos(texto: str) -> Iterator[tuple[int, str]]:
    inicio = 0
    for linha in texto.split("\n"):
        yield inicio, linha
        inicio += len(linha) + 1


def _por_regex(
    texto: str,
    categoria: str,
    padrao: str | re.Pattern,
    mensagem: str,
    sugestao: Callable[[re.Match], str | None] | None = None,
    conferir: Callable[[re.Match], str] | None = None,
    grupo: int = 0,
    flags: int = re.IGNORECASE,
) -> Iterator[Achado]:
    regex = re.compile(padrao, flags) if isinstance(padrao, str) else padrao
    for m in regex.finditer(texto):
        yield Achado(
            m.start(grupo),
            m.end(grupo),
            categoria,
            mensagem,
            sugestao(m) if sugestao else None,
            conferir(m) if conferir else "",
        )


# --- Erros frequentes ------------------------------------------------------------------------


def _compilar_frequentes() -> list[tuple[re.Pattern, str, str, bool]]:
    regras = []
    for errado, certo, explicacao in ERROS_FREQUENTES:
        meio = r"\s+".join(re.escape(p) for p in errado.split(" "))
        plural = " " not in errado and errado[-1] in _VOGAIS and certo[-1] in _VOGAIS
        padrao = re.compile(_LIMITE + meio + ("(s?)" if plural else "()") + _FIM, re.IGNORECASE)
        regras.append((padrao, certo, explicacao or f"Grafia correta: {certo}.", plural))
    return regras


_FREQUENTES = _compilar_frequentes()

_FAZEM = re.compile(
    _LIMITE + r"(fazem|faziam)(?=\s+(?:\d+|dois|duas|três|quatro|cinco|seis|sete|oito|nove|dez|"
    r"onze|doze|quinze|vinte|trinta|cem|muitos|muitas|vários|várias|alguns|algumas|poucos|poucas)\s+"
    r"(?:anos|meses|dias|semanas|horas|minutos|segundos|séculos|décadas)(\s+que\b)?)",
    re.IGNORECASE,
)


def _frequentes(texto: str) -> Iterator[Achado]:
    for padrao, certo, explicacao, _plural in _FREQUENTES:
        for m in padrao.finditer(texto):
            nova = _mesma_caixa(m.group(0), certo + m.group(1))
            yield Achado(m.start(), m.end(), "frequentes", explicacao, nova, certo)

    yield from _por_regex(
        texto,
        "frequentes",
        _LIMITE + r"à(\s+)(" + "|".join(_SEM_CRASE) + r")" + _FIM,
        "Não há crase antes de verbo nem de palavra masculina.",
        sugestao=lambda m: _mesma_caixa(m.group(0)[0], "a") + m.group(1) + m.group(2),
    )

    for m in _FAZEM.finditer(texto):
        antes = texto[: m.start()].rstrip().lower()
        if m.group(2) or antes.endswith("já") or _inicio_de_frase(texto, m.start()):
            nova = "faz" if m.group(1).lower() == "fazem" else "fazia"
            yield Achado(
                m.start(1), m.end(1), "frequentes",
                "“Fazer” indicando tempo passado não vai ao plural: faz dois anos.",
                _mesma_caixa(m.group(1), nova),
            )

    yield from _por_regex(
        texto,
        "frequentes",
        _LIMITE + r"houveram" + _FIM,
        "Confira: “haver” no sentido de existir ou acontecer não vai ao plural (houve muitos casos).",
    )


# --- Grafia anterior ao Acordo Ortográfico de 1990 -------------------------------------------

_ACENTOS_DIFERENCIAIS = {
    "pára": "para", "péla": "pela", "pélas": "pelas", "pélo": "pelo", "pêlo": "pelo",
    "pêlos": "pelos", "pólo": "polo", "pólos": "polos", "pêra": "pera", "pêras": "peras",
    "côa": "coa", "côas": "coas",
}

# Locuções que perderam o hífen (o Acordo manteve só exceções como cor-de-rosa).
_LOCUCOES_SEM_HIFEN = {
    "dia-a-dia": "dia a dia", "fim-de-semana": "fim de semana", "fins-de-semana": "fins de semana",
    "mão-de-obra": "mão de obra", "pé-de-moleque": "pé de moleque", "cara-de-pau": "cara de pau",
    "pão-de-ló": "pão de ló", "pôr-do-sol": "pôr do sol", "dona-de-casa": "dona de casa",
    "donas-de-casa": "donas de casa",
}

_MSG_ACORDO = "Grafia anterior ao Acordo Ortográfico de 1990."


def _acordo(texto: str) -> Iterator[Achado]:
    for m in re.finditer(r"\w+", texto):
        palavra = m.group(0)
        minuscula = palavra.lower()

        if "ü" in minuscula:
            nome_proprio = palavra[0].isupper() and not _inicio_de_frase(texto, m.start())
            if not nome_proprio:
                nova = palavra.replace("ü", "u").replace("Ü", "U")
                yield Achado(m.start(), m.end(), "acordo", "O trema foi abolido (fica só em nomes estrangeiros).", nova, nova.lower())
            continue

        # Ditongos abertos éi/ói perderam o acento nas paroxítonas: ideia, heroico, boia.
        ditongo = re.search(r"[éó]i", minuscula)
        if ditongo:
            resto = minuscula[ditongo.end():]
            paroxitona = any(c in _VOGAIS for c in resto) and re.search(r"(?:[aeo]s?|em|ens)$", minuscula)
            if paroxitona:
                i = ditongo.start()
                sem = {"é": "e", "ó": "o", "É": "E", "Ó": "O"}[palavra[i]]
                nova = palavra[:i] + sem + palavra[i + 1:]
                mensagem = "Ditongo aberto (éi, ói) em paroxítona perdeu o acento."
                if palavra[0].isupper() and not _inicio_de_frase(texto, m.start()):
                    # Nome próprio: lugares mudam (Coreia), nomes de pessoa não (Andréia).
                    mensagem += " Se for nome de pessoa, vale a grafia do registro."
                    yield Achado(m.start(), m.end(), "acordo", mensagem, None, nova.lower())
                else:
                    yield Achado(m.start(), m.end(), "acordo", mensagem, nova, nova.lower())
                continue

        # Hiatos êe e ôo perderam o acento: leem, veem, voo, enjoo.
        if re.search(r"êem$|ôos?$|ôo", minuscula):
            nova = palavra.replace("êem", "eem").replace("ÊEM", "EEM").replace("ôo", "oo").replace("ÔO", "OO")
            if nova != palavra:
                yield Achado(m.start(), m.end(), "acordo", "Os hiatos êe e ôo perderam o acento (leem, voo).", nova, nova.lower())
                continue

        if minuscula in _ACENTOS_DIFERENCIAIS:
            nova = _mesma_caixa(palavra, _ACENTOS_DIFERENCIAIS[minuscula])
            yield Achado(m.start(), m.end(), "acordo", "O Acordo aboliu este acento diferencial.", nova, nova.lower())

    for antiga, nova in _LOCUCOES_SEM_HIFEN.items():
        yield from _por_regex(
            texto, "acordo", _LIMITE + re.escape(antiga) + _FIM,
            "Locuções perderam o hífen no Acordo de 1990 (ficaram exceções como cor-de-rosa).",
            sugestao=lambda m, nova=nova: _mesma_caixa(m.group(0), nova),
            conferir=lambda m, nova=nova: nova,
        )

    yield from _hifen_com_prefixo(texto)


def _hifen_com_prefixo(texto: str) -> Iterator[Achado]:
    prefixos = "|".join(sorted(_PREFIXOS, key=len, reverse=True))
    msg_junta = "Pelo Acordo de 1990, este prefixo se junta à palavra (autoestima, antirrugas)."

    # Com hífen onde não deveria: auto-estima, anti-rugas, co-autor.
    for m in re.finditer(_LIMITE + r"(" + prefixos + r"|co)-(\w+)", texto, re.IGNORECASE):
        prefixo, palavra = m.group(1), m.group(2)
        base = sem_acentos(prefixo.lower())
        inicial = sem_acentos(palavra[0].lower())
        if palavra[0].isupper() and not palavra.isupper():
            continue  # antes de nome próprio o hífen fica (anti-Trump)
        if palavra.isupper():
            continue  # sigla
        if base != "co" and (inicial == "h" or inicial == base[-1]):
            continue  # anti-higiênico, micro-ondas: hífen correto
        if inicial in "rs":
            junta = palavra[0] + palavra  # antirrugas, ultrassom, corresponsável
        elif base == "co" and inicial == "h":
            junta = palavra[1:]  # coerdeiro
        else:
            junta = palavra
        prefixo_novo = prefixo if base != "socio" else prefixo[0] + "ocio"
        nova = prefixo_novo + junta
        yield Achado(m.start(), m.end(), "acordo", msg_junta, nova, nova.lower())

    # Sem hífen onde deveria: antiinflamatório, microondas, antihigiênico.
    variantes = {"a": "aáâã", "e": "eéê", "i": "ií", "o": "oóôõ", "u": "uú"}
    vogais_por_prefixo: dict[str, list[str]] = {}
    for p in _PREFIXOS:
        vogais_por_prefixo.setdefault(sem_acentos(p[-1]), []).append(p)
    for vogal, lista in vogais_por_prefixo.items():
        alternativas = "|".join(sorted(lista, key=len, reverse=True))
        padrao = _LIMITE + r"(" + alternativas + r")([" + variantes[vogal] + "h]\\w{3,})"
        for m in re.finditer(padrao, texto, re.IGNORECASE):
            nova = m.group(1) + "-" + m.group(2)
            yield Achado(
                m.start(), m.end(), "acordo",
                "Prefixo terminado na mesma vogal (ou antes de h) leva hífen: anti-inflamatório, micro-ondas.",
                nova, nova.lower(),
            )


# --- Redundâncias e repetições ---------------------------------------------------------------

_REDUNDANCIAS = [(re.compile(_LIMITE + p + _FIM, re.IGNORECASE), s, e) for p, s, e in REDUNDANCIAS]


def _redundancias(texto: str) -> Iterator[Achado]:
    for padrao, troca, explicacao in _REDUNDANCIAS:
        for m in padrao.finditer(texto):
            nova = re.sub(r"\s+$", "", m.expand(troca))
            yield Achado(m.start(), m.end(), "redundancias", f"Redundância: {explicacao}", nova)


_REPETIDA = re.compile(_LIMITE + r"(\w+)([ \t\u00a0]+)(\1)" + _FIM, re.IGNORECASE)


def _repeticoes(texto: str) -> Iterator[Achado]:
    for m in _REPETIDA.finditer(texto):
        palavra = m.group(1)
        if palavra.isdigit() or palavra.lower() == "se":  # "como se se tratasse" está certo
            continue
        yield Achado(
            m.start(), m.end(), "repeticao",
            "Palavra repetida. Se for de propósito (corre-corre), confira o hífen.",
            palavra,
        )


# --- Pontuação ---------------------------------------------------------------------------------


def _pontuacao(texto: str) -> Iterator[Achado]:
    yield from _por_regex(texto, "pontuacao", r"([,;:])(?:[ \t]*\1)+", "Pontuação repetida.", lambda m: m.group(1))
    yield from _por_regex(texto, "pontuacao", r",[ \t]*\.(?!\.)", "Vírgula seguida de ponto.")
    yield from _por_regex(
        texto, "pontuacao", r"(?<!\.)\.\.(?![./])",
        "Dois pontos finais seguidos: ponto final (.) ou reticências (...)?",
    )
    yield from _por_regex(texto, "pontuacao", r"\.{4,}", "Reticências têm três pontos.", lambda m: "...")
    yield from _por_regex(
        texto, "pontuacao", r"([?!])\.(?!\.)",
        "Depois de interrogação ou exclamação não vai ponto final.", lambda m: m.group(1),
    )
    yield from _maiuscula_depois_do_ponto(texto)


# --- Aspas e parênteses sem par -----------------------------------------------------------

# Sinal que fecha -> sinal que abre.
_FECHA_ABRE = {")": "(", "]": "[", "”": "“", "»": "«", "’": "‘"}
_ABERTOS_DENTRO = {
    "(": "o parêntese aberto", "[": "o colchete aberto", "“": "as aspas abertas",
    "«": "as aspas « abertas", "‘": "as aspas simples abertas",
}
_ABERTO_SEM_FECHAR = {
    "(": "Parêntese aberto e não fechado neste parágrafo.",
    "[": "Colchete aberto e não fechado neste parágrafo.",
    "“": "Aspas abertas e não fechadas neste parágrafo.",
    "«": "Aspas « abertas e não fechadas neste parágrafo.",
    "‘": "Aspas simples abertas e não fechadas neste parágrafo.",
}
_FECHA_SEM_ABRIR = {
    ")": "Parêntese fechando sem ter sido aberto.",
    "]": "Colchete fechando sem ter sido aberto.",
    "”": "Aspas fechando sem ter aberto.",
    "»": "Aspas » fechando sem ter aberto.",
}
_SINAIS_PAR = re.compile(r"[()\[\]“”«»‘’]")


def _pares(texto: str) -> Iterator[Achado]:
    """Parênteses, colchetes e aspas curvas que abrem e não fecham (ou o contrário).

    Vale por parágrafo. Exceções: carinhas (:-) ;( ), marcadores de lista (a) 1) iv) ),
    apóstrofo (d’água) e a citação de vários parágrafos, em que cada parágrafo
    abre aspas e só o último fecha.
    """
    paragrafos = list(_paragrafos(texto))
    for n, (inicio, paragrafo) in enumerate(paragrafos):
        pilha: list[tuple[str, int]] = []
        for m in _SINAIS_PAR.finditer(paragrafo):
            sinal, i = m.group(), m.start()
            antes, depois = paragrafo[:i], paragrafo[i + 1:]
            pos = inicio + i
            if sinal in "()[]" and antes.endswith((":", ";", ":-", ";-")):
                continue  # carinha :) ;(
            if sinal == "‘" and antes[-1:].isalnum() and depois[:1].isalnum():
                continue  # apóstrofo digitado com o sinal errado
            if sinal not in _FECHA_ABRE:
                pilha.append((sinal, pos))
                continue
            abre = _FECHA_ABRE[sinal]
            if pilha and pilha[-1][0] == abre:
                pilha.pop()
            elif any(s == abre for s, _ in pilha):
                # Sinais cruzados: (falou “vamos) embora”. O de dentro segue aberto
                # e ainda pode fechar adiante; o de fora sai da pilha.
                dentro = pilha[-1][0]
                j = max(k for k, (s, _) in enumerate(pilha) if s == abre)
                del pilha[j]
                yield Achado(
                    pos, pos + 1, "pares",
                    f"Sinais cruzados: antes de fechar aqui, feche {_ABERTOS_DENTRO[dentro]} lá dentro.",
                )
            elif sinal == "’":
                continue  # sem ‘ aberta, é apóstrofo (d’água, pingo d’)
            elif sinal == ")" and re.search(r"(?:^|\s)(?:[a-zA-Z]|\d{1,2}|[ivxIVX]{1,4})$", antes):
                continue  # marcador de lista: a) 1) iv)
            else:
                yield Achado(pos, pos + 1, "pares", _FECHA_SEM_ABRIR[sinal])
        proximo = next((p.lstrip() for _, p in paragrafos[n + 1:] if p.strip()), "")
        for sinal, pos in pilha:
            if sinal in "“«‘" and proximo.startswith(sinal):
                continue  # citação que continua no parágrafo seguinte
            yield Achado(pos, pos + 1, "pares", _ABERTO_SEM_FECHAR[sinal])

        retas = [m.start() for m in re.finditer('"', paragrafo)]
        if len(retas) % 2:
            pos = inicio + retas[-1]
            yield Achado(pos, pos + 1, "pares", "Número ímpar de aspas retas (\") neste parágrafo: falta abrir ou fechar.")


def _maiuscula_depois_do_ponto(texto: str) -> Iterator[Achado]:
    for m in re.finditer(r"([.!?])[ \t\u00a0]+([a-zà-öø-ÿ])", texto):
        anterior = re.search(r"(\S+)$", texto[: m.start(1)])
        if m.group(1) == "." and anterior:
            palavra = anterior.group(1).lstrip("([“\"'")
            letras = re.sub(r"[^\w]", "", palavra)
            if (
                palavra.endswith(".")  # reticências
                or "." in palavra  # a.C, i.e, site.com
                or len(letras) <= 2
                or letras.isdigit()
                or letras.lower() in _ABREVIATURAS
            ):
                continue
        yield Achado(
            m.start(2), m.end(2), "pontuacao",
            "Início de frase com minúscula.", m.group(2).upper(),
        )


# --- Aspas e travessões -----------------------------------------------------------------------


def _aspas_tracos(texto: str) -> Iterator[Achado]:
    for m in re.finditer('"', texto):
        i = m.start()
        antes = texto[i - 1] if i else ""
        abre = not antes or antes.isspace() or antes in "([{—–-/“‘"
        yield Achado(i, i + 1, "aspas_tracos", "Aspas retas: em texto editado, use aspas curvas (“ ”).", "“" if abre else "”")

    for m in re.finditer("'", texto):
        i = m.start()
        antes = texto[i - 1] if i else ""
        depois = texto[i + 1] if i + 1 < len(texto) else ""
        if antes.isalnum() and depois.isalnum():
            yield Achado(i, i + 1, "aspas_tracos", "Apóstrofo reto: use o curvo (’), como em d’água.", "’")
        else:
            abre = not antes or antes.isspace() or antes in "([{—–“"
            yield Achado(i, i + 1, "aspas_tracos", "Aspas simples retas: use as curvas (‘ ’).", "‘" if abre else "’")

    for m in re.finditer(r"(?<=\S)[ \t\u00a0]+-[ \t\u00a0]+(?=\S)", texto):
        if texto[m.start() - 1].isdigit() and texto[m.end()].isdigit():
            continue  # 10 - 20: intervalo, não travessão
        yield Achado(m.start(), m.end(), "aspas_tracos", "Hífen no lugar de travessão (—).", " — ")

    yield from _por_regex(
        texto, "aspas_tracos", r"(?m)^[ \t]*-[ \t]+(?=\S)",
        "Hífen abrindo a linha: em diálogo, use travessão (—).", lambda m: "— ",
    )
    yield from _por_regex(texto, "aspas_tracos", r"(?<!-)-{2,3}(?!-)", "Hifens seguidos: use travessão (—).", lambda m: "—")


# --- Espaços -------------------------------------------------------------------------------------


def _espacos(texto: str) -> Iterator[Achado]:
    yield from _por_regex(texto, "espacos", r"(?<=\S)[ \u00a0]{2,}(?=\S)", "Espaço duplo.", lambda m: " ")
    yield from _por_regex(
        texto, "espacos",
        r"(?<=[^\s(\[{“‘\"'])[ \u00a0]+(?=(?![:;]-?[()DPp])(?:[,;:!?…]|\.{1,3})(?:[\s”’\"')\]]|$))",
        "Espaço antes da pontuação.", lambda m: "",
    )
    yield from _por_regex(
        texto, "espacos", r"(?<=[^\W\d_])([,;])(?=[^\W\d_])",
        "Falta espaço depois da pontuação.", lambda m: m.group(1) + " ", grupo=1,
    )
    yield from _por_regex(
        texto, "espacos", r"(?<=[a-zà-öø-ÿ]{2})([.!?])(?=[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ])",
        "Falta espaço depois da pontuação.", lambda m: m.group(1) + " ", grupo=1, flags=0,
    )
    yield from _por_regex(
        texto, "espacos", r"(?<=[^\W\d_]{2})(:)(?=[^\W\d_]{2})",
        "Falta espaço depois dos dois-pontos.", lambda m: ": ", grupo=1,
    )
    yield from _por_regex(texto, "espacos", r"(?m)^[ \u00a0]+(?=\S)", "Espaço no início do parágrafo.", lambda m: "")
    yield from _por_regex(texto, "espacos", r"(?m)(?<=\S)[ \t\u00a0]+$", "Espaço no fim do parágrafo.", lambda m: "")
    yield from _por_regex(texto, "espacos", r"(?<=[(\[])[ \u00a0]+(?=\S)", "Espaço depois de abrir parêntese.", lambda m: "")
    yield from _por_regex(texto, "espacos", r"(?<=\S)[ \u00a0]+(?=[)\]])", "Espaço antes de fechar parêntese.", lambda m: "")
    yield from _por_regex(texto, "espacos", r"R\$(?=\d)", "Separe o símbolo do valor: R$ 10.", lambda m: "R$ ", flags=0)
    yield from _por_regex(texto, "espacos", r"(?<=\d)[ \u00a0]+(?=%)", "O símbolo % vem junto do número: 10%.", lambda m: "")
    yield from _por_regex(
        texto, "espacos", r"(?<=\d)(km|kg|cm|mm|mg|ml)(?![\w])",
        "Separe o número da unidade de medida: 10 km.", lambda m: " " + m.group(1), flags=0,
    )


_VERIFICACOES: dict[str, Callable[[str], Iterable[Achado]]] = {
    "frequentes": _frequentes,
    "acordo": _acordo,
    "redundancias": _redundancias,
    "repeticao": _repeticoes,
    "pontuacao": _pontuacao,
    "pares": _pares,
    "aspas_tracos": _aspas_tracos,
    "espacos": _espacos,
}


# --- Uso -------------------------------------------------------------------------------------


def revisar(texto: str, categorias: Iterable[str] | None = None) -> list[Achado]:
    """Achados no texto (já passado por `preparar`), em ordem de posição.

    Se dois achados se sobrepõem, vale o da categoria mais importante
    (a ordem de CATEGORIAS).
    """
    texto = preparar(texto)
    escolhidas = set(CATEGORIAS if categorias is None else categorias)
    aceitos: list[Achado] = []
    ocupado: list[tuple[int, int]] = []
    for categoria in CATEGORIAS:
        if categoria not in escolhidas:
            continue
        for achado in _VERIFICACOES[categoria](texto):
            if any(achado.inicio < fim and inicio < achado.fim for inicio, fim in ocupado):
                continue
            aceitos.append(achado)
            ocupado.append((achado.inicio, achado.fim))
    return sorted(aceitos, key=lambda a: (a.inicio, a.fim))


def corrigir(texto: str, achados: Iterable[Achado]) -> str:
    """Aplica as sugestões (os avisos sem sugestão ficam como estão)."""
    texto = preparar(texto)
    for achado in sorted((a for a in achados if a.sugestao is not None), key=lambda a: a.inicio, reverse=True):
        texto = texto[: achado.inicio] + achado.sugestao + texto[achado.fim:]
    return texto


def contexto(texto: str, achado: Achado, largura: int = 40) -> tuple[str, str, str]:
    """(antes, trecho, depois) em volta do achado, sem atravessar parágrafos."""
    texto = preparar(texto)
    inicio_linha = texto.rfind("\n", 0, achado.inicio) + 1
    fim_linha = texto.find("\n", achado.fim)
    fim_linha = len(texto) if fim_linha == -1 else fim_linha
    ini = max(inicio_linha, achado.inicio - largura)
    fim = min(fim_linha, achado.fim + largura)
    # Não corta palavras no meio: anda até o espaço mais próximo.
    if ini > inicio_linha:
        espaco = texto.find(" ", ini, achado.inicio)
        ini = espaco + 1 if espaco != -1 else ini
    if fim < fim_linha:
        espaco = texto.rfind(" ", achado.fim, fim)
        fim = espaco if espaco != -1 else fim
    antes = ("…" if ini > inicio_linha else "") + texto[ini: achado.inicio]
    depois = texto[achado.fim: fim] + ("…" if fim < fim_linha else "")
    return antes, texto[achado.inicio: achado.fim], depois


def numero_do_paragrafo(texto: str, posicao: int) -> int:
    """Número do parágrafo (linhas em branco não contam) onde fica a posição."""
    return sum(1 for linha in preparar(texto)[:posicao].split("\n")[:-1] if linha.strip()) + 1
