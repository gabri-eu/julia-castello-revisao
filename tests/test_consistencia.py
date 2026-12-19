"""Verificador de consistência editorial (ferramentas/consistencia.py)."""

from __future__ import annotations

from ferramentas.consistencia import (
    EntradaGlossario,
    Material,
    carregar_glossario,
    glossario_de_csv,
    glossario_para_csv,
    listar_glossarios,
    salvar_glossario,
    verificar,
)


def _achados(texto: str, categorias=None, glossario=None, *mais: str):
    materiais = [Material("Texto", texto), *(Material(f"Material {i}", t) for i, t in enumerate(mais, 2))]
    return verificar(materiais, categorias, glossario)


def _titulos(achados, categoria=None):
    return [a.titulo for a in achados if categoria is None or a.categoria == categoria]


def _formas(achado):
    return {f.rotulo: f.vezes for f in achado.formas}


# --- Grafia ---------------------------------------------------------------------------------


def test_nome_proprio_com_e_sem_acento():
    achados = _achados("A Petrobras investiu. Depois, a Petrobrás recuou e a Petrobras voltou.", ["grafia"])
    assert _titulos(achados) == ["Petrobras / Petrobrás"]
    assert achados[0].sugestao == "Petrobras"
    assert _formas(achados[0]) == {"Petrobras": 2, "Petrobrás": 1}


def test_palavras_comuns_com_e_sem_acento_nao_contam():
    # "esta" e "está", "publico" e "público" são palavras diferentes.
    assert _achados("Esta casa está pronta. Eu publico o livro para o público.", ["grafia"]) == []


def test_com_e_sem_hifen_e_separado():
    achados = _achados("Mande um e-mail. O email chegou. Seja bem-vindo! Todos foram bem vindo.", ["grafia"])
    assert sorted(_titulos(achados)) == ["bem-vindo / bem vindo", "e-mail / email"]


def test_pronome_obliquo_nao_e_hifen_faltando():
    texto = "Pode-se dizer que ele pode se cansar. O diretor atendeu-o, e depois atendeu o telefone."
    assert _achados(texto, ["grafia"]) == []


def test_materiais_diferentes_sao_comparados():
    achados = _achados("A Fundação Getulio Vargas publicou.", ["grafia"], None, "Segundo a Fundação Getúlio Vargas, sim.")
    assert _titulos(achados) == ["Getulio / Getúlio"]
    assert {o.material for f in achados[0].formas for o in f.ocorrencias} == {0, 1}


# --- Maiúsculas -----------------------------------------------------------------------------


def test_cargo_com_e_sem_maiuscula():
    achados = _achados("Segundo o Presidente da empresa, sim. O presidente do conselho discordou.", ["maiusculas"])
    assert _titulos(achados) == ["Presidente / presidente"]


def test_comeco_de_frase_e_nome_composto_nao_contam():
    texto = (
        "Presidente é o cargo mais alto. O presidente decide.\n"
        "O Estado de São Paulo cresceu. O estado de saúde dele é bom. Elas são felizes.\n"
        "a) Para isso, veja a Lei nº 8.112. A lei vale para todos."
    )
    assert _achados(texto, ["maiusculas"]) == []


# --- Siglas e abreviações --------------------------------------------------------------------


def test_sigla_usada_antes_de_apresentada_e_nome_repetido():
    texto = (
        "A ONU votou ontem. A Organização das Nações Unidas (ONU) aprovou a resolução. "
        "Depois, a Organização das Nações Unidas voltou ao tema."
    )
    titulos = _titulos(_achados(texto, ["siglas"]))
    assert "ONU: usada antes de ser apresentada" in titulos
    assert "ONU: nome por extenso repetido" in titulos


def test_sigla_em_caixa_alta_e_so_inicial():
    texto = "O Instituto Brasileiro do Meio Ambiente e dos Recursos Naturais Renováveis (Ibama) multou. O IBAMA recorreu."
    achados = _achados(texto, ["siglas"])
    assert "Ibama / IBAMA" in _titulos(achados)
    assert "Siglas sem o nome por extenso" not in _titulos(achados)  # IBAMA é a mesma sigla


def test_sigla_sem_apresentacao_e_plural_com_apostrofo():
    achados = _achados("O IBGE divulgou os dados. As ONG's e as ONGs protestaram. O CPF é obrigatório.", ["siglas"])
    sem = next(a for a in achados if a.titulo == "Siglas sem o nome por extenso")
    assert _formas(sem) == {"IBGE": 1}  # CPF e ONG são de uso geral
    plural = next(a for a in achados if a.titulo == "Plural de siglas")
    assert any(f.nao_recomendada for f in plural.formas)


def test_caixa_alta_corrida_nao_vira_sigla():
    assert _achados("Conforme o TÍTULO V DA DEFESA DO ESTADO E DAS INSTITUIÇÕES, cabe ao Congresso.", ["siglas"]) == []


def test_abreviatura_de_numero():
    achados = _achados("Lei nº 8.112 e Decreto n° 9.191.", ["siglas"])
    numero = next(a for a in achados if a.titulo == "Número (nº)")
    assert numero.sugestao == "nº"


# --- Números, datas, unidades ------------------------------------------------------------------


def test_numeros_pequenos_por_extenso_e_em_algarismos():
    achados = _achados("Foram contratados três engenheiros e 5 técnicos. O art. 5 diz isso.", ["numeros"])
    assert _formas(achados[0]) == {"por extenso (três dias)": 1, "em algarismos (3 dias)": 1}


def test_milhares_e_reais():
    achados = _achados("Custou R$ 2.500 e depois R$3000. Foram 10 mil pessoas.", ["numeros"])
    titulos = _titulos(achados)
    assert "Números a partir de mil" in titulos
    reais = next(a for a in achados if a.titulo == "Valores em reais")
    assert reais.sugestao == "R$ 10 (com espaço)"


def test_ano_nao_e_numero_sem_separador():
    assert _achados("Em 2026, foram 1.500 inscritos; em 2025, 1.200.", ["numeros"]) == []


def test_datas_e_horas():
    achados = _achados("Reunião em 19/12/2026, às 14h, e em 5/1/27, às 15:30. Começa em 1 de Março.", ["datas"])
    titulos = _titulos(achados)
    assert {"Datas em algarismos", "Zero à esquerda nas datas", "Horas", "Primeiro dia do mês",
            "Meses com maiúscula"} <= set(titulos)


def test_unidades():
    achados = _achados("A estrada tem 120 km e o trecho novo, 30km. Fez 35 ºC.", ["unidades"])
    km = next(a for a in achados if a.titulo == "Unidade: km")
    assert set(_formas(km)) == {"10 km", "10km (sem espaço)"}
    assert "Unidade: °C" in _titulos(achados)


# --- Termos alternados e glossário -------------------------------------------------------------


def test_termos_alternados():
    achados = _achados("Envie um e-mail. O correio eletrônico é o canal oficial.", ["termos"])
    assert _titulos(achados) == ["E-mail"]


def test_glossario_aponta_variantes_com_plural_e_acentos():
    glossario = [
        EntradaGlossario("colaborador", ("funcionário", "empregado"), "O cliente usa “colaborador”."),
        EntradaGlossario("presidente", ("Presidente",)),
    ]
    texto = (
        "Os funcionários e o colaborador novo chegaram. Presidente é o cargo. "
        "O Presidente falou e o presidente saiu."
    )
    achados = _achados(texto, ["glossario"], glossario)
    colaborador = next(a for a in achados if a.titulo == "colaborador")
    assert _formas(colaborador) == {"funcionários": 1}
    assert colaborador.mensagem.startswith("O cliente usa")
    presidente = next(a for a in achados if a.titulo == "presidente")
    assert _formas(presidente) == {"Presidente": 1}  # o do começo da frase não conta


def test_glossario_tira_o_achado_repetido_de_outra_categoria():
    glossario = [EntradaGlossario("Petrobras", ("Petrobrás",))]
    achados = _achados("A Petrobras investiu. Depois, a Petrobrás recuou.", None, glossario)
    assert _titulos(achados) == ["Petrobras"]
    assert achados[0].categoria == "glossario"


def test_glossario_csv_ida_e_volta():
    entradas = [EntradaGlossario("e-mail", ("email", "E-mail")), EntradaGlossario("colaborador", (), "padrão")]
    assert glossario_de_csv(glossario_para_csv(entradas)) == entradas
    # Planilha do Excel em português: separador ";" e variantes separadas por vírgula.
    assert glossario_de_csv("Use;Em vez de\ncolaborador;funcionário, empregado\n".encode()) == [
        EntradaGlossario("colaborador", ("funcionário", "empregado"))
    ]


def test_glossarios_guardados_na_pasta(tmp_path):
    salvar_glossario("Editora Aurora", [EntradaGlossario("e-mail", ("email",))], tmp_path)
    assert listar_glossarios(tmp_path) == ["Editora Aurora"]
    assert carregar_glossario("Editora Aurora", tmp_path) == [EntradaGlossario("e-mail", ("email",))]


# --- Títulos e legendas -----------------------------------------------------------------------


def test_titulos_e_legendas():
    texto = (
        "Relatório Anual de Atividades\n"
        "1. Introdução\n"
        "O texto começa aqui, como mostra a Figura 2.\n"
        "3. Resultados finais\n"
        "Figura 1 – Mapa da obra.\n"
        "Figura 3: Trecho novo\n"
    )
    titulos = _titulos(_achados(texto, ["titulos"]))
    assert {
        "Maiúsculas nos títulos", "Numeração dos títulos", "Legendas: sinal depois do número",
        "Legendas: ponto final", "Numeração das legendas", "Citadas no texto, sem legenda",
    } <= set(titulos)


def test_texto_limpo_nao_tem_achados():
    texto = (
        "O Instituto Brasileiro de Geografia e Estatística (IBGE) divulgou os dados em 19/12/2026, às 14h. "
        "Segundo o IBGE, a inflação foi de 4,5% e o reajuste, de R$ 1.200. A estrada tem 120 km."
    )
    assert _achados(texto) == []
