"""Testes dos deslizes de escrita (verificados na aba Consistência), do Contador e da leitura de arquivos (sem internet)."""

from __future__ import annotations

import io
import zipfile
from datetime import date

import pytest

from ferramentas.arquivos import ArquivoInvalido, texto_de_arquivo
from ferramentas.contador import contar, duracao, linhas, mais_frequentes, numero_br, sms
from ferramentas.pente_fino import contexto, corrigir, numero_do_paragrafo, revisar


def trocas(texto: str, categorias=None) -> dict[str, str | None]:
    """{trecho achado: sugestão} — atalho para os testes."""
    return {texto[a.inicio:a.fim]: a.sugestao for a in revisar(texto, categorias)}


# --- Deslizes de escrita: o que deve ser apontado ---------------------------------------------------


@pytest.mark.parametrize(
    "texto, trecho, sugestao",
    [
        ("Foi uma excessão.", "excessão", "exceção"),
        ("Excessões existem.", "Excessões", "Exceções"),
        ("Concerteza vou.", "Concerteza", "Com certeza"),
        ("Vale à partir de hoje.", "à partir", "a partir"),
        ("Ele interviu na briga.", "interviu", "interveio"),
        ("Fazem dez anos que saí.", "Fazem", "Faz"),
        ("Já fazem dois meses.", "fazem", "faz"),
        ("A idéia é boa.", "idéia", "ideia"),
        ("Um herói heróico.", "heróico", "heroico"),
        ("Eles lêem muito.", "lêem", "leem"),
        ("O vôo atrasou.", "vôo", "voo"),
        ("É tranqüilo.", "tranqüilo", "tranquilo"),
        ("Ele pára o carro.", "pára", "para"),
        ("A auto-estima subiu.", "auto-estima", "autoestima"),
        ("Creme anti-rugas.", "anti-rugas", "antirrugas"),
        ("O co-autor chegou.", "co-autor", "coautor"),
        ("Um antiinflamatório.", "antiinflamatório", "anti-inflamatório"),
        ("Esquentei no microondas.", "microondas", "micro-ondas"),
        ("No dia-a-dia é assim.", "dia-a-dia", "dia a dia"),
        ("Foi há dois anos atrás.", "há dois anos atrás", "há dois anos"),
        ("Ganhe um brinde grátis.", "brinde grátis", "brinde"),
        ("Vamos subir para cima.", "subir para cima", "subir"),
        ("Foi de de propósito.", "de de", "de"),
        ("Custa R$10 hoje.", "R$", "R$ "),
        ("Desconto de 30 %.", " ", ""),
        ("Pesa 2kg só.", "kg", " kg"),
        ("Fim.Começo novo.", ".", ". "),
        ("Ele saiu. depois voltou.", "d", "D"),
        ("Será?. Sim.", "?.", "?"),
    ],
)
def test_aponta(texto, trecho, sugestao):
    assert trocas(texto).get(trecho) == sugestao


def test_espaco_duplo_e_antes_da_virgula():
    achados = trocas("Uma  frase , aqui.", ["espacos"])
    assert achados == {"  ": " ", " ": ""}


def test_aspas_retas_viram_curvas_na_direcao_certa():
    assert corrigir('Ele disse "sim" e d\'água.', revisar('Ele disse "sim" e d\'água.')) == "Ele disse “sim” e d’água."


def test_travessao():
    assert corrigir("- Vamos? - perguntou ela.", revisar("- Vamos? - perguntou ela.", ["aspas_tracos"])) == (
        "— Vamos? — perguntou ela."
    )


def test_parentese_e_aspas_sem_par():
    mensagens = [a.mensagem for a in revisar("Vagas limitadas (até sexta. Ele disse “sim.", ["pares"])]
    assert any("aberto e não fechado" in m for m in mensagens)
    assert any("Aspas abertas" in m for m in mensagens)


@pytest.mark.parametrize(
    "texto, trecho_da_mensagem",
    [
        ("Ele disse (sem pensar que era tarde.", "Parêntese aberto"),
        ("Ele disse sem pensar) que era tarde.", "Parêntese fechando"),
        ("Ela falou vamos embora” e saiu.", "Aspas fechando"),
        ('Ela falou "vamos embora e saiu.', "ímpar de aspas retas"),
        ("Ela falou ‘vamos embora e saiu.", "Aspas simples abertas"),
        ("Ela falou «vamos embora e saiu.", "Aspas « abertas"),
        ("Veja [o anexo e responda.", "Colchete aberto"),
        ("Ela (falou “vamos) embora” e saiu.", "feche as aspas abertas"),
    ],
)
def test_sinal_sem_par_e_apontado(texto, trecho_da_mensagem):
    mensagens = [a.mensagem for a in revisar(texto, ["pares"])]
    assert len(mensagens) == 1 and trecho_da_mensagem in mensagens[0]


@pytest.mark.parametrize(
    "texto",
    [
        "Texto (com “aspas” dentro) e [colchete (aninhado)] certo.",
        "Copo d’água e pingo d’ouro. Ela disse ‘oi’ e saiu.",
        "Itens: a) um; b) dois; 1) três. Legal :) e triste :-(",
        # Citação de vários parágrafos: cada um abre aspas e só o último fecha.
        "“Primeiro parágrafo da fala.\n\n“Segundo parágrafo da mesma fala.”",
    ],
)
def test_sinais_com_par_nao_sao_apontados(texto):
    assert revisar(texto, ["pares"]) == []


def test_nome_proprio_so_recebe_aviso():
    achados = revisar("Visitei a Coréia com a Andréia.", ["acordo"])
    assert [a.sugestao for a in achados] == [None, None]  # podem ser nomes de pessoa
    assert achados[0].conferir == "coreia"


# --- Deslizes de escrita: o que NÃO pode ser apontado -------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "Os papéis e os anéis do herói; ele dói e constrói.",  # oxítonas mantêm o acento
        "O destróier atracou.",  # paroxítona terminada em r mantém o acento
        "O anti-inflamatório, o micro-ondas, o anti-higiênico e o anti-Trump.",
        "A minissaia, a autoestrada, o antivírus e a contraindicação.",
        "Como se se tratasse de um teste.",
        "O Sr. Silva chegou. Ele usa p. ex. abreviaturas, etc. e segue.",
        "Valores: 3,5 e 1.000; às 10:30; site.com.br e www.exemplo.com.",
        "Itens: a) um; b) dois. Que bom :)",
        "Telefone 3333-4444, CEP 01310-100, páginas 10-20.",
        "Ela tem um quiz. Eles fazem dez anos de casados amanhã.",
        "O Müller e o Bündchen chegaram.",
        "É cor-de-rosa, mas o fim de semana foi a fim de descansar.",
    ],
)
def test_nao_aponta(texto):
    assert revisar(texto) == []


def test_categorias_desligadas_nao_aparecem():
    texto = "A idéia  é boa."
    assert {a.categoria for a in revisar(texto, ["espacos"])} == {"espacos"}


def test_corrigir_aplica_tudo_e_mantem_avisos():
    texto = "A idéia  de de hoje (sem fechar."
    assert corrigir(texto, revisar(texto)) == "A ideia de hoje (sem fechar."


def test_contexto_e_paragrafo():
    texto = "Primeiro parágrafo.\n\nSegundo com excessão no meio de uma frase bem longa aqui."
    achado = next(a for a in revisar(texto) if a.sugestao == "exceção")
    antes, trecho, depois = contexto(texto, achado, largura=12)
    assert trecho == "excessão" and not antes.startswith("…S")  # não corta palavra
    assert numero_do_paragrafo(texto, achado.inicio) == 2  # linha em branco não conta


# --- Contador --------------------------------------------------------------------------------


def test_contagens_como_no_word():
    c = contar("Olá, mundo! Tudo bem?\nCompre já: 50% de desconto 🎉👍🏽\n\nTítulo sem ponto")
    assert (c.caracteres, c.palavras, c.frases, c.paragrafos) == (66, 12, 4, 3)
    assert c.sem_espacos == 56


def test_laudas_e_tempo():
    c = contar(("palavra " * 200).strip())
    assert c.caracteres == 1599
    assert round(c.laudas(1250), 2) == 1.28
    assert c.leitura_s == 60 and c.fala_s == 80
    assert duracao(80) == "1 min 20 s" and duracao(40) == "40 s" and duracao(120) == "2 min"


def test_numero_br():
    assert numero_br(1234567) == "1.234.567"
    assert numero_br(3.14159, 2) == "3,14"


def test_sms_com_e_sem_acentos():
    assert sms("Promocao hoje").limite == 160
    com_acento = sms("Promoção hoje")
    assert com_acento.limite == 70 and com_acento.fora_do_gsm == ("ç", "ã")
    assert sms("a" * 161).mensagens == 2  # 153 por parte quando divide
    assert sms("Use {cupom}").caracteres == 13  # chaves valem 2
    assert sms("").mensagens == 0


def test_linhas_e_repeticoes():
    assert linhas("Um\n\n  Dois  ") == [(1, "Um", 2), (3, "Dois", 4)]
    assert mais_frequentes("Promoção! A promoção da loja. Loja aberta, promoção boa.") == [
        ("promoção", 3),
        ("loja", 2),
    ]


# --- Arquivos --------------------------------------------------------------------------------


def _docx(corpo: str) -> bytes:
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{corpo}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as pacote:
        pacote.writestr("word/document.xml", xml)
    return buffer.getvalue()


def test_docx_com_controle_de_alteracoes():
    corpo = (
        "<w:p><w:r><w:t>Primeiro </w:t></w:r><w:r><w:t>parágrafo.</w:t></w:r></w:p>"
        "<w:p><w:del><w:r><w:delText>apagado </w:delText></w:r></w:del>"
        "<w:ins><w:r><w:t>inserido</w:t></w:r></w:ins><w:r><w:tab/><w:t>fim</w:t></w:r></w:p>"
    )
    assert texto_de_arquivo("Texto.DOCX", _docx(corpo)) == "Primeiro parágrafo.\ninserido\tfim"


def test_txt_em_utf8_e_windows():
    assert texto_de_arquivo("a.txt", "exceção".encode("utf-8")) == "exceção"
    assert texto_de_arquivo("a.txt", "exceção".encode("cp1252")) == "exceção"


def test_arquivo_invalido():
    with pytest.raises(ArquivoInvalido):
        texto_de_arquivo("a.docx", b"isto nao e zip")
    with pytest.raises(ArquivoInvalido):
        texto_de_arquivo("a.pdf", b"%PDF")


# --- Referências (botão "Citar" da busca) -------------------------------------------------------


def test_referencia_abnt():
    from fontes import FONTES_POR_ID, Item

    dia = date(2026, 12, 18)
    ref = FONTES_POR_ID["priberam"].referencia(
        Item("exceção", url="https://dicionario.priberam.org/pt-br/exce%C3%A7%C3%A3o"), dia
    )
    assert ref == (
        "EXCEÇÃO. In: DICIONÁRIO Priberam da Língua Portuguesa. "
        "Disponível em: https://dicionario.priberam.org/pt-br/exceção. Acesso em: 18 dez. 2026."
    )
    post = Item("A fim de", url="https://blogs.correiobraziliense.com.br/dad/x/", data=date(2019, 5, 3))
    assert FONTES_POR_ID["dad"].referencia(post, dia).startswith(
        "SQUARISI, Dad. A fim de. Blog da Dad, Correio Braziliense, 3 maio 2019."
    )
