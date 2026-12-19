"""Contrato comum de todas as fontes de consulta.

Cada fonte (Priberam, Michaelis, ...) é uma classe que herda de `Fonte` e
oferece dois níveis:

- Nível 1, `url_busca(termo)`: o link de busca no site da fonte. Funciona sempre.
- Nível 2, `_consultar(termo)`: busca o resultado e devolve trechos para mostrar
  dentro do app.

Regra de ouro: quem chama usa `buscar(termo)`, que NUNCA levanta erro. Se o
Nível 2 falhar (sem internet, bloqueio, site mudou...), devolve um Resultado
com status "erro" e o app mostra o link (Nível 1) com um aviso curto. Assim uma
fonte com problema nunca derruba as outras.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from urllib.parse import unquote

from utils.http import ErroDeAcesso

try:  # data de acesso no horário de Brasília (o servidor pode estar em outro fuso)
    from zoneinfo import ZoneInfo

    _FUSO = ZoneInfo("America/Sao_Paulo")
except Exception:  # sem base de fusos no sistema: usa o horário do computador
    _FUSO = None

log = logging.getLogger(__name__)

# ok: achou e mostra trechos | sem_resultado: a fonte não tem o termo
# erro: falhou (mostra só o link) | so_link: a fonte só tem o Nível 1
Status = Literal["ok", "sem_resultado", "erro", "so_link"]

# Quantos itens (verbetes, posts, regras) mostrar por fonte, no máximo.
MAX_ITENS = 3


@dataclass(frozen=True)
class Item:
    """Um achado dentro de uma fonte: um verbete, um post, uma regra do manual."""

    titulo: str
    trecho: str = ""
    url: str = ""
    detalhe: str = ""  # complemento curto: classe gramatical, seção, data...
    data: date | None = None  # data de publicação (posts), usada na referência
    paginas: str = ""  # páginas na obra impressa ("46" ou "46-47"), usadas na referência


@dataclass(frozen=True)
class Resultado:
    fonte_id: str
    status: Status
    termo: str
    url_busca: str
    itens: tuple[Item, ...] = ()
    mensagem: str = ""
    sugestoes: tuple[str, ...] = ()  # "Será que quis dizer...?"
    termo_exibido: str = ""  # quando a fonte achou outra grafia (excecao -> exceção)


class Fonte:
    """Classe base. Cada fonte preenche os atributos e implementa os métodos."""

    id: str = ""
    nome: str = ""
    tipo: str = ""  # grupo na barra lateral: ortografia, dicionario, estilo, ingles
    descricao: str = ""  # uma linha sobre a fonte (aparece como ajuda)
    site: str = ""  # página inicial
    obra: str = ""  # nome da obra, usado na referência bibliográfica
    aviso: str = ""  # observação fixa mostrada junto do resultado
    tem_nivel2: bool = False  # True quando `_consultar` está implementado
    link_leva_termo: bool = True  # False se o site não aceita o termo pelo link
    max_itens: int = MAX_ITENS  # itens mostrados (sinônimos mostram mais sentidos)

    # --- Nível 1 -----------------------------------------------------------
    def url_busca(self, termo: str) -> str:
        raise NotImplementedError

    # --- Nível 2 -----------------------------------------------------------
    def _consultar(self, termo: str) -> Resultado:
        raise NotImplementedError

    def buscar(self, termo: str) -> Resultado:
        """Consulta a fonte. Nunca levanta erro: em caso de falha, devolve o link."""
        try:
            url = self.url_busca(termo)
        except Exception:
            log.exception("Falha ao montar o link de %s para %r", self.id, termo)
            url = self.site
        if not self.tem_nivel2:
            return Resultado(self.id, "so_link", termo, url, mensagem=self._mensagem_so_link())
        try:
            return self._consultar(termo)
        except ErroDeAcesso as erro:
            return Resultado(self.id, "erro", termo, url, mensagem=str(erro))
        except Exception:
            # Quase sempre: o site mudou o layout e o leitor precisa de ajuste.
            log.exception("Falha ao ler o resultado de %s para %r", self.id, termo)
            return Resultado(
                self.id,
                "erro",
                termo,
                url,
                mensagem="Não consegui ler a resposta desta fonte (o site pode ter mudado).",
            )

    # --- Referência bibliográfica ------------------------------------------------
    def referencia(self, item: Item, acesso: date | None = None) -> str:
        """Referência no estilo da ABNT (NBR 6023), em formato simplificado.

        Ex.: EXCEÇÃO. In: DICIONÁRIO Priberam da Língua Portuguesa.
        Disponível em: https://... Acesso em: 18 dez. 2026.
        """
        verbete = item.titulo.split(" (")[0].strip().upper()
        return (
            f"{verbete}. In: {_obra_abnt(self.obra)}. "
            f"Disponível em: {url_legivel(item.url or self.site)}. Acesso em: {data_abnt(acesso or hoje())}."
        )

    # --- Atalhos para as fontes ------------------------------------------------
    def _mensagem_so_link(self) -> str:
        if self.link_leva_termo:
            return "Esta fonte abre direto no site."
        return "O app não consulta esta fonte: ela abre no site."

    def resultado_ok(
        self, termo: str, itens: list[Item], *, mensagem: str = "", termo_exibido: str = ""
    ) -> Resultado:
        return Resultado(
            self.id,
            "ok",
            termo,
            self.url_busca(termo_exibido or termo),
            itens=tuple(itens[: self.max_itens]),
            mensagem=mensagem,
            termo_exibido=termo_exibido,
        )

    def resultado_vazio(
        self, termo: str, *, sugestoes: list[str] | tuple[str, ...] = (), mensagem: str = ""
    ) -> Resultado:
        return Resultado(
            self.id,
            "sem_resultado",
            termo,
            self.url_busca(termo),
            mensagem=mensagem or "Nada encontrado nesta fonte.",
            sugestoes=tuple(dict.fromkeys(s for s in sugestoes if s))[:5],
        )


_MESES_ABNT = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."]


def hoje() -> date:
    """Data de hoje no horário de Brasília."""
    return datetime.now(_FUSO).date() if _FUSO else date.today()


def data_abnt(dia: date) -> str:
    """date(2026, 12, 18) -> '18 dez. 2026' (meses abreviados como na ABNT)."""
    return f"{dia.day} {_MESES_ABNT[dia.month - 1]} {dia.year}"


def _obra_abnt(obra: str) -> str:
    """Sem autor, a ABNT destaca a 1ª palavra do título: 'DICIONÁRIO Priberam da ...'."""
    primeira, _, resto = obra.partition(" ")
    return f"{primeira.upper()} {resto}".strip()


def url_legivel(url: str) -> str:
    """Endereço com acentos legíveis (…/exceção em vez de …/exce%C3%A7%C3%A3o)."""
    return unquote(url).replace(" ", "%20")
