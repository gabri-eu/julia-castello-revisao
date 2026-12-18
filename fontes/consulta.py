"""Consulta várias fontes ao mesmo tempo, com cache.

- Cada par (fonte, termo) fica guardado por 24 horas: repetir a busca é instantâneo.
- Erros ficam guardados só por 2 minutos (evita insistir num site fora do ar
  a cada clique, sem "grudar" a falha).
- As fontes rodam em paralelo; cada resultado é entregue assim que fica pronto.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from typing import Iterable, Iterator

from fontes.base import Fonte, Resultado
from utils.cache import CacheTTL

log = logging.getLogger(__name__)

VALIDADE_RESULTADO_S = 24 * 60 * 60  # 24 horas
VALIDADE_ERRO_S = 2 * 60  # 2 minutos

# Tempo máximo esperando todas as fontes de uma busca. A fonte que passar
# disso aparece com aviso e link; quando terminar, o resultado vai para o
# cache e aparece na próxima busca.
TEMPO_MAXIMO_S = 15

_cache = CacheTTL()
_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="fonte")


def _chave(fonte: Fonte, termo: str) -> tuple[str, str]:
    # Maiúsculas não importam; acentos sim ("excecao" pode trazer um aviso
    # de correção que "exceção" não traz).
    return (fonte.id, termo.lower())


def consultar(fonte: Fonte, termo: str) -> Resultado:
    """Resultado da fonte para o termo, usando o cache quando possível."""
    chave = _chave(fonte, termo)
    guardado = _cache.obter(chave)
    if guardado is not None:
        return guardado
    resultado = fonte.buscar(termo)
    validade = VALIDADE_ERRO_S if resultado.status == "erro" else VALIDADE_RESULTADO_S
    _cache.guardar(chave, resultado, validade)
    return resultado


def esquecer(fonte: Fonte, termo: str) -> None:
    """Apaga o resultado guardado (usado pelo botão "Tentar de novo")."""
    _cache.esquecer(_chave(fonte, termo))


def consultar_varias(
    fontes: Iterable[Fonte], termo: str, tempo_maximo: float = TEMPO_MAXIMO_S
) -> Iterator[Resultado]:
    """Consulta as fontes em paralelo e entrega cada resultado assim que fica pronto."""
    tarefas = {_executor.submit(consultar, fonte, termo): fonte for fonte in fontes}
    pendentes = dict(tarefas)
    try:
        for tarefa in as_completed(tarefas, timeout=tempo_maximo):
            fonte = pendentes.pop(tarefa)
            try:
                yield tarefa.result()
            except Exception:  # não deveria acontecer: buscar() já trata tudo
                log.exception("Falha inesperada em %s", fonte.id)
                yield Resultado(
                    fonte.id, "erro", termo, fonte.site, mensagem="Falha inesperada nesta fonte."
                )
    except TimeoutError:
        for fonte in pendentes.values():
            yield Resultado(
                fonte.id,
                "erro",
                termo,
                fonte.url_busca(termo),
                mensagem="A fonte demorou demais para responder.",
            )
