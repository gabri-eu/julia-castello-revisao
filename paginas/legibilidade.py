"""Página: Legibilidade.

Avalia se o texto está adequado ao público: frases e parágrafos, vocabulário,
voz passiva, orações encadeadas, jargão, densidade e o índice de Flesch adaptado.
A lógica fica em ferramentas/legibilidade.py.
"""

from __future__ import annotations

import html
from dataclasses import replace

import streamlit as st

from ferramentas.contador import numero_br, preparar
from ferramentas.legibilidade import (
    PERFIS,
    Analise,
    Perfil,
    analisar,
    avaliar,
    frases_encadeadas,
    frases_longas,
    paragrafos_longos,
)
from ferramentas.pente_fino import numero_do_paragrafo
from utils.ui import campo_de_arquivo

MAX_CARACTERES = 300_000
MAX_POR_LISTA = 40

EXEMPLO = (
    "Comunicamos a todos os colaboradores que, em virtude da necessidade de otimização dos "
    "processos internos, foi decidido pela diretoria que o novo sistema de gestão, o qual será "
    "disponibilizado a partir do próximo mês, deverá ser utilizado por todas as áreas, inclusive "
    "por aquelas que ainda não receberam o treinamento que está previsto no cronograma.\n\n"
    "Outrossim, cumpre salientar que o feedback das equipes será fundamental para que possamos "
    "alavancar os resultados.\n\n"
    "O sistema é simples. Cada área terá um responsável. Ele vai tirar dúvidas e ajudar quem precisar. "
    "O treinamento começa na segunda-feira, às 9h, na sala de reuniões do segundo andar. "
    "Quem não puder ir pode assistir à gravação depois."
)

_AJUSTAVEIS = {
    "media_frase": ("Palavras por frase (média)", 5, 60),
    "frase_longa": ("Frase longa a partir de (palavras)", 8, 100),
    "paragrafo_longo": ("Parágrafo longo a partir de (palavras)", 20, 400),
    "flesch_minimo": ("Índice de Flesch mínimo", 0, 100),
}


def _usar_exemplo() -> None:
    st.session_state["lg_texto"] = EXEMPLO


def _barra_lateral() -> tuple[Perfil, tuple[str, ...]]:
    st.session_state.setdefault("lg_perfil", "editorial")
    with st.sidebar:
        st.markdown("#### Público")
        escolha = st.radio(
            "Público",
            list(PERFIS),
            format_func=lambda chave: PERFIS[chave].nome,
            key="lg_perfil",
            persist_state="session",
            label_visibility="collapsed",
        )
        perfil = PERFIS[escolha or "editorial"]
        st.caption(perfil.descricao)

        with st.expander("Ajustar as metas"):
            ajustes = {}
            for campo, (rotulo, minimo, maximo) in _AJUSTAVEIS.items():
                ajustes[campo] = int(
                    st.number_input(
                        rotulo, min_value=minimo, max_value=maximo, value=getattr(perfil, campo),
                        key=f"lg_{escolha}_{campo}",
                    )
                )
            st.caption("Valem só para este público e só até fechar o app.")
        perfil = replace(perfil, **ajustes)

        st.markdown("#### Termos técnicos")
        termos = st.text_area(
            "Termos a vigiar, um por linha",
            key="lg_termos",
            height=110,
            persist_state="session",
            placeholder="Ex.: fotossíntese\nmitocôndria",
            help="Termos que o público pode não conhecer. Eles entram na contagem de jargão, "
            "junto com a lista de burocratês e corporativês do app.",
        )
    return perfil, tuple(t for t in (termos or "").split("\n") if t.strip())


# --- Texto marcado ------------------------------------------------------------------------


def _marcas_da_frase(analise: Analise, inicio: int, fim: int, passivas) -> list[tuple[int, int, str]]:
    marcas = [(i, f, "lg-passiva") for i, f in passivas]
    for j in analise.jargao:
        marcas += [(i, f, "lg-jargao") for i, f in j.posicoes if inicio <= i and f <= fim]
    marcas.sort()
    sem_sobrepor, ultimo = [], inicio
    for i, f, classe in marcas:
        if i >= ultimo:
            sem_sobrepor.append((i, f, classe))
            ultimo = f
    return sem_sobrepor


def _frase_html(analise: Analise, inicio: int, fim: int, passivas) -> str:
    texto, partes, pos = analise.texto, [], inicio
    for i, f, classe in _marcas_da_frase(analise, inicio, fim, passivas):
        partes.append(html.escape(texto[pos:i]))
        partes.append(f'<mark class="{classe}">{html.escape(texto[i:f])}</mark>')
        pos = f
    partes.append(html.escape(texto[pos:fim]))
    return "".join(partes)


def _texto_marcado(analise: Analise, perfil: Perfil) -> str:
    texto, partes, pos = analise.texto, [], 0
    for paragrafo in analise.paragrafos:
        for frase in paragrafo.frases:
            partes.append(html.escape(texto[pos:frase.inicio]))
            classe = ""
            if not paragrafo.titulo:
                if frase.palavras > perfil.frase_longa:
                    classe = "lg-longa"
                elif frase.palavras > perfil.media_frase:
                    classe = "lg-atencao"
            dica = f"{frase.palavras} palavras"
            partes.append(
                f'<span class="{classe}" title="{dica}">'
                f"{_frase_html(analise, frase.inicio, frase.fim, frase.passivas)}</span>"
            )
            pos = frase.fim
    partes.append(html.escape(texto[pos:]))
    return f'<div class="pf-texto">{"".join(partes)}</div>'


# --- Listas de trechos --------------------------------------------------------------------


def _item(analise: Analise, inicio: int, fim: int, nota: str, passivas=()) -> str:
    paragrafo = numero_do_paragrafo(analise.texto, inicio)
    return (
        f'<li><span class="pf-par">§ {paragrafo}</span>'
        f'<span class="pf-contexto">{_frase_html(analise, inicio, fim, passivas)}</span>'
        f'<span class="pf-msg">{html.escape(nota)}</span></li>'
    )


def _lista(itens: list[str]) -> None:
    resto = len(itens) - MAX_POR_LISTA
    corpo = "".join(itens[:MAX_POR_LISTA])
    if resto > 0:
        corpo += f'<li><span class="pf-msg">… e mais {resto} (veja na aba “Texto marcado”).</span></li>'
    st.html(f'<ul class="pf-lista">{corpo}</ul>')


def _trechos(analise: Analise, perfil: Perfil) -> None:
    longas = frases_longas(analise, perfil)
    encadeadas = frases_encadeadas(analise, perfil)
    passivas = analise.frases_na_passiva
    paragrafos = paragrafos_longos(analise, perfil)
    if not (longas or encadeadas or passivas or analise.jargao or paragrafos):
        st.success("Nenhum trecho passou das metas deste público.", icon=":material/task_alt:")
        return

    if longas:
        with st.expander(f"Frases longas · {len(longas)}", expanded=True):
            st.caption(f"Acima de {perfil.frase_longa} palavras. Vale dividir em duas ou mais frases.")
            _lista([_item(analise, f.inicio, f.fim, f"{f.palavras} palavras") for f in longas])
    if encadeadas:
        with st.expander(f"Orações encadeadas · {len(encadeadas)}"):
            st.caption(
                f"Frases com {perfil.conectivos_por_frase} ou mais conectivos de subordinação "
                "(que, onde, o qual, embora...). É uma estimativa: “mais do que” também conta."
            )
            _lista([
                _item(analise, f.inicio, f.fim, f"{len(f.conectivos)} conectivos · {f.palavras} palavras")
                for f in encadeadas
            ])
    if passivas:
        with st.expander(f"Voz passiva · {len(passivas)}"):
            st.caption(
                "“Ser” + particípio, sublinhado. Confira: às vezes é adjetivo (“é casado”), "
                "e às vezes a passiva é a melhor escolha (quando quem age não importa)."
            )
            _lista([_item(analise, f.inicio, f.fim, "", f.passivas) for f in passivas])
    if analise.jargao:
        with st.expander(f"Jargão e termos técnicos · {analise.ocorrencias_de_jargao}"):
            if perfil.jargao_tolerado:
                st.caption("Para leitor especializado, termos técnicos são esperados: a lista é só para conferir.")
            linhas = "".join(
                f"<li><b>{html.escape(j.termo)}</b> · {len(j.posicoes)}×"
                f'<span class="pf-msg">{html.escape(j.grupo)}</span></li>'
                for j in analise.jargao
            )
            st.html(f'<ul class="pf-lista">{linhas}</ul>')
    if paragrafos:
        with st.expander(f"Parágrafos longos · {len(paragrafos)}"):
            st.caption(f"Acima de {perfil.paragrafo_longo} palavras.")
            itens = []
            for p in paragrafos:
                primeira = p.frases[0]
                itens.append(
                    _item(analise, primeira.inicio, primeira.fim,
                          f"{p.palavras} palavras em {len(p.frases)} frase(s) · início do parágrafo")
                )
            _lista(itens)


def _sobre() -> None:
    st.markdown(
        """
**Índice de Flesch adaptado ao português.** Fórmula de Martins, Ghiraldelo, Nunes e
Oliveira Jr. (ICMC-USP, 1996), que ajustou o índice de Flesch a textos em português:

`248,835 − 1,015 × (palavras por frase) − 84,6 × (sílabas por palavra)`

| Índice | Leitura | Costuma corresponder a |
|---|---|---|
| 75 a 100 | Muito fácil | anos iniciais do ensino fundamental |
| 50 a 75 | Fácil | anos finais do ensino fundamental |
| 25 a 50 | Difícil | ensino médio e superior |
| abaixo de 25 | Muito difícil | textos acadêmicos e especializados |

**Limitações, que valem para todos os indicadores:**

- O índice só mede o tamanho das frases e das palavras. Não sabe se as palavras são
  conhecidas do leitor, se o texto é coerente, se o assunto é familiar ou se o layout ajuda.
  Uma frase curta pode ser obscura, e uma longa, perfeitamente clara.
- Foi calibrado com livros didáticos. Em poesia, publicidade, listas e diálogos, o número
  serve só de comparação entre versões do mesmo texto.
- As sílabas são contadas por regra, não por dicionário: há pequenos desvios
  (“constituição” sai com 4, não 5). As frases são separadas pelos pontos, então
  abreviaturas raras podem cortar uma frase ao meio.
- Em textos curtos (menos de 100 palavras), cada frase pesa muito e os números oscilam.
- Voz passiva, orações encadeadas e jargão são localizados por padrões de palavras,
  não por análise gramatical: são pistas para a leitura, não veredictos.
- As metas de cada público são referências práticas deste app, não normas.
  Ajuste-as na barra lateral conforme o projeto.
"""
    )


# --- Resultado ----------------------------------------------------------------------------


def _mostrar_resultado(analise: Analise, perfil: Perfil) -> None:
    if not analise.frases:
        st.info("Não encontrei frases para analisar: o texto parece ter só títulos ou itens de lista.")
        return
    indicadores = avaliar(analise, perfil)
    avaliados = [i for i in indicadores if i.dentro is not None]
    fora = [i for i in avaliados if not i.dentro]
    if fora:
        st.markdown(
            f"**{len(fora)} de {len(avaliados)} indicadores pedem atenção** para o público "
            f"“{perfil.nome}”: {'; '.join(i.nome for i in fora)}."
        )
    else:
        st.success(f"Dentro das metas para o público “{perfil.nome}”.", icon=":material/task_alt:")
    if analise.palavras < 100:
        st.caption(":material/info: Texto curto (menos de 100 palavras): os números oscilam muito.")

    with st.container(horizontal=True):
        flesch = indicadores[0]
        st.metric("Índice de Flesch", flesch.valor, help=flesch.explicacao, border=True)
        st.metric("Palavras por frase", numero_br(analise.palavras_por_frase, 1), border=True)
        st.metric("Frases", numero_br(len(analise.frases)), border=True)
        st.metric("Palavras", numero_br(analise.palavras), border=True,
                  help="Sem contar títulos e itens de lista sem ponto final.")

    tabela = [
        {
            "Indicador": i.nome,
            "No texto": i.valor,
            "Meta para o público": i.referencia,
            "": "—" if i.dentro is None else ("✓" if i.dentro else "▲ atenção"),
            "O que mede": i.explicacao,
        }
        for i in indicadores
    ]
    st.dataframe(
        tabela,
        hide_index=True,
        column_config={"O que mede": st.column_config.TextColumn(width="large")},
    )
    if analise.titulos:
        st.caption(f"{analise.titulos} linha(s) curta(s) sem ponto final (títulos, itens de lista) ficaram fora das médias.")

    aba_trechos, aba_texto, aba_sobre = st.tabs(["Trechos para revisar", "Texto marcado", "Sobre os índices"])
    with aba_trechos:
        _trechos(analise, perfil)
    with aba_texto:
        st.html(
            '<div class="pf-legenda">'
            '<span class="pf-chip lg-atencao">acima da média do público</span>'
            '<span class="pf-chip lg-longa">frase longa</span>'
            '<span class="pf-chip"><mark class="lg-passiva">voz passiva</mark></span>'
            '<span class="pf-chip"><mark class="lg-jargao">jargão</mark></span></div>'
        )
        st.caption("Passe o mouse sobre uma frase para ver quantas palavras ela tem.")
        st.html(_texto_marcado(analise, perfil))
    with aba_sobre:
        _sobre()


# --- Página ------------------------------------------------------------------------------

perfil, termos = _barra_lateral()

st.title("Legibilidade")
st.markdown(
    "Veja se o texto está adequado ao público: tamanho das frases e dos parágrafos, "
    "vocabulário, voz passiva, orações encadeadas, jargão e o índice de Flesch adaptado ao português."
)
st.caption(
    ":material/lock: O texto é analisado aqui mesmo no app: não é guardado nem repassado a outros sites."
)

with st.form("form_legibilidade", border=False):
    st.text_area(
        "Texto",
        key="lg_texto",
        height=220,
        max_chars=MAX_CARACTERES,
        placeholder="Cole aqui o texto…",
        persist_state="session",
    )
    st.form_submit_button("Analisar", type="primary", icon=":material/insights:")

campo_de_arquivo("lg_texto", MAX_CARACTERES)

texto = preparar(st.session_state.get("lg_texto") or "")
if not texto.strip():
    st.caption("Quer ver como funciona?")
    st.button("Usar um texto de exemplo", on_click=_usar_exemplo, icon=":material/description:")
else:
    _mostrar_resultado(analisar(texto, termos), perfil)
