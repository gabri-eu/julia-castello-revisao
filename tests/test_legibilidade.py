"""Analisador de legibilidade (ferramentas/legibilidade.py)."""

from __future__ import annotations

import pytest

from ferramentas.legibilidade import PERFIS, analisar, avaliar, dividir_frases, faixa_flesch, silabas


@pytest.mark.parametrize(
    "palavra, esperado",
    [
        ("ideia", 3), ("quando", 2), ("água", 2), ("história", 4), ("coração", 3), ("mães", 1),
        ("saída", 3), ("Uruguai", 3), ("guerra", 2), ("cooperar", 4), ("bem-vindo", 3), ("país", 2),
    ],
)
def test_silabas(palavra, esperado):
    assert silabas(palavra) == esperado


def test_frases_respeitam_abreviaturas_e_reticencias():
    texto = "O Sr. Silva chegou às 10h. Ele disse... e saiu! Depois, o art. 5º foi citado pelo J. R. Souza."
    frases = [texto[i:f] for i, f in dividir_frases(texto, 0, len(texto))]
    assert frases == [
        "O Sr. Silva chegou às 10h.",
        "Ele disse... e saiu!",
        "Depois, o art. 5º foi citado pelo J. R. Souza.",
    ]


def test_titulos_ficam_fora_das_medias():
    a = analisar("1. Introdução\nO gato subiu no muro. Ele olhou os pássaros.")
    assert a.titulos == 1
    assert len(a.frases) == 2
    assert a.palavras_por_frase == 4.5


def test_flesch_texto_infantil_e_texto_oficial():
    infantil = analisar(
        "O gato da Lia se chama Bolinha. Ele é branco e tem uma mancha preta no rabo. "
        "Todo dia, Bolinha sobe no muro e olha os passarinhos."
    )
    oficial = analisar(
        "Comunicamos que, em virtude da necessidade de otimização dos processos administrativos, "
        "a implementação do sistema de gerenciamento eletrônico de documentos será realizada "
        "progressivamente pelas unidades organizacionais responsáveis."
    )
    assert infantil.flesch > 75
    assert faixa_flesch(infantil.flesch)[0] == "Muito fácil"
    assert oficial.flesch < 25
    assert faixa_flesch(oficial.flesch)[0] == "Muito difícil"


def test_voz_passiva():
    a = analisar("O projeto foi aprovado pelo conselho. O conselho aprovou o orçamento. Ele é rápido. Ela foi eleita.")
    passivas = [a.texto[i:f] for frase in a.frases for i, f in frase.passivas]
    assert passivas == ["foi aprovado", "foi eleita"]  # "é rápido" não é particípio


def test_oracoes_encadeadas_e_jargao():
    a = analisar(
        "O conselho, que se reuniu ontem, decidiu que o projeto, embora caro, segue, porque os alunos "
        "que moram onde não há escola precisam dele. Outrossim, o feedback foi bom.",
        termos_tecnicos=("conselho",),
    )
    assert len(a.frases[0].conectivos) >= 5
    termos = {j.termo for j in a.jargao}
    assert {"outrossim", "feedback", "conselho"} <= termos


def test_avaliacao_muda_com_o_publico():
    texto = (
        "Comunicamos a todos os colaboradores que, em virtude da necessidade de otimização dos processos "
        "internos, foi decidido pela diretoria que o novo sistema de gestão, o qual será disponibilizado "
        "a partir do próximo mês, deverá ser utilizado por todas as áreas."
    )
    a = analisar(texto)
    infantil = [i for i in avaliar(a, PERFIS["infantil"]) if i.dentro is False]
    tecnico = [i for i in avaliar(a, PERFIS["tecnico"]) if i.dentro is False]
    assert len(infantil) > len(tecnico)
    assert all(i.dentro is None for i in avaliar(a, PERFIS["tecnico"]) if i.nome == "Jargão e termos técnicos")


def test_texto_vazio():
    a = analisar("")
    assert a.frases == []
    assert a.flesch == 0.0
