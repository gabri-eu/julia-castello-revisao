"""Testes das funções de texto (normalização, trechos, destaque)."""

from utils.texto import (
    destacar_html,
    dobrar,
    encurtar,
    iguais,
    limpar_termo,
    localizar,
    normalizar,
    primeira_letra,
    texto_de_html,
    trecho_com_termo,
)


def test_normalizar_ignora_acentos_maiusculas_e_espacos():
    assert normalizar("  À   Toa ") == "a toa"
    assert iguais("Exceção", "excecao")
    assert not iguais("fato", "facto")


def test_dobrar_mantem_o_tamanho():
    texto = "Ação, PÃO e maçã — İstanbul ß"
    assert len(dobrar(texto)) == len(texto)


def test_limpar_termo_tira_pontuacao_das_pontas():
    assert limpar_termo("  “exceção”, ") == "exceção"
    assert limpar_termo("(a  fim   de)") == "a fim de"
    assert limpar_termo("etc.") == "etc."  # ponto final fica
    assert limpar_termo("pré-") == "pré-"  # hífen fica


def test_primeira_letra():
    assert primeira_letra("Ônibus") == "o"
    assert primeira_letra("à toa") == "a"
    assert primeira_letra("123") == ""


def test_localizar_prefere_palavra_inteira():
    texto = "O confim do mundo e o fim da linha."
    assert localizar(texto, "fim") == texto.index("fim da")
    assert localizar(texto, "EXCEÇÃO") == -1


def test_encurtar_nao_parte_palavras():
    curto = encurtar("uma frase bastante comprida para cortar", 20)
    assert curto.endswith("…")
    assert len(curto) <= 22
    assert "compri …" not in curto


def test_trecho_com_termo_centraliza_no_termo():
    texto = ("Introdução longa. " * 30) + "Use a fim de para indicar finalidade. " + ("Fim. " * 50)
    trecho = trecho_com_termo(texto, "a fim de", tamanho=120)
    assert "a fim de" in trecho
    assert trecho.startswith("… Use a fim de")
    assert trecho.endswith("…")


def test_destacar_ignora_acento_e_escapa_html():
    html = destacar_html("Uma <exceção> à Excecao", "exceção")
    assert html == "Uma &lt;<mark>exceção</mark>&gt; à <mark>Excecao</mark>"


def test_destacar_expressao_com_quebra_de_espaco():
    assert destacar_html("a  fim\nde", "a fim de") == "<mark>a  fim<br>de</mark>"


def test_texto_de_html_nao_cria_espaco_no_meio_da_palavra():
    assert texto_de_html("<p>ex<i>ce</i>ção</p><p>Fim.</p>") == "exceção Fim."
