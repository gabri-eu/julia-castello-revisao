"""Acesso à internet com os cuidados combinados no plano.

- identifica o app (User-Agent);
- tempo limite em toda requisição;
- uma nova tentativa em falhas passageiras (conexão caiu, site instável);
- no máximo 1 requisição por segundo para cada site (educação com as fontes);
- erros viram `ErroDeAcesso`, com mensagem pronta para mostrar na tela.
"""

from __future__ import annotations

import threading
import time
from urllib.parse import urlsplit

import requests

from utils.cache import CacheTTL

USER_AGENT = "Mozilla/5.0 (compatible; MesaDeRevisao/1.0; consulta pessoal)"

# (tempo para conectar, tempo para receber a resposta), em segundos.
TEMPO_LIMITE = (4, 8)

# Intervalo mínimo entre duas requisições ao mesmo site, em segundos.
INTERVALO_MINIMO = 1.0

# Respostas que indicam instabilidade passageira: vale tentar mais uma vez.
_CODIGOS_PASSAGEIROS = (502, 503, 504)


class ErroDeAcesso(Exception):
    """Falha ao acessar um site. A mensagem já é a que aparece para a usuária."""


# --- Limite de 1 requisição por segundo por site --------------------------------

_trava_geral = threading.Lock()
_travas_por_site: dict[str, threading.Lock] = {}
_ultimo_acesso: dict[str, float] = {}


def _esperar_a_vez(site: str) -> None:
    """Bloqueia até que tenha passado INTERVALO_MINIMO desde o último acesso ao site."""
    with _trava_geral:
        trava = _travas_por_site.setdefault(site, threading.Lock())
    with trava:
        espera = _ultimo_acesso.get(site, 0.0) + INTERVALO_MINIMO - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        _ultimo_acesso[site] = time.monotonic()


# --- Sessão HTTP (uma por thread, para reaproveitar conexões com segurança) -----

_local = threading.local()


def _sessao() -> requests.Session:
    sessao = getattr(_local, "sessao", None)
    if sessao is None:
        sessao = requests.Session()
        sessao.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5",
            }
        )
        _local.sessao = sessao
    return sessao


def baixar(
    url: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    aceitar: tuple[int, ...] = (200,),
) -> requests.Response:
    """Faz um GET e devolve a resposta, ou levanta ErroDeAcesso.

    `aceitar` lista os códigos HTTP considerados normais. Alguns sites usam
    404 para "palavra não encontrada" e mandam sugestões na página; nesses
    casos a fonte passa aceitar=(200, 404).
    """
    site = urlsplit(url).netloc
    for tentativa in (1, 2):
        _esperar_a_vez(site)
        try:
            resposta = _sessao().get(url, params=params, headers=headers, timeout=TEMPO_LIMITE)
        except requests.Timeout as erro:
            # Não repete: o site está lento, tentar de novo só dobraria a espera.
            raise ErroDeAcesso("O site demorou demais para responder.") from erro
        except requests.ConnectionError as erro:
            if tentativa == 1:
                continue
            raise ErroDeAcesso(
                "Não foi possível conectar ao site (sem internet ou site fora do ar)."
            ) from erro
        except requests.RequestException as erro:
            raise ErroDeAcesso("Falha ao acessar o site.") from erro

        if resposta.status_code in _CODIGOS_PASSAGEIROS and tentativa == 1:
            continue
        break

    codigo = resposta.status_code
    if codigo in aceitar:
        return resposta
    if codigo in (401, 403):
        raise ErroDeAcesso("O site recusou a consulta automática.")
    if codigo == 429:
        raise ErroDeAcesso("O site pediu uma pausa nas consultas. Tente daqui a pouco.")
    if codigo >= 500:
        raise ErroDeAcesso("O site está com problemas no momento.")
    raise ErroDeAcesso(f"O site respondeu de forma inesperada (código {codigo}).")


# --- Páginas que não dependem do termo (ex.: "Erros comuns" do Estadão) ----------

_paginas = CacheTTL(max_itens=300)
VALIDADE_PAGINA_S = 24 * 60 * 60  # 24 horas


def baixar_pagina(url: str) -> bytes:
    """Conteúdo da página, guardado por 24 h.

    Para páginas fixas, consultadas em várias buscas diferentes (a página da
    letra E do manual serve para todas as palavras com E). Evita baixar de novo.
    """
    guardada = _paginas.obter(url)
    if guardada is not None:
        return guardada
    conteudo = baixar(url).content
    _paginas.guardar(url, conteudo, VALIDADE_PAGINA_S)
    return conteudo
