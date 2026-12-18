"""Testes do cache, do limite de requisições e da consulta em paralelo."""

from __future__ import annotations

import threading
import time

import pytest

from fontes import consulta
from fontes.base import Fonte, Resultado
from utils import http
from utils.cache import CacheTTL


# --- Cache ----------------------------------------------------------------------------


def test_cache_guarda_e_vence(monkeypatch):
    agora = [1000.0]
    monkeypatch.setattr("utils.cache.time.monotonic", lambda: agora[0])
    cache = CacheTTL()
    cache.guardar("k", "valor", validade_s=10)
    assert cache.obter("k") == "valor"
    agora[0] += 11
    assert cache.obter("k") is None


def test_cache_descarta_o_mais_antigo_quando_enche():
    cache = CacheTTL(max_itens=2)
    cache.guardar("a", 1, 60)
    cache.guardar("b", 2, 60)
    cache.obter("a")  # "a" foi usado: "b" vira o mais antigo
    cache.guardar("c", 3, 60)
    assert cache.obter("b") is None
    assert cache.obter("a") == 1 and cache.obter("c") == 3


# --- Limite de 1 requisição por segundo por site ------------------------------------------


def test_espera_entre_requisicoes_ao_mesmo_site(monkeypatch):
    monkeypatch.setattr("utils.http.INTERVALO_MINIMO", 0.2)
    inicio = time.monotonic()
    for _ in range(3):
        http._esperar_a_vez("exemplo.com.br")
    assert time.monotonic() - inicio >= 0.39  # 2 intervalos de 0,2 s


def test_sites_diferentes_nao_esperam_um_pelo_outro(monkeypatch):
    monkeypatch.setattr("utils.http.INTERVALO_MINIMO", 0.5)
    http._esperar_a_vez("site-a.com.br")
    inicio = time.monotonic()
    http._esperar_a_vez("site-b.com.br")
    assert time.monotonic() - inicio < 0.2


def test_limite_vale_entre_threads(monkeypatch):
    monkeypatch.setattr("utils.http.INTERVALO_MINIMO", 0.15)
    momentos: list[float] = []

    def acessar():
        http._esperar_a_vez("paralelo.com.br")
        momentos.append(time.monotonic())

    threads = [threading.Thread(target=acessar) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    momentos.sort()
    intervalos = [b - a for a, b in zip(momentos, momentos[1:])]
    assert min(intervalos) >= 0.14


# --- Consulta em paralelo ----------------------------------------------------------------------


class FonteDeTeste(Fonte):
    """Fonte falsa: conta as consultas e pode demorar ou falhar."""

    tem_nivel2 = True

    def __init__(self, id_: str, demora: float = 0.0, status: str = "ok"):
        self.id = id_
        self.nome = id_
        self.site = f"https://{id_}.exemplo"
        self.demora = demora
        self.status = status
        self.chamadas = 0

    def url_busca(self, termo: str) -> str:
        return f"{self.site}/?q={termo}"

    def _consultar(self, termo: str) -> Resultado:
        self.chamadas += 1
        time.sleep(self.demora)
        if self.status == "erro":
            raise http.ErroDeAcesso("O site está com problemas no momento.")
        return self.resultado_ok(termo, [])


def test_consulta_usa_o_cache():
    fonte = FonteDeTeste("cacheada")
    consulta.consultar(fonte, "Exceção")
    consulta.consultar(fonte, "exceção")  # maiúsculas não importam
    assert fonte.chamadas == 1


def test_erro_fica_pouco_tempo_e_pode_ser_esquecido():
    fonte = FonteDeTeste("instavel", status="erro")
    assert consulta.consultar(fonte, "termo").status == "erro"
    consulta.consultar(fonte, "termo")
    assert fonte.chamadas == 1  # erro recente também é reaproveitado (2 min)
    consulta.esquecer(fonte, "termo")  # botão "Tentar de novo"
    consulta.consultar(fonte, "termo")
    assert fonte.chamadas == 2


def test_fontes_rodam_em_paralelo():
    fontes = [FonteDeTeste(f"lenta{i}", demora=0.3) for i in range(4)]
    inicio = time.monotonic()
    resultados = list(consulta.consultar_varias(fontes, "termo"))
    assert time.monotonic() - inicio < 1.0  # em série levaria 1,2 s
    assert {r.fonte_id for r in resultados} == {f.id for f in fontes}


def test_fonte_lenta_demais_vira_aviso_e_nao_trava_as_outras():
    rapida = FonteDeTeste("rapida")
    lenta = FonteDeTeste("lenta", demora=2.0)
    resultados = {r.fonte_id: r for r in consulta.consultar_varias([lenta, rapida], "termo", tempo_maximo=0.5)}
    assert resultados["rapida"].status == "ok"
    assert resultados["lenta"].status == "erro"
    assert "demorou" in resultados["lenta"].mensagem
    assert resultados["lenta"].url_busca.startswith("https://lenta.exemplo")


@pytest.mark.parametrize("status", ["ok", "erro"])
def test_resultado_sempre_tem_link(status):
    fonte = FonteDeTeste(f"link-{status}", status=status)
    assert consulta.consultar(fonte, "termo").url_busca.startswith("https://")
