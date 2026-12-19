"""Registro de todas as fontes de consulta.

Para acrescentar uma fonte nova:
1. crie um arquivo nesta pasta com uma classe que herda de `Fonte` (veja base.py);
2. importe a classe aqui e coloque uma instância na lista FONTES.
A ordem da lista é a ordem em que as fontes aparecem na tela.
"""

from __future__ import annotations

from fontes.abl import ABL
from fontes.aulete import Aulete
from fontes.base import Fonte, Item, Resultado
from fontes.dad import Dad
from fontes.estadao import Estadao
from fontes.manuais import Camara, Presidencia
from fontes.michaelis import Michaelis
from fontes.mw import MerriamWebster
from fontes.priberam import Priberam
from fontes.senado import Senado
from fontes.sinonimos import Sinonimos

# Grupos da barra lateral, na ordem em que aparecem: tipo -> título.
GRUPOS: dict[str, str] = {
    "ortografia": "Ortografia",
    "dicionario": "Dicionários",
    "sinonimos": "Sinônimos",
    "estilo": "Estilo e uso",
    "ingles": "Inglês",
}

FONTES: list[Fonte] = [
    ABL(),
    Priberam(),
    Michaelis(),
    Aulete(),
    Sinonimos(),
    Estadao(),
    Senado(),
    Camara(),
    Presidencia(),
    Dad(),
    MerriamWebster(),
]

FONTES_POR_ID: dict[str, Fonte] = {fonte.id: fonte for fonte in FONTES}

__all__ = ["FONTES", "FONTES_POR_ID", "GRUPOS", "Fonte", "Item", "Resultado"]
