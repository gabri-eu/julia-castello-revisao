"""Testes AO VIVO: consultam os sites de verdade.

Não rodam no `pytest` comum (precisam de internet e dependem dos sites).
Para rodar:   pytest -m online

Servem para descobrir se algum site mudou de layout: se um destes testes
falhar e a internet estiver normal, a fonte correspondente precisa de ajuste.
"""

from __future__ import annotations

import pytest

from fontes import FONTES_POR_ID
from utils import http
from utils.segredos import obter_segredo

pytestmark = pytest.mark.online

# fonte -> termo que essa fonte certamente tem
CASOS = {
    "abl": "exceção",
    "priberam": "exceção",
    "michaelis": "exceção",
    "aulete": "exceção",
    "sinonimos": "exceção",
    "estadao": "exceção",
    "senado": "a fim de",
    "dad": "a fim de",
    "mw": "test",
}


@pytest.fixture(autouse=True)
def respeitar_o_limite(sem_espera_entre_requisicoes, monkeypatch):
    """Nos testes ao vivo vale o limite real de 1 requisição por segundo por site."""
    monkeypatch.setattr(http, "INTERVALO_MINIMO", 1.0)


@pytest.mark.parametrize("fonte_id", list(CASOS))
def test_fonte_ainda_funciona(fonte_id):
    if fonte_id == "mw" and not obter_segredo("MW_API_KEY"):
        pytest.skip("sem MW_API_KEY configurada")
    fonte = FONTES_POR_ID[fonte_id]
    r = fonte.buscar(CASOS[fonte_id])
    assert r.status == "ok", f"{fonte.nome}: {r.status} ({r.mensagem})"
    assert r.itens and r.itens[0].titulo and r.itens[0].trecho


@pytest.mark.parametrize("fonte_id", ["abl", "priberam", "michaelis", "aulete", "sinonimos"])
def test_palavra_inexistente_nao_e_erro(fonte_id):
    r = FONTES_POR_ID[fonte_id].buscar("xyzqwkjh")
    assert r.status == "sem_resultado", r.mensagem
