"""Dicionários locais (dicionarios/): contrato, busca e importação."""

import pytest

from dicionarios import Dicionario, Verbete, _forma_de_busca, carregar
from dicionarios.importar import converter, limpar


@pytest.fixture(scope="module")
def manual():
    return carregar("senado_manual")


def test_manual_do_senado_segue_o_contrato(manual):
    assert len(manual.verbetes) > 400
    assert {v.categoria for v in manual.verbetes} == {"estilo", "vocabulário"}
    for v in manual.verbetes:
        assert v.titulo and v.conteudo and v.paginas
        assert all(20 < p < 360 for p in v.paginas)
        assert "\u00ad" not in v.conteudo


@pytest.mark.parametrize(
    ("termo", "primeiro"),
    [
        ("a fim de", "A fim de/afim"),
        ("afim", "A fim de/afim"),  # 2ª forma do título
        ("A FIM DE", "A fim de/afim"),
        ("haja vista", "Haja vista"),
        ("vírgula", "Vírgula"),  # título igual antes de "Ponto e vírgula"
        ("virgula", "Vírgula"),  # sem acento
        ("abaixo assinado", "Abaixo-assinado"),  # sem hífen
        ("Antártica", "Antártida/antártica"),
        ("APP", "Área de preservação permanente (APP)"),
    ],
)
def test_busca_poe_o_verbete_certo_em_primeiro(manual, termo, primeiro):
    assert manual.buscar(termo)[0].titulo == primeiro


def test_busca_acha_termo_citado_so_no_texto(manual):
    titulos = [v.titulo for v in manual.buscar("telemedicina")]
    assert titulos == ["À distância/à distância de"]


def test_busca_sem_resultado_e_palavras_vazias(manual):
    assert manual.buscar("xyzqwkjh") == []
    assert manual.buscar("") == []
    # "de" sozinho casaria com o texto de todos os verbetes: só vale no título.
    achados = manual.buscar("de")
    assert achados and all("de" in _forma_de_busca(v.titulo).split() for v in achados)


def test_paginas_e_link_do_pdf():
    v = Verbete("X", "estilo", "texto", (46, 47, 48))
    d = Dicionario("Obra", "", "", "https://ex.org/a.pdf", (v,))
    assert v.paginas_texto == "46-48"
    assert d.url_da_pagina(v) == "https://ex.org/a.pdf#page=46"


def test_limpeza_da_extracao():
    assert limpar("obriga- tório") == "obrigatório"
    assert limpar("sexta- -feira e ex-secretária- -adjunta") == "sexta-feira e ex-secretária-adjunta"
    assert limpar("SEGUN- DA-FEIRA") == "SEGUNDA-FEIRA"
    assert limpar("(Sars- CoV-2)") == "(Sars-CoV-2)"
    assert limpar("defendem \u00adáreas •\tem palavras") == "defendem áreas • em palavras"
    assert limpar("X - Twitter") == "X - Twitter"


def test_converter_junta_titulo_partido_e_ajusta_paginas():
    extracao = {
        "estilo": {
            "Siglas sem explicação do": {"conteudo": "", "paginas": [319]},
            "Vírgula": {"conteudo": "Use vírgula.", "paginas": [339, 340]},
        },
        "vocabulário": {
            "significado": {"conteudo": "Petrobras, Funai.", "paginas": [319]},
            "ePub": {"conteudo": "Formato.", "paginas": [149]},
        },
    }
    verbetes = converter(extracao, ajuste_paginas=-2)
    assert [(v["titulo"], v["categoria"], v["paginas"]) for v in verbetes] == [
        ("ePub", "vocabulário", [147]),
        ("Siglas sem explicação do significado", "estilo", [317]),
        ("Vírgula", "estilo", [337, 338]),
    ]
