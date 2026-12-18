"""Página: Contador.

Caracteres, palavras, laudas, tempo de leitura, limites de plataformas e SMS.
A lógica fica em ferramentas/contador.py.
"""

from __future__ import annotations

import html
import math

import streamlit as st

from ferramentas.contador import (
    LIMITES,
    PALAVRAS_POR_MINUTO_FALA,
    PALAVRAS_POR_MINUTO_LEITURA,
    TAMANHOS_DE_LAUDA,
    contar,
    duracao,
    linhas,
    mais_frequentes,
    numero_br,
    preparar,
    sms,
)
from utils.ui import campo_de_arquivo

MAX_CARACTERES = 300_000
NENHUM = "Nenhum"
OUTRO = "Outro limite…"


def _situacao(caracteres: int, limite: int | None) -> str:
    if not limite:
        return ""
    if caracteres <= limite:
        return f"✓ sobram {limite - caracteres}"
    return f"✗ passa {caracteres - limite}"


def _barra_de_limite(caracteres: int, limite: int, recomendado: bool) -> None:
    st.progress(min(caracteres / limite, 1.0), text=f"{numero_br(caracteres)} de {numero_br(limite)} caracteres")
    if caracteres <= limite:
        st.caption(f"Cabe: sobram {numero_br(limite - caracteres)} caracteres.")
    else:
        aviso = f"Passou {numero_br(caracteres - limite)} caracteres do limite."
        if recomendado:
            aviso += " É um limite recomendado: acima dele o texto aparece cortado."
        st.error(aviso, icon=":material/warning:")


def _limites(texto: str, caracteres: int) -> None:
    st.subheader("Limites")
    escolha = st.selectbox(
        "Comparar com",
        [NENHUM, *(limite.nome for limite in LIMITES), OUTRO],
        key="ct_limite",
        persist_state="session",
    )
    limite, recomendado = None, False
    if escolha == OUTRO:
        limite = int(
            st.number_input(
                "Limite de caracteres", min_value=1, max_value=100_000, value=100, step=10,
                key="ct_limite_outro", persist_state="session",
            )
        )
    elif escolha != NENHUM:
        dados = next(item for item in LIMITES if item.nome == escolha)
        limite, recomendado = dados.caracteres, dados.recomendado

    por_linha = st.toggle(
        "Cada linha é uma peça",
        key="ct_por_linha",
        persist_state="session",
        help="Para conferir vários títulos ou anúncios de uma vez: escreva um por linha.",
    )
    if por_linha:
        pecas = linhas(texto)
        if not pecas:
            st.caption("Escreva uma peça por linha.")
            return
        tabela = []
        for n, t, k in pecas:
            linha = {"Linha": n, "Texto": t, "Caracteres": k}
            if limite:
                linha["Situação"] = _situacao(k, limite)
            tabela.append(linha)
        configuracao = {"Texto": st.column_config.TextColumn(width="large")}
        if limite:
            configuracao["Caracteres"] = st.column_config.ProgressColumn(
                min_value=0, max_value=limite, format="%d"
            )
        st.dataframe(tabela, hide_index=True, column_config=configuracao)
        passaram = sum(1 for _, _, k in pecas if limite and k > limite)
        if passaram:
            st.error(f"{passaram} de {len(pecas)} passam do limite.", icon=":material/warning:")
    elif limite and caracteres:
        _barra_de_limite(caracteres, limite, recomendado)


def _sms(texto: str) -> None:
    with st.expander("SMS", icon=":material/sms:"):
        if not texto:
            st.caption("Escreva o texto para ver quantas mensagens ele ocupa.")
            return
        s = sms(texto)
        st.markdown(
            f"**{s.mensagens} {'mensagem' if s.mensagens == 1 else 'mensagens'}** · "
            f"{numero_br(s.caracteres)} caracteres · limite de {s.limite} por mensagem"
        )
        if s.fora_do_gsm:
            nomes = ["espaço especial" if c.isspace() else c for c in s.fora_do_gsm[:12]]
            st.caption(
                f"Por causa de {', '.join(dict.fromkeys(nomes))}, o celular troca de alfabeto e o limite "
                "cai de 160 para 70 caracteres por mensagem (67 quando o texto é dividido). "
                "Sem esses caracteres, cabem 160."
            )
        else:
            st.caption("Todos os caracteres estão no alfabeto padrão do SMS: 160 por mensagem (153 quando dividido).")


def _repeticoes(texto: str) -> None:
    frequentes = mais_frequentes(texto)
    if not frequentes:
        return
    st.subheader("Palavras que mais se repetem")
    chips = "".join(
        f'<span class="pf-chip ct-palavra">{html.escape(palavra)} · {n}</span>' for palavra, n in frequentes
    )
    st.html(f'<div class="pf-legenda">{chips}</div>')
    st.caption("Sem contar artigos, preposições e palavras muito curtas.")


# --- Página ------------------------------------------------------------------------------

st.title("Contador")
st.markdown("Caracteres, palavras, laudas e tempo de leitura, e a comparação com limites de anúncios e redes sociais.")
st.caption(
    ":material/lock: O texto é analisado aqui mesmo no app: não é guardado nem repassado a outros sites."
)

st.text_area(
    "Texto",
    key="ct_texto",
    height=200,
    max_chars=MAX_CARACTERES,
    placeholder="Cole aqui o texto…",
    persist_state="session",
)
st.caption("A contagem atualiza quando você clica fora da caixa.")
campo_de_arquivo("ct_texto", MAX_CARACTERES)

texto = preparar(st.session_state.get("ct_texto") or "")
c = contar(texto)

with st.container(horizontal=True):
    st.metric("Caracteres", numero_br(c.caracteres), help="Com espaços, como no Word. Quebras de linha não contam.", border=True)
    st.metric("Sem espaços", numero_br(c.sem_espacos), border=True)
    st.metric("Palavras", numero_br(c.palavras), border=True)
    st.metric("Parágrafos", numero_br(c.paragrafos), border=True)

st.subheader("Laudas e tempo")
tamanho = st.segmented_control(
    "Tamanho da lauda",
    TAMANHOS_DE_LAUDA,
    format_func=lambda n: f"{numero_br(n)} caracteres",
    default=TAMANHOS_DE_LAUDA[0],
    required=True,
    key="ct_lauda",
    persist_state="session",
    help="Não há lauda oficial; estes são os tamanhos mais usados (caracteres com espaços).",
)
laudas = c.laudas(tamanho or TAMANHOS_DE_LAUDA[0])
with st.container(horizontal=True):
    st.metric("Laudas", numero_br(laudas, 2), help=f"Arredondando para cima: {math.ceil(laudas)}.", border=True)
    st.metric(
        "Leitura", duracao(c.leitura_s),
        help=f"Leitura silenciosa, cerca de {PALAVRAS_POR_MINUTO_LEITURA} palavras por minuto.", border=True,
    )
    st.metric(
        "Em voz alta", duracao(c.fala_s),
        help=f"Ritmo de locução, cerca de {PALAVRAS_POR_MINUTO_FALA} palavras por minuto.", border=True,
    )
    st.metric("Frases", numero_br(c.frases), help="Estimativa: abreviaturas com ponto podem contar a mais.", border=True)

_limites(texto, c.caracteres)
_sms(texto)
_repeticoes(texto)
