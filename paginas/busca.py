"""Página: Busca de vocabulário.

Digite um termo, escolha as fontes na barra lateral e veja um bloco por fonte,
com trechos (quando a fonte permite) e o botão para abrir a página original.
"""

from __future__ import annotations

import html
import time

import streamlit as st

from fontes import FONTES, FONTES_POR_ID, GRUPOS, Item, Resultado
from fontes.consulta import consultar_varias, esquecer
from utils.texto import destacar_html, iguais, limpar_termo
from utils.ui import botao_copiar_e_abrir, chave_cartao, css_grupos

# Fontes marcadas quando a página abre pela primeira vez (o inglês fica de fora).
FONTES_PADRAO = {f.id for f in FONTES if f.tipo != "ingles"}
MAX_HISTORICO = 8
EXEMPLOS = ["exceção", "a fim de", "haja vista", "porquê"]

ICONE_STATUS = {
    "ok": ":material/check_circle:",
    "sem_resultado": ":material/search_off:",
    "erro": ":material/error:",
    "so_link": ":material/open_in_new:",
}


# --- Estado da sessão ------------------------------------------------------------


def _chave_fonte(fonte_id: str) -> str:
    return f"fonte_{fonte_id}"


for _fonte in FONTES:
    st.session_state.setdefault(_chave_fonte(_fonte.id), _fonte.id in FONTES_PADRAO)
st.session_state.setdefault("historico", [])


# --- Ações dos botões --------------------------------------------------------------


def _marcar(ids: set[str]) -> None:
    for fonte in FONTES:
        st.session_state[_chave_fonte(fonte.id)] = fonte.id in ids


def _buscar(termo: str) -> None:
    """Troca o termo da busca (usado por sugestões, exemplos e histórico)."""
    st.session_state["q"] = termo


def _tentar_de_novo(fonte_id: str, termo: str) -> None:
    esquecer(FONTES_POR_ID[fonte_id], termo)


def _registrar_no_historico(termo: str) -> None:
    historico = [t for t in st.session_state["historico"] if not iguais(t, termo)]
    st.session_state["historico"] = [termo, *historico][:MAX_HISTORICO]


# --- Barra lateral -------------------------------------------------------------------


def _barra_lateral() -> None:
    with st.sidebar:
        st.markdown("#### Fontes")
        col1, col2 = st.columns(2)
        col1.button("Marcar todas", on_click=_marcar, args=(set(FONTES_POR_ID),), width="stretch")
        col2.button("Limpar", on_click=_marcar, args=(set(),), width="stretch")
        for tipo, titulo in GRUPOS.items():
            st.html(f'<div class="rv-grupo rv-grupo-{tipo}">{html.escape(titulo)}</div>')
            for fonte in FONTES:
                if fonte.tipo == tipo:
                    st.checkbox(
                        fonte.nome,
                        key=_chave_fonte(fonte.id),
                        help=fonte.descricao,
                        persist_state="session",
                    )


def _historico(lugar) -> None:
    """Mostra as buscas recentes na barra lateral (no lugar reservado)."""
    if not st.session_state["historico"]:
        return
    with lugar:
        st.markdown("#### Buscas recentes")
        with st.container(horizontal=True, gap="small"):
            for i, termo in enumerate(st.session_state["historico"]):
                st.button(termo, key=f"hist_{i}", on_click=_buscar, args=(termo,), type="tertiary")


# --- Resultados ------------------------------------------------------------------------


def _rotulo(resultado: Resultado) -> str:
    nome = FONTES_POR_ID[resultado.fonte_id].nome
    if resultado.status == "ok":
        n = len(resultado.itens)
        return f"{nome} · {n} {'resultado' if n == 1 else 'resultados'}"
    if resultado.status == "sem_resultado":
        return f"{nome} · nada encontrado"
    if resultado.status == "erro":
        return f"{nome} · indisponível agora"
    return f"{nome} · abrir no site"


def _html_item(item: Item, termo: str) -> str:
    titulo = html.escape(item.titulo)
    if item.url.startswith(("https://", "http://")):
        titulo = f'<a href="{html.escape(item.url)}" target="_blank" rel="noopener">{titulo}</a>'
    detalhe = f'<span class="rv-detalhe">{html.escape(item.detalhe)}</span>' if item.detalhe else ""
    trecho = f'<div class="rv-trecho">{destacar_html(item.trecho, termo)}</div>' if item.trecho else ""
    return f'<div class="rv-item"><span class="rv-titulo">{titulo}</span>{detalhe}{trecho}</div>'


def _mostrar_resultado(resultado: Resultado) -> None:
    fonte = FONTES_POR_ID[resultado.fonte_id]
    # O contêiner com chave dá ao cartão a cor do grupo da fonte (veja utils/ui.py).
    with st.container(key=chave_cartao(fonte.tipo, fonte.id)):
        _cartao(resultado, fonte)


def _cartao(resultado: Resultado, fonte) -> None:
    with st.expander(_rotulo(resultado), expanded=True, icon=ICONE_STATUS[resultado.status]):
        if resultado.termo_exibido and resultado.termo_exibido.lower() != resultado.termo.lower():
            st.html(
                f'<div class="rv-nota">Mostrando resultados para '
                f"<b>{html.escape(resultado.termo_exibido)}</b>.</div>"
            )

        if resultado.status == "ok":
            for i, item in enumerate(resultado.itens):
                st.html(_html_item(item, resultado.termo_exibido or resultado.termo))
                with st.popover("Citar", icon=":material/format_quote:", type="tertiary", key=f"citar_{fonte.id}_{i}"):
                    st.caption("Referência (ABNT, formato simplificado). Copie pelo ícone no canto.")
                    st.code(fonte.referencia(item), language=None, wrap_lines=True)
            if resultado.mensagem:
                st.caption(resultado.mensagem)
        elif resultado.status == "sem_resultado":
            st.markdown(resultado.mensagem)
        elif resultado.status == "erro":
            st.caption(f":material/warning: {resultado.mensagem} Use o link abaixo.")
            st.button(
                "Tentar de novo",
                key=f"retry_{fonte.id}",
                on_click=_tentar_de_novo,
                args=(fonte.id, resultado.termo),
                icon=":material/refresh:",
                type="tertiary",
            )
        else:  # so_link
            st.caption(resultado.mensagem)

        if resultado.sugestoes:
            st.caption("Será que quis dizer:")
            with st.container(horizontal=True, gap="small"):
                for i, sugestao in enumerate(resultado.sugestoes):
                    st.button(
                        sugestao,
                        key=f"sug_{fonte.id}_{i}",
                        on_click=_buscar,
                        args=(sugestao,),
                        type="secondary",
                    )

        if fonte.aviso:
            st.caption(f":material/info: {fonte.aviso}")
        if fonte.link_leva_termo:
            st.link_button("Abrir na fonte", resultado.url_busca, icon=":material/open_in_new:")
        else:
            # O site não aceita o termo pelo link: o botão copia o termo e abre a página.
            botao_copiar_e_abrir(resultado.termo, resultado.url_busca)
            st.caption("No site, clique na caixa de busca, cole (Ctrl+V) e aperte Enter.")


def _mostrar_busca(termo: str, fontes: list) -> None:
    inicio = time.monotonic()
    resumo = st.empty()
    progresso = st.progress(0.0, text=f"Consultando {len(fontes)} fontes…")

    # Um lugar reservado por fonte, na ordem da barra lateral; cada resultado
    # aparece no seu lugar assim que fica pronto.
    lugares = {}
    for fonte in fontes:
        lugares[fonte.id] = st.empty()
        lugares[fonte.id].caption(f":material/hourglass_top: {fonte.nome}: consultando…")

    contagem = {"ok": 0, "sem_resultado": 0, "erro": 0, "so_link": 0}
    for n, resultado in enumerate(consultar_varias(fontes, termo), start=1):
        contagem[resultado.status] += 1
        with lugares[resultado.fonte_id].container():
            _mostrar_resultado(resultado)
        progresso.progress(n / len(fontes), text=f"{n} de {len(fontes)} fontes")
    progresso.empty()

    segundos = f"{time.monotonic() - inicio:.1f}".replace(".", ",")
    partes = [f"{len(fontes)} {'fonte' if len(fontes) == 1 else 'fontes'} em {segundos} s"]
    if contagem["ok"]:
        partes.append(f"{contagem['ok']} com resultado")
    if contagem["erro"]:
        partes.append(f"{contagem['erro']} indisponível" + ("is" if contagem["erro"] > 1 else ""))
    resumo.html(
        f'<div class="rv-nota">Resultados para <b>{html.escape(termo)}</b> · '
        f"{html.escape(' · '.join(partes))}</div>"
    )


def _boas_vindas() -> None:
    st.markdown(
        "Digite uma palavra ou expressão e veja, lado a lado, o que dizem dicionários, "
        "o vocabulário oficial e os manuais de redação. Escolha as fontes na barra lateral."
    )
    st.caption("Experimente:")
    with st.container(horizontal=True, gap="small"):
        for exemplo in EXEMPLOS:
            st.button(exemplo, key=f"ex_{exemplo}", on_click=_buscar, args=(exemplo,))


# --- Página ------------------------------------------------------------------------------

st.html(css_grupos(GRUPOS))
_barra_lateral()
lugar_historico = st.sidebar.container()

st.title("Busca de vocabulário")

with st.form("form_busca", border=False):
    col_campo, col_botao = st.columns([4, 1], vertical_alignment="bottom")
    col_campo.text_input(
        "Palavra ou expressão",
        key="q",
        bind="query-params",
        max_chars=100,
        placeholder="Ex.: exceção, a fim de, haja vista",
    )
    col_botao.form_submit_button("Buscar", type="primary", icon=":material/search:", width="stretch")

termo = limpar_termo(st.session_state.get("q") or "")
marcadas = [f for f in FONTES if st.session_state.get(_chave_fonte(f.id))]

if not termo:
    _boas_vindas()
elif not marcadas:
    st.info("Marque pelo menos uma fonte na barra lateral.", icon=":material/info:")
else:
    _registrar_no_historico(termo)
    _mostrar_busca(termo, marcadas)

_historico(lugar_historico)
