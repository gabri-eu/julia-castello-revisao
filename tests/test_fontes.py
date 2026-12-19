"""Testes das fontes com respostas salvas (sem internet)."""

from __future__ import annotations

import json
from datetime import date

import pytest
import requests

from fontes import FONTES, FONTES_POR_ID
from fontes.dad import Dad
from fontes.mw import MerriamWebster
from fontes.priberam import Priberam


class RespostaFalsa:
    """Imita uma resposta do `requests` (só o que as fontes usam)."""

    def __init__(self, conteudo: bytes, status: int = 200, headers: dict | None = None):
        self.content = conteudo
        self.text = conteudo.decode("utf-8")
        self.status_code = status
        self.headers = headers or {}


# --- Contrato comum: Nível 1 ------------------------------------------------------------


@pytest.mark.parametrize("fonte", FONTES, ids=lambda f: f.id)
def test_toda_fonte_tem_link_de_busca(fonte):
    url = fonte.url_busca("exceção")
    assert url.startswith("https://")
    assert fonte.nome and fonte.tipo and fonte.descricao


@pytest.mark.parametrize("fonte", FONTES, ids=lambda f: f.id)
def test_link_leva_o_termo_codificado(fonte):
    if not fonte.link_leva_termo or fonte.id == "estadao":
        pytest.skip("esta fonte não recebe o termo pelo link")
    url = fonte.url_busca("a fim de")
    assert "a%20fim%20de" in url
    assert " " not in url


def test_ids_sao_unicos():
    assert len(FONTES_POR_ID) == len(FONTES)


# --- Fallback: internet falhou -> link (Nível 1) com aviso --------------------------------


@pytest.mark.parametrize("fonte_id", ["priberam", "dad"])
def test_sem_internet_mostra_link_e_aviso(monkeypatch, fonte_id):
    def falha(*args, **kwargs):
        raise requests.ConnectionError("sem rede")

    monkeypatch.setattr(requests.Session, "get", falha)
    resultado = FONTES_POR_ID[fonte_id].buscar("exceção")
    assert resultado.status == "erro"
    assert "conectar" in resultado.mensagem
    assert resultado.url_busca.startswith("https://")


def test_tempo_esgotado_vira_aviso(monkeypatch):
    def demora(*args, **kwargs):
        raise requests.Timeout("lento")

    monkeypatch.setattr(requests.Session, "get", demora)
    resultado = Priberam().buscar("exceção")
    assert resultado.status == "erro"
    assert "demorou" in resultado.mensagem


def test_site_bloqueando_vira_aviso(monkeypatch):
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: RespostaFalsa(b"", status=403))
    resultado = Dad().buscar("crase")
    assert resultado.status == "erro"
    assert "recusou" in resultado.mensagem


def test_layout_mudou_vira_aviso_sem_quebrar(monkeypatch):
    pagina_estranha = b"<html><body><p>Site novo</p></body></html>"
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: RespostaFalsa(pagina_estranha))
    resultado = Priberam().buscar("exceção")
    assert resultado.status == "erro"
    assert "mudado" in resultado.mensagem


# --- Priberam ----------------------------------------------------------------------------


def test_priberam_verbete(fixture):
    r = Priberam().interpretar(fixture("priberam_excecao.html"), "exceção")
    assert r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "exceção"
    assert item.detalhe == "substantivo feminino"
    assert item.trecho.startswith("1. Ato de excetuar.")
    assert "Desvio da regra geral" in item.trecho
    # Texto da norma de Portugal não aparece.
    assert "nome feminino" not in item.trecho
    assert "excepção" not in item.trecho


def test_priberam_homonimos_e_limite_de_itens(fixture):
    r = Priberam().interpretar(fixture("priberam_manga.html"), "manga")
    assert [i.titulo for i in r.itens] == ["manga (1)", "manga (2)", "manga (3)"]
    assert "Há mais 2 verbetes" in r.mensagem


def test_priberam_locucao_vem_primeiro(fixture):
    r = Priberam().interpretar(fixture("priberam_a_fim_de.html"), "a fim de")
    primeiro = r.itens[0]
    assert primeiro.titulo == "a fim de"
    assert "locução" in primeiro.detalhe
    assert "intenção" in primeiro.trecho
    # Os três sentidos da locução, inclusive o do Brasil.
    assert len(primeiro.trecho.split("\n")) == 3
    assert r.itens[1].titulo == "fim"


def test_priberam_verbete_exato_antes_da_locucao(fixture):
    r = Priberam().interpretar(fixture("priberam_a_toa.html"), "à toa")
    assert [i.detalhe.split(",")[0] for i in r.itens][:2] == [
        "adjetivo de dois gêneros e de dois números",
        "locução",
    ]
    # Nota do próprio Priberam sobre a grafia anterior ao Acordo.
    assert "à-toa" in r.itens[0].trecho
    # O 2º sentido da locução não vira acepção de "toa".
    toa = r.itens[2]
    assert toa.titulo == "toa"
    assert "Sem reflexão" not in toa.trecho


def test_priberam_variante_brasileira(fixture):
    r = Priberam().interpretar(fixture("priberam_facto.html"), "facto")
    assert r.itens[0].titulo == "fato"
    assert "Grafia em Portugal: facto." in r.itens[0].trecho


def test_priberam_sem_resultado_com_sugestoes(fixture):
    r = Priberam().interpretar(fixture("priberam_excecao_sem_acento.html"), "excecao")
    assert r.status == "sem_resultado"
    assert r.sugestoes[0] == "exceção"


def test_priberam_sem_resultado_sem_sugestoes(fixture):
    r = Priberam().interpretar(fixture("priberam_inexistente.html"), "xyzqwkjh")
    assert r.status == "sem_resultado"
    assert r.sugestoes == ()


def test_priberam_corrige_acento_automaticamente(monkeypatch, fixture):
    """Digitou 'excecao': o app segue a sugestão 'exceção' e avisa."""
    paginas = {
        "excecao": RespostaFalsa(fixture("priberam_excecao_sem_acento.html"), status=404),
        "exce%C3%A7%C3%A3o": RespostaFalsa(fixture("priberam_excecao.html")),
    }
    monkeypatch.setattr(
        requests.Session, "get", lambda self, url, **k: paginas[url.rsplit("/", 1)[1]]
    )
    r = Priberam().buscar("excecao")
    assert r.status == "ok"
    assert r.termo == "excecao"
    assert r.termo_exibido == "exceção"
    assert r.url_busca.endswith("/exce%C3%A7%C3%A3o")
    assert r.itens[0].titulo == "exceção"


# --- Merriam-Webster -----------------------------------------------------------------------


def test_mw_sem_chave_mostra_so_o_link(monkeypatch):
    monkeypatch.delenv("MW_API_KEY", raising=False)
    monkeypatch.setattr("fontes.mw.obter_segredo", lambda nome: "")
    r = MerriamWebster().buscar("abide")
    assert r.status == "so_link"
    assert "chave" in r.mensagem
    assert r.url_busca == "https://www.merriam-webster.com/dictionary/abide"


def test_mw_verbete(fixture):
    r = MerriamWebster().interpretar(fixture("mw_abide.json").decode(), "abide")
    assert r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "abide"
    assert item.detalhe == "verbo"
    assert item.trecho.split("\n") == [
        "1. to bear patiently : tolerate",
        "2. to endure without yielding : withstand",
        "3. to wait for : await",
    ]


def test_mw_homonimos_exatos_primeiro_e_sem_definicao_ignorado(fixture):
    r = MerriamWebster().interpretar(fixture("mw_test.json").decode(), "test")
    titulos = [i.titulo for i in r.itens]
    assert titulos == ["test (1)", "test (2)", "test-drive"]
    assert r.itens[0].detalhe == "substantivo"
    assert r.itens[1].detalhe == "verbo"


def test_mw_tira_separador_de_silabas(fixture):
    r = MerriamWebster().interpretar(fixture("mw_test.json").decode(), "contest")
    assert r.itens[0].titulo == "contest"


def test_mw_sugestoes(fixture):
    r = MerriamWebster().interpretar(fixture("mw_sugestoes.json").decode(), "abidee")
    assert r.status == "sem_resultado"
    assert r.sugestoes[:2] == ("abode", "abides")


def test_mw_vazio(fixture):
    r = MerriamWebster().interpretar(fixture("mw_vazio.json").decode(), "qwzx")
    assert r.status == "sem_resultado"


def test_mw_chave_invalida_vira_aviso(monkeypatch, fixture):
    monkeypatch.setattr("fontes.mw.obter_segredo", lambda nome: "chave-errada")
    monkeypatch.setattr(
        requests.Session, "get", lambda *a, **k: RespostaFalsa(fixture("mw_chave_invalida.txt"))
    )
    r = MerriamWebster().buscar("abide")
    assert r.status == "erro"
    assert "MW_API_KEY" in r.mensagem


def test_mw_usa_a_chave_na_consulta(monkeypatch, fixture):
    chamadas = []

    def get(self, url, params=None, **kwargs):
        chamadas.append((url, params))
        return RespostaFalsa(fixture("mw_abide.json"))

    monkeypatch.setattr("fontes.mw.obter_segredo", lambda nome: "minha-chave")
    monkeypatch.setattr(requests.Session, "get", get)
    r = MerriamWebster().buscar("abide")
    assert r.status == "ok"
    url, params = chamadas[0]
    assert url.endswith("/collegiate/json/abide")
    assert params == {"key": "minha-chave"}


# --- Blog da Dad -------------------------------------------------------------------------------


def test_dad_posts_com_trecho_e_data(fixture):
    r = Dad().interpretar(fixture("dad_a_fim_de.json").decode(), "a fim de", total=752)
    assert r.status == "ok"
    assert len(r.itens) == 3
    primeiro = r.itens[0]
    assert primeiro.titulo == "A fim, a fim de, afim: quando usar"
    assert primeiro.url.startswith("https://blogs.correiobraziliense.com.br/dad/")
    assert primeiro.data == date(2019, 11, 25)
    assert primeiro.detalhe == "post de 25/11/2019"
    assert "a fim de" in primeiro.trecho.lower()
    assert "<" not in primeiro.trecho  # sem HTML no trecho
    assert "752 posts" in r.mensagem


def test_dad_trecho_curto(fixture):
    r = Dad().interpretar(fixture("dad_a_fim_de.json").decode(), "a fim de")
    assert all(len(i.trecho) <= 340 for i in r.itens)


def test_dad_sem_resultado(fixture):
    r = Dad().interpretar(fixture("dad_inexistente.json").decode(), "xyzqwkjh")
    assert r.status == "sem_resultado"


def test_dad_pede_ordem_de_relevancia(monkeypatch, fixture):
    chamadas = []

    def get(self, url, params=None, **kwargs):
        chamadas.append(params)
        return RespostaFalsa(fixture("dad_a_fim_de.json"), headers={"X-WP-Total": "752"})

    monkeypatch.setattr(requests.Session, "get", get)
    r = Dad().buscar("a fim de")
    assert r.status == "ok"
    assert chamadas[0]["orderby"] == "relevance"
    assert chamadas[0]["search"] == "a fim de"
    assert "752" in r.mensagem


def test_dad_resposta_estranha_vira_aviso(monkeypatch):
    erro_wp = json.dumps({"code": "rest_invalid_param"}).encode()
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: RespostaFalsa(erro_wp))
    r = Dad().buscar("crase")
    assert r.status == "erro"


# --- Michaelis -----------------------------------------------------------------------------

from fontes.estadao import BASE as BASE_ESTADAO  # noqa: E402
from fontes.estadao import Estadao  # noqa: E402
from fontes.michaelis import Michaelis  # noqa: E402
from fontes.senado import Senado  # noqa: E402


def test_michaelis_verbete(fixture):
    r = Michaelis().interpretar(fixture("michaelis_excecao.html"), "exceção")
    assert r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "exceção"
    assert item.detalhe == "substantivo feminino"
    linhas = item.trecho.split("\n")
    assert linhas[0] == "1. Ato ou efeito de excetuar."
    assert linhas[2] == "3. O que se exclui das regras."  # citação literária removida
    assert "[fig]" in linhas[3]
    assert linhas[-1].startswith("Etimologia: lat")


def test_michaelis_avisa_grafia_com_acento(fixture):
    r = Michaelis().interpretar(fixture("michaelis_excecao_sem_acento.html"), "excecao")
    assert r.termo_exibido == "exceção"


def test_michaelis_homonimo(fixture):
    r = Michaelis().interpretar(fixture("michaelis_manga.html"), "manga")
    assert r.itens[0].titulo == "manga (1)"
    assert "outros verbetes" in r.mensagem


def test_michaelis_sugestoes(fixture):
    r = Michaelis().interpretar(fixture("michaelis_a_fim_de.html"), "a fim de")
    assert r.status == "sem_resultado"
    assert r.sugestoes == ("afaimado", "afamado", "afumado")


def test_michaelis_inexistente(fixture):
    r = Michaelis().interpretar(fixture("michaelis_inexistente.html"), "xyzqwkjh")
    assert r.status == "sem_resultado"
    assert r.sugestoes == ()


def test_michaelis_expressao_no_verbete_principal(fixture):
    r = Michaelis().interpretar_expressao(fixture("michaelis_fim.html"), "a fim de")
    assert r is not None and r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "A fim de"
    assert item.trecho == "com intenção de."
    assert item.detalhe == "expressão, no verbete fim"
    assert r.url_busca.endswith("palavra=fim")


def test_michaelis_busca_expressao_pela_palavra_principal(monkeypatch, fixture):
    paginas = {
        "a%20fim%20de": RespostaFalsa(fixture("michaelis_a_fim_de.html")),
        "fim": RespostaFalsa(fixture("michaelis_fim.html")),
    }
    pedidas = []

    def get(self, url, **kwargs):
        palavra = url.rsplit("palavra=", 1)[1]
        pedidas.append(palavra)
        return paginas[palavra]

    monkeypatch.setattr(requests.Session, "get", get)
    r = Michaelis().buscar("a fim de")
    assert r.status == "ok"
    assert r.itens[0].titulo == "A fim de"
    assert pedidas == ["a%20fim%20de", "fim"]  # não procura "a" nem "de"


# --- Manual do Senado -------------------------------------------------------------------------


def test_senado_busca_pula_pdfs_e_prioriza_titulo(fixture):
    links, so_pdf = Senado().ler_busca(fixture("senado_busca_a_fim_de.html"), "a fim de")
    assert links[0][0] == "A fim de/afim"
    assert all(".pdf" not in url for _, url in links)
    assert so_pdf is False


def test_senado_busca_sem_resultado(fixture):
    links, so_pdf = Senado().ler_busca(fixture("senado_busca_inexistente.html"), "xyzqwkjh")
    assert links == [] and so_pdf is False


def test_senado_verbete(fixture):
    url = "https://www12.senado.leg.br/manualdecomunicacao/estilos/a-fim-de-afim"
    item = Senado().ler_verbete(fixture("senado_verbete_a_fim_de.html"), "a fim de", url)
    assert item.titulo == "A fim de/afim"
    assert item.detalhe == "Estilo"  # deduzido do endereço
    assert "a fim de" in item.trecho.lower()


def test_senado_verbete_com_categoria(fixture):
    url = "https://www12.senado.leg.br/manualdecomunicacao/guia-juridico/excecao-da-verdade"
    item = Senado().ler_verbete(fixture("senado_verbete_excecao_da_verdade.html"), "exceção", url)
    assert item.titulo == "Exceção da verdade"
    assert item.detalhe == "Jurídico"
    assert item.trecho.startswith("Meio de defesa do réu")


def test_senado_usa_o_manual_local_sem_internet(monkeypatch):
    def get(self, url, **kwargs):
        raise AssertionError(f"não devia acessar a internet: {url}")

    monkeypatch.setattr(requests.Session, "get", get)
    r = Senado().buscar("a fim de")
    assert r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "A fim de/afim"
    assert item.detalhe == "Redação e estilo · p. 46"
    assert item.url.endswith("manual_comunicacao.pdf#page=46")
    assert item.trecho.startswith("A locução a fim de equivale a para")
    assert "O manual cita o termo em mais" in r.mensagem


def test_senado_referencia_com_pagina():
    from datetime import date

    item = Senado().buscar("haja vista").itens[0]
    ref = Senado().referencia(item, date(2026, 12, 19))
    assert ref == (
        "HAJA VISTA. In: BRASIL. Senado Federal. Secretaria de Comunicação Social. "
        "Manual de comunicação. Brasília, DF: Senado Federal, 2023. p. 179. "
        "Disponível em: https://www12.senado.leg.br/manualdecomunicacao/manual_comunicacao.pdf. "
        "Acesso em: 19 dez. 2026."
    )


def test_senado_recorre_ao_site_quando_o_manual_nao_tem(monkeypatch, fixture):
    from dicionarios import Dicionario

    vazio = Dicionario("", "", "", "", ())
    monkeypatch.setattr("fontes.manuais.carregar", lambda nome: vazio)

    def get(self, url, **kwargs):
        if "@@search" in url:
            return RespostaFalsa(fixture("senado_busca_a_fim_de.html"))
        if url.endswith("a-fim-de-afim"):
            return RespostaFalsa(fixture("senado_verbete_a_fim_de.html"))
        raise AssertionError(f"endereço inesperado: {url}")

    monkeypatch.setattr(requests.Session, "get", get)
    r = Senado().buscar("a fim de")
    assert r.status == "ok"
    assert [i.titulo for i in r.itens] == ["A fim de/afim"]


# --- Manuais da Câmara e da Presidência (locais) ---------------------------------------


def test_camara_usa_o_manual_local_com_pagina_impressa(monkeypatch):
    from fontes.manuais import Camara

    def get(self, url, **kwargs):
        raise AssertionError(f"não devia acessar a internet: {url}")

    monkeypatch.setattr(requests.Session, "get", get)
    r = Camara().buscar("impessoalidade")
    assert r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "Impessoalidade"
    assert item.detalhe == "Linguagem oficial · p. 9-10"
    # O PDF da Câmara pula as páginas em branco: a página 9 impressa é a 8 do arquivo.
    assert item.url.endswith("/content#page=8")


def test_presidencia_paronimos_viram_verbetes_proprios():
    from fontes.manuais import Presidencia

    item = Presidencia().buscar("mandato").itens[0]
    assert item.titulo == "Mandado/Mandato"
    assert item.detalhe == "Vocabulário · p. 92"
    assert item.url.endswith("manual-de-redacao.pdf#page=92")


def test_presidencia_referencia_abnt():
    from datetime import date

    from fontes.manuais import Presidencia

    fonte = Presidencia()
    ref = fonte.referencia(fonte.buscar("vultoso").itens[0], date(2026, 12, 19))
    assert ref.startswith(
        "VULTOSO/VULTUOSO (P. US.). In: BRASIL. Presidência da República. Manual de redação da "
        "Presidência da República. 3. ed., rev., atual. e ampl. Brasília, DF: "
        "Presidência da República, 2018. p. 94. Disponível em: "
    )
    assert ref.endswith("Acesso em: 19 dez. 2026.")


def test_manual_sem_o_termo():
    from fontes.manuais import Camara

    r = Camara().buscar("xyzqwkjh")
    assert r.status == "sem_resultado"
    assert r.mensagem == "O manual não trata deste termo."


# --- Manual do Estadão ------------------------------------------------------------------------


def _paginas_estadao(fixture, *secoes):
    arquivos = {
        "duvidas": ("esclareca/e", "estadao_esclareca_e.html"),
        "certo": ("certo/e", "estadao_certo_e.html"),
        "erros": ("erro", "estadao_erro.html"),
        "graves": ("graves", "estadao_graves.html"),
        "crase": ("crase", "estadao_crase.html"),
    }
    return {s: (BASE_ESTADAO + arquivos[s][0], fixture(arquivos[s][1])) for s in secoes}


def test_estadao_duvida_exata(fixture):
    r = Estadao().interpretar(_paginas_estadao(fixture, "duvidas", "certo", "erros", "graves"), "eis que")
    item = r.itens[0]
    assert item.titulo == "Eis que"
    assert item.detalhe == "Dúvidas · letra E"
    assert "surpresa ou imprevisto" in item.trecho


def test_estadao_forma_desaconselhada(fixture):
    r = Estadao().interpretar(_paginas_estadao(fixture, "duvidas"), "elencar")
    assert r.itens[0].titulo == '"Elencar"'
    assert "Palavra inexistente" in r.itens[0].trecho


def test_estadao_grafia_estrangeira(fixture):
    r = Estadao().interpretar(_paginas_estadao(fixture, "duvidas", "certo"), "ecstasy")
    assert r.itens[0].titulo == "ecstasy (droga)"
    assert "estrangeira" in r.itens[0].trecho


def test_estadao_erros_comuns_e_graves(fixture):
    r = Estadao().interpretar(_paginas_estadao(fixture, "erros", "graves"), "houveram")
    assert r.itens[0].detalhe == "Erros comuns"
    assert "invariável" in r.itens[0].trecho
    r = Estadao().interpretar(_paginas_estadao(fixture, "erros", "graves"), "seje")
    assert r.itens[0].detalhe == "Erros graves"


def test_estadao_crase_sem_acento_acha_a_forma_certa(fixture):
    r = Estadao().interpretar(_paginas_estadao(fixture, "crase"), "a toa")
    assert r.itens[0].titulo == "à toa"
    assert "COM crase" in r.itens[0].trecho
    r = Estadao().interpretar(_paginas_estadao(fixture, "crase"), "à sós")
    assert r.itens[0].titulo == "a sós"
    assert "SEM crase" in r.itens[0].trecho


def test_estadao_sem_resultado(fixture):
    r = Estadao().interpretar(_paginas_estadao(fixture, "duvidas", "certo", "erros", "graves"), "xyzqwkjh")
    assert r.status == "sem_resultado"


def test_estadao_escolhe_as_paginas_pelo_termo():
    assert set(Estadao().paginas_para("exceção")) == {"duvidas", "certo", "erros", "graves"}
    assert Estadao().paginas_para("às pressas")["crase"].endswith("/crase")
    assert Estadao().paginas_para("ônibus")["duvidas"].endswith("/esclareca/o")


def test_estadao_uma_secao_fora_do_ar_nao_derruba_as_outras(monkeypatch, fixture):
    def get(self, url, **kwargs):
        if url.endswith("/graves"):
            raise requests.ConnectionError("fora do ar")
        nomes = {"esclareca/e": "estadao_esclareca_e.html", "certo/e": "estadao_certo_e.html", "erro": "estadao_erro.html"}
        chave = url.split("manualredacao/", 1)[1]
        return RespostaFalsa(fixture(nomes[chave]))

    monkeypatch.setattr(requests.Session, "get", get)
    r = Estadao().buscar("eis que")
    assert r.status == "ok"
    assert r.itens[0].titulo == "Eis que"


# --- ABL (VOLP) ---------------------------------------------------------------------------

from fontes.abl import ABL  # noqa: E402


def test_abl_grafia_registrada(fixture):
    r = ABL().interpretar(fixture("abl_excecao.json").decode(), "exceção")
    assert r.status == "ok"
    assert r.itens[0].titulo == "exceção"
    assert r.itens[0].detalhe == "substantivo feminino"
    assert r.itens[0].trecho == "Registro no VOLP: s.f."
    assert r.mensagem == ""


def test_abl_formas_que_so_diferem_no_acento(fixture):
    r = ABL().interpretar(fixture("abl_para.json").decode(), "para")
    assert [i.titulo for i in r.itens] == ["para", "pará", "Pará"]
    assert r.itens[0].detalhe == "preposição"
    assert r.itens[2].detalhe == "topônimo"


def test_abl_avisa_grafia_que_nao_existe(fixture):
    r = ABL().interpretar(fixture("abl_ideia_grafia_antiga.json").decode(), "idéia")
    assert r.status == "ok"
    assert r.itens[0].titulo == "ideia (é)"
    assert r.termo_exibido == "ideia"
    assert "“idéia” não consta no VOLP" in r.mensagem


def test_abl_sem_acento_mostra_a_forma_registrada(fixture):
    r = ABL().interpretar(fixture("abl_excecao_sem_acento.json").decode(), "excecao")
    assert r.termo_exibido == "exceção"


def test_abl_estrangeirismo(fixture):
    r = ABL().interpretar(fixture("abl_app.json").decode(), "app")
    assert [i.titulo for i in r.itens] == ["app"]  # "apparat" etc. ficam de fora
    assert "estrangeirismo (inglês)" in r.itens[0].detalhe


def test_abl_vazio(fixture):
    r = ABL().interpretar(fixture("abl_vazio.json").decode(), "xyzqwkjh")
    assert r.status == "sem_resultado"
    assert "não registra" in r.mensagem


def test_abl_hifen_abolido_tenta_sem_hifen(monkeypatch, fixture):
    respostas = {"auto-estima": fixture("abl_vazio.json"), "autoestima": fixture("abl_autoestima.json")}

    def get(self, url, params=None, headers=None, **kwargs):
        assert params["form"] == "vocabulario"
        return RespostaFalsa(respostas[params["palavra"]])

    monkeypatch.setattr(requests.Session, "get", get)
    r = ABL().buscar("auto-estima")
    assert r.status == "ok"
    assert r.termo == "auto-estima"
    assert r.termo_exibido == "autoestima"
    assert "sem hífen" in r.mensagem


def test_dad_descarta_post_republicado(fixture):
    posts = json.loads(fixture("dad_a_fim_de.json"))
    copia = dict(posts[0], date="2015-01-01T07:00:00")  # mesmo título, outra data
    r = Dad().interpretar(json.dumps([posts[0], copia, *posts[1:]]), "a fim de")
    titulos = [i.titulo for i in r.itens]
    assert len(titulos) == len(set(titulos)) == min(3, len(posts))


def test_michaelis_traduz_classe_composta():
    from fontes.michaelis import _classe

    assert _classe("sf") == "substantivo feminino"
    assert _classe("sf pl") == "substantivo feminino plural"
    assert _classe("xyz") == "xyz"  # desconhecida: fica como veio


def test_abl_expressao_nao_e_erro_de_grafia(fixture):
    r = ABL().interpretar(fixture("abl_vazio.json"), "a fim de")
    assert r.status == "sem_resultado"
    assert "expressões" in r.mensagem and not r.sugestoes


# --- Aulete -------------------------------------------------------------------------------


def test_aulete_verbete(fixture):
    from fontes.aulete import Aulete

    r = Aulete().interpretar(fixture("aulete_excecao.html"), "exceção")
    assert r.status == "ok"
    item = r.itens[0]
    assert item.titulo == "exceção" and item.detalhe == "substantivo feminino"
    assert item.trecho.startswith("1. Ação ou resultado de não incluir")
    assert "Eles revistam" not in item.trecho  # exemplos ficam no site
    assert "[Pl.: -ções]" in item.trecho and "[F.:" not in item.trecho


@pytest.mark.parametrize(
    "arquivo, digitado, registrada",
    [("aulete_sem_acento.html", "excecao", "exceção"), ("aulete_ideia_grafia_antiga.html", "idéia", "ideia")],
)
def test_aulete_mostra_a_forma_registrada(fixture, arquivo, digitado, registrada):
    from fontes.aulete import Aulete

    r = Aulete().interpretar(fixture(arquivo), digitado)
    assert r.status == "ok" and r.termo_exibido == registrada
    assert r.itens[0].titulo == registrada
    assert "não consta no Aulete" in r.mensagem


def test_aulete_homonimos(fixture):
    from fontes.aulete import Aulete

    r = Aulete().interpretar(fixture("aulete_manga.html"), "manga")
    assert [i.titulo for i in r.itens] == ["manga (1)", "manga (2)", "manga (3)"]
    assert "Há mais 2 verbetes" in r.mensagem
    assert "(+1 acepção no site)" in r.itens[1].trecho


def test_aulete_inexistente(fixture):
    from fontes.aulete import Aulete

    r = Aulete().interpretar(fixture("aulete_inexistente.html"), "xyzqwkjh")
    assert r.status == "sem_resultado" and not r.sugestoes


def test_aulete_expressao_vem_do_verbete_principal(monkeypatch, fixture):
    from fontes.aulete import Aulete

    paginas = {"a%20fim%20de": "aulete_inexistente.html", "fim": "aulete_fim.html"}
    pedidas = []

    def get(_sessao, url, **kwargs):
        chave = url.rsplit("/", 1)[1]
        pedidas.append(chave)
        return RespostaFalsa(fixture(paginas[chave]))

    monkeypatch.setattr(requests.Session, "get", get)
    r = Aulete().buscar("a fim de")
    assert pedidas == ["a%20fim%20de", "fim"]
    assert r.status == "ok"
    assert [i.titulo for i in r.itens] == ["A fim de", "A fim (de)"]  # nome exato primeiro
    assert r.itens[0].detalhe == "locução, no verbete fim"
    assert r.itens[0].trecho.startswith("1. Com o propósito de, para")


def test_aulete_formas_da_locucao():
    from fontes.aulete import _formas

    assert _formas("A fim (de)") == {"A fim", "A fim de"}
    assert _formas("Fim de/do mundo") == {"Fim de mundo", "Fim do mundo"}


# --- Sinônimos ----------------------------------------------------------------------------


def test_sinonimos_por_sentido_com_exemplo(fixture):
    from fontes.sinonimos import Sinonimos

    r = Sinonimos().interpretar(fixture("sinonimos_ideia.html"), "ideia")
    assert r.status == "ok" and len(r.itens) == 6
    primeiro = r.itens[0]
    assert primeiro.titulo == "ideia" and primeiro.detalhe == "Representação mental"
    assert primeiro.trecho.startswith("conceito, concepção, representação")
    assert "Exemplo: Aparentemente, minha ideia de amor" in primeiro.trecho
    assert "Há mais 5 sentidos" in r.mensagem


def test_sinonimos_junta_links_e_textos_soltos(fixture):
    from fontes.sinonimos import Sinonimos

    r = Sinonimos().interpretar(fixture("sinonimos_a_fim_de.html"), "a fim de")
    # "com a finalidade de" não tem página no site (vem em <span>, não em link).
    assert "para, com a finalidade de, com o fim de" in r.itens[0].trecho
    assert r.itens[1].trecho.startswith("interessado em")


def test_sinonimos_sem_acento_mostra_a_palavra(fixture):
    from fontes.sinonimos import Sinonimos

    r = Sinonimos().interpretar(fixture("sinonimos_excecao.html"), "excecao")
    assert r.termo_exibido == "exceção"
    assert r.itens[0].trecho == "exclusão, isenção, reserva, ressalva, restrição"


def test_sinonimos_inexistente(fixture):
    from fontes.sinonimos import Sinonimos

    r = Sinonimos().interpretar(fixture("sinonimos_inexistente.html"), "xyzqwkjh")
    assert r.status == "sem_resultado"
