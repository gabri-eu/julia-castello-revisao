"""Cache simples em memória, com prazo de validade e seguro para várias threads.

Usado para não repetir a mesma consulta (fonte + termo) por 24 horas.
Erros ficam guardados só por pouco tempo, para a falha de um momento
não "grudar" no resultado.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Hashable


class CacheTTL:
    def __init__(self, max_itens: int = 5000) -> None:
        self._dados: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._max_itens = max_itens
        self._trava = threading.Lock()

    def obter(self, chave: Hashable) -> Any | None:
        """Devolve o valor guardado, ou None se não existe ou venceu."""
        with self._trava:
            guardado = self._dados.get(chave)
            if guardado is None:
                return None
            vence_em, valor = guardado
            if time.monotonic() >= vence_em:
                del self._dados[chave]
                return None
            self._dados.move_to_end(chave)
            return valor

    def guardar(self, chave: Hashable, valor: Any, validade_s: float) -> None:
        with self._trava:
            self._dados[chave] = (time.monotonic() + validade_s, valor)
            self._dados.move_to_end(chave)
            while len(self._dados) > self._max_itens:
                self._dados.popitem(last=False)  # descarta o mais antigo

    def esquecer(self, chave: Hashable) -> None:
        with self._trava:
            self._dados.pop(chave, None)

    def limpar(self) -> None:
        with self._trava:
            self._dados.clear()
