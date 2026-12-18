"""Configurações compartilhadas pelos testes."""

from pathlib import Path

import pytest

PASTA_FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture():
    """Lê um arquivo de tests/fixtures: fixture("priberam_excecao.html")."""

    def ler(nome: str) -> bytes:
        return (PASTA_FIXTURES / nome).read_bytes()

    return ler


@pytest.fixture(autouse=True)
def sem_espera_entre_requisicoes(monkeypatch):
    """Nos testes não há site de verdade: dispensa a pausa de 1 s entre requisições."""
    monkeypatch.setattr("utils.http.INTERVALO_MINIMO", 0.0)


@pytest.fixture(autouse=True)
def cache_limpo():
    """Cada teste começa com o cache de consultas vazio."""
    from fontes import consulta
    from utils import http

    consulta._cache.limpar()
    http._paginas.limpar()
    yield
    consulta._cache.limpar()
    http._paginas.limpar()
