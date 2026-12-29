"""Página: Consistência.

Verifica se um texto, ou vários materiais da mesma publicação, escreve as mesmas
coisas do mesmo jeito: nomes, maiúsculas, siglas, números, datas, unidades,
títulos e legendas, e o glossário do projeto. Na mesma passada, procura os
deslizes de escrita (digitação, pontuação, grafia antiga, redundâncias, espaços…),
cada um com a explicação e a troca sugerida.

A lógica fica em ferramentas/consistencia.py (variações) e ferramentas/pente_fino.py (deslizes).
"""

from __future__ import annotations

import csv
import html
import io
from collections import Counter

import pandas as pd
import streamlit as st

from ferramentas.arquivos import ArquivoInvalido, texto_de_arquivo
from ferramentas.consistencia import (
    CATEGORIAS,
    COLUNAS,
    Achado,
    EntradaGlossario,
    Material,
    apagar_glossario,
    carregar_glossario,
    glossario_de_csv,
    glossario_de_linhas,
    glossario_para_csv,
    glossario_para_linhas,
    listar_glossarios,
    salvar_glossario,
    verificar,
)
from ferramentas import pente_fino as deslizes
from ferramentas.contador import preparar
from ferramentas.pente_fino import contexto, numero_do_paragrafo

MAX_CARACTERES = 300_000
MAX_FORMAS = 8
MAX_EXEMPLOS = 2
MAX_DESLIZES_POR_CATEGORIA = 60
# Deslizes em que vale mostrar a troca sugerida ao lado da explicação.
COM_TROCA_VISIVEL = {"frequentes", "acordo", "redundancias", "repeticao"}
SEM_GLOSSARIO = "Nenhum"
# Categorias em que faz sentido guardar a decisão no glossário.
COM_GLOSSARIO = {"grafia", "maiusculas", "termos"}

EXEMPLO = (
    "Relatório anual\n"
    "A Petrobras anunciou ontem novos investimentos. Segundo o Presidente da empresa, a Petrobrás "
    "vai investir R$ 10 milhões até 2027. O presidente do conselho confirmou o anúncio por e-mail.\n"
    "O Instituto Brasileiro do Meio Ambiente e dos Recursos Naturais Renováveis (Ibama) multou a "
    "empresa em R$10.000,00. Depois, o IBAMA recorreu, e as ONG's da região protestaram.\n"
    "A reunião foi marcada para 19/12/2026, às 14h, e a seguinte para 5/1/27, às 15:30. A estrada "
    "tem 120 km e o trecho novo, 30km. Foram contratados três engenheiros e 5 técnicos.\n"
    "Envie seu email para o setor. Os funcionários devem ler o manual antes de 1 de março.\n"
    "A idéia surgiu há dois anos atrás , quando a equipe decidiu repensar a auto-estima da "
    "marca.Foi uma surpresa inesperada para todos. Quem quizer participar deve se inscrever "
    "até o fim do mês (as vagas são limitadas.\n"
    "Figura 1 – Mapa da obra.\n"
    "Figura 3: Trecho novo\n"
    "Como mostra a Figura 2, o novo trecho reduz a viagem em 20 minutos."
)


def _usar_exemplo() -> None:
    st.session_state["cs_texto"] = EXEMPLO


# --- Barra lateral ----------------------------------------------------------------------


def _chave_categoria(categoria: str) -> str:
    return f"cs_cat_{categoria}"


def _chave_deslize(categoria: str) -> str:
    return f"cs_pf_{categoria}"


def _marcar(todas: bool) -> None:
    for categoria in CATEGORIAS:
        st.session_state[_chave_categoria(categoria)] = todas
    for categoria in deslizes.CATEGORIAS:
        st.session_state[_chave_deslize(categoria)] = todas


def _criar_glossario() -> None:
    nome = (st.session_state.get("cs_novo_nome") or "").strip()
    if not nome:
        return
    if nome not in listar_glossarios():
        salvar_glossario(nome, [])
    st.session_state["cs_glossario"] = nome
    st.session_state["cs_novo_nome"] = ""


def _barra_lateral() -> tuple[str, list[str], list[str]]:
    with st.sidebar:
        st.markdown("#### Glossário do projeto")
        opcoes = [SEM_GLOSSARIO, *listar_glossarios()]
        if st.session_state.get("cs_glossario") not in opcoes:
            st.session_state["cs_glossario"] = SEM_GLOSSARIO
        nome = st.selectbox(
            "Glossário", opcoes, key="cs_glossario", label_visibility="collapsed",
            help="Um glossário por cliente, editora ou projeto: as formas adotadas e as que devem ser evitadas.",
        )
        with st.expander("Criar glossário"):
            st.text_input("Nome do cliente ou projeto", key="cs_novo_nome", placeholder="Ex.: Editora Aurora")
            st.button("Criar", on_click=_criar_glossario, icon=":material/add:")

        st.markdown("#### O que verificar")
        col1, col2 = st.columns(2)
        col1.button("Marcar todas", on_click=_marcar, args=(True,), width="stretch", key="cs_todas")
        col2.button("Limpar", on_click=_marcar, args=(False,), width="stretch", key="cs_limpar")
        st.caption("Variações: o que aparece escrito de mais de um jeito")
        for categoria, rotulo in CATEGORIAS.items():
            st.session_state.setdefault(_chave_categoria(categoria), True)
            st.checkbox(rotulo, key=_chave_categoria(categoria), persist_state="session")
        st.caption("Deslizes de escrita: digitação, pontuação, grafia e estilo")
        for categoria, rotulo in deslizes.CATEGORIAS.items():
            st.session_state.setdefault(_chave_deslize(categoria), True)
            st.checkbox(rotulo, key=_chave_deslize(categoria), persist_state="session")
    escolhidas = [c for c in CATEGORIAS if st.session_state.get(_chave_categoria(c))]
    escolhidos_deslizes = [c for c in deslizes.CATEGORIAS if st.session_state.get(_chave_deslize(c))]
    return nome, escolhidas, escolhidos_deslizes


# --- Glossário ------------------------------------------------------------------------------


def _versao(nome: str) -> int:
    return st.session_state.setdefault("cs_versoes", {}).get(nome, 0)


def _recarregar_editor(nome: str) -> None:
    versoes = st.session_state.setdefault("cs_versoes", {})
    versoes[nome] = versoes.get(nome, 0) + 1


def _adicionar_ao_glossario(nome: str, entrada: EntradaGlossario) -> None:
    atuais = st.session_state.get("cs_glossario_atual") or carregar_glossario(nome)
    existentes = {e.preferida for e in atuais}
    if entrada.preferida in existentes:
        atuais = [
            EntradaGlossario(e.preferida, tuple(dict.fromkeys(e.evitar + entrada.evitar)), e.nota)
            if e.preferida == entrada.preferida else e
            for e in atuais
        ]
    else:
        atuais = [*atuais, entrada]
    salvar_glossario(nome, atuais)
    _recarregar_editor(nome)
    st.toast(f"“{entrada.preferida}” entrou no glossário {nome}.", icon=":material/bookmark_add:")


def _importar_csv(nome: str) -> None:
    arquivo = st.session_state.get(f"cs_csv_{nome}")
    if arquivo is None:
        return
    novas = glossario_de_csv(arquivo.getvalue())
    atuais = st.session_state.get("cs_glossario_atual") or carregar_glossario(nome)
    existentes = {e.preferida for e in atuais}
    salvar_glossario(nome, [*atuais, *(e for e in novas if e.preferida not in existentes)])
    _recarregar_editor(nome)


def _salvar(nome: str) -> None:
    salvar_glossario(nome, st.session_state.get("cs_glossario_atual") or [])
    _recarregar_editor(nome)
    st.toast(f"Glossário {nome} salvo.", icon=":material/save:")


def _apagar(nome: str) -> None:
    apagar_glossario(nome)
    st.session_state["cs_glossario"] = SEM_GLOSSARIO


def _editor_de_glossario(nome: str) -> list[EntradaGlossario]:
    """Tabela editável do glossário escolhido; devolve as entradas como estão na tela."""
    salvas = carregar_glossario(nome)
    with st.expander(f"Glossário: {nome} · {len(salvas)} {'termo' if len(salvas) == 1 else 'termos'}",
                     expanded=not salvas, icon=":material/menu_book:"):
        st.caption(
            "Uma linha por decisão: a forma adotada, as formas a evitar (separadas por vírgula) e, se quiser, "
            "uma observação que aparece no achado. Plurais simples (s, es) são reconhecidos sozinhos."
        )
        tabela = pd.DataFrame(glossario_para_linhas(salvas) or [], columns=list(COLUNAS))
        editada = st.data_editor(
            tabela,
            key=f"cs_editor_{nome}_{_versao(nome)}",
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                COLUNAS[0]: st.column_config.TextColumn(COLUNAS[0], help="A forma que o projeto adota.", width="medium"),
                COLUNAS[1]: st.column_config.TextColumn(
                    COLUNAS[1], help="Formas a evitar, separadas por vírgula.", width="large"
                ),
                COLUNAS[2]: st.column_config.TextColumn(COLUNAS[2], width="medium"),
            },
        )
        entradas = glossario_de_linhas(editada.to_dict("records"))
        st.session_state["cs_glossario_atual"] = entradas
        alterado = entradas != salvas
        with st.container(horizontal=True, gap="small"):
            st.button(
                "Salvar" if alterado else "Salvo", on_click=_salvar, args=(nome,), disabled=not alterado,
                type="primary" if alterado else "secondary", icon=":material/save:", key=f"cs_salvar_{nome}",
            )
            st.download_button(
                "Baixar .csv", glossario_para_csv(entradas), file_name=f"glossario-{nome}.csv",
                mime="text/csv", icon=":material/download:", on_click="ignore", key=f"cs_baixar_{nome}",
            )
            with st.popover("Apagar", icon=":material/delete:"):
                st.caption(f"Apagar o glossário {nome}? Baixe o .csv antes, se quiser guardar uma cópia.")
                st.button("Apagar de vez", on_click=_apagar, args=(nome,), key=f"cs_apagar_{nome}")
        st.file_uploader(
            "Trazer termos de um .csv (Use; Em vez de; Observação)", type=["csv"], key=f"cs_csv_{nome}",
            on_change=_importar_csv, args=(nome,),
            help="Planilha do Excel salva como .csv. As linhas novas entram no fim; as que já existem ficam como estão.",
        )
        if alterado:
            st.caption(":material/info: A verificação já usa a tabela como está; clique em Salvar para guardá-la.")
        st.caption(
            "O glossário fica guardado na pasta do app (dados/glossarios). Para levar a outro computador, "
            "use Baixar .csv e, lá, Trazer termos de um .csv."
        )
    return entradas


# --- Materiais ------------------------------------------------------------------------------


def _materiais() -> list[Material]:
    materiais = []
    texto = preparar(st.session_state.get("cs_texto") or "")
    if texto.strip():
        materiais.append(Material("Texto colado", texto))
    for arquivo in st.session_state.get("cs_arquivos") or []:
        try:
            conteudo = texto_de_arquivo(arquivo.name, arquivo.getvalue())
        except ArquivoInvalido as erro:
            st.warning(f"{arquivo.name}: {erro}", icon=":material/warning:")
            continue
        materiais.append(Material(arquivo.name, preparar(conteudo)[:MAX_CARACTERES]))
    return materiais


@st.cache_data(max_entries=8, show_spinner="Verificando…")
def _verificar(materiais: tuple[Material, ...], categorias: tuple[str, ...],
               glossario: tuple[EntradaGlossario, ...]) -> list[Achado]:
    return verificar(list(materiais), list(categorias), list(glossario))



@st.cache_data(max_entries=8, show_spinner="Procurando deslizes…")
def _revisar(textos: tuple[str, ...], categorias: tuple[str, ...]) -> list[list[deslizes.Achado]]:
    """Deslizes de escrita de cada material (uma lista por material, na mesma ordem)."""
    return [deslizes.revisar(texto, categorias) for texto in textos]


# --- Resultado: variações ---------------------------------------------------------------------


def _lugar(material: Material, inicio: int, varios: bool) -> str:
    paragrafo = numero_do_paragrafo(material.texto, inicio)
    return f"{material.nome} · § {paragrafo}" if varios else f"§ {paragrafo}"


def _onde(materiais: list[Material], o, varios: bool) -> str:
    return _lugar(materiais[o.material], o.inicio, varios)


def _achado_html(achado: Achado, materiais: list[Material]) -> str:
    varios = len(materiais) > 1
    sugestao = f" Sugestão: <b>{html.escape(achado.sugestao)}</b>." if achado.sugestao else ""
    itens = []
    for forma in achado.formas[:MAX_FORMAS]:
        exemplos = []
        for o in forma.ocorrencias[:MAX_EXEMPLOS]:
            antes, trecho, depois = contexto(materiais[o.material].texto, o, 36)
            exemplos.append(
                f'<span class="cs-exemplo"><span class="pf-par">{html.escape(_onde(materiais, o, varios))}</span>'
                f'<span class="pf-contexto">{html.escape(antes)}<mark class="cs-marca">{html.escape(trecho)}</mark>'
                f"{html.escape(depois)}</span></span>"
            )
        aviso = ' <span class="cs-aviso">não recomendada</span>' if forma.nao_recomendada else ""
        mais = forma.vezes - min(forma.vezes, MAX_EXEMPLOS)
        resto = f'<span class="pf-par">… e mais {mais}</span>' if mais else ""
        itens.append(
            f'<li><span class="cs-forma">{html.escape(forma.rotulo)}</span>'
            f' <span class="pf-par">{forma.vezes}×</span>{aviso}{"".join(exemplos)}{resto}</li>'
        )
    if len(achado.formas) > MAX_FORMAS:
        itens.append(f'<li><span class="pf-msg">… e mais {len(achado.formas) - MAX_FORMAS} formas.</span></li>')
    return (
        f'<div class="cs-achado"><div class="cs-titulo">{html.escape(achado.titulo)}</div>'
        f'<div class="pf-msg">{html.escape(achado.mensagem)}{sugestao}</div>'
        f'<ul class="pf-lista cs-formas">{"".join(itens)}</ul></div>'
    )


def _mostrar_variacoes(achados: list[Achado], materiais: list[Material], glossario: str) -> None:
    if glossario == SEM_GLOSSARIO:
        st.caption(":material/bookmark: Escolha ou crie um glossário na barra lateral para guardar as decisões e reaplicá-las.")
    for categoria, rotulo in CATEGORIAS.items():
        lista = [a for a in achados if a.categoria == categoria]
        if not lista:
            continue
        with st.expander(f"{rotulo} · {len(lista)}", expanded=len(lista) <= 6):
            for i, achado in enumerate(lista):
                st.html(_achado_html(achado, materiais))
                if glossario != SEM_GLOSSARIO and categoria in COM_GLOSSARIO and len(achado.formas) > 1:
                    entrada = EntradaGlossario(
                        achado.sugestao, tuple(f.rotulo for f in achado.formas if f.rotulo != achado.sugestao)
                    )
                    st.button(
                        f"Adotar “{achado.sugestao}” no glossário", key=f"cs_adotar_{categoria}_{i}",
                        on_click=_adicionar_ao_glossario, args=(glossario, entrada),
                        type="tertiary", icon=":material/bookmark_add:",
                    )


# --- Resultado: deslizes de escrita -------------------------------------------------------------


def _visivel(trecho: str, categoria: str) -> str:
    """Mostra espaços como · quando o deslize é sobre espaços."""
    if categoria in ("espacos", "aspas_tracos") or not trecho.strip():
        return trecho.replace(" ", "·").replace("\u00a0", "·").replace("\t", "→")
    return trecho


def _lista_de_deslizes(materiais: list[Material], itens: list[tuple[int, deslizes.Achado]]) -> str:
    varios = len(materiais) > 1
    linhas = []
    for indice, a in itens[:MAX_DESLIZES_POR_CATEGORIA]:
        material = materiais[indice]
        antes, trecho, depois = contexto(material.texto, a)
        troca = ""
        if a.categoria in COM_TROCA_VISIVEL and a.sugestao:
            troca = f" → <b>{html.escape(a.sugestao)}</b>"
        linhas.append(
            f'<li><span class="pf-par">{html.escape(_lugar(material, a.inicio, varios))}</span>'
            f'<span class="pf-contexto">{html.escape(antes)}'
            f'<mark class="pf-{a.categoria}">{html.escape(_visivel(trecho, a.categoria))}</mark>'
            f"{html.escape(depois)}</span>"
            f'<span class="pf-msg">{html.escape(a.mensagem)}{troca}</span></li>'
        )
    resto = len(itens) - MAX_DESLIZES_POR_CATEGORIA
    if resto > 0:
        linhas.append(f'<li><span class="pf-msg">… e mais {resto} (veja na aba “Texto marcado”).</span></li>')
    return f'<ul class="pf-lista">{"".join(linhas)}</ul>'


def _mostrar_deslizes(materiais: list[Material], revisados: list[list[deslizes.Achado]]) -> None:
    por_categoria: dict[str, list[tuple[int, deslizes.Achado]]] = {}
    for indice, lista in enumerate(revisados):
        for a in lista:
            por_categoria.setdefault(a.categoria, []).append((indice, a))
    for categoria, rotulo in deslizes.CATEGORIAS.items():
        itens = por_categoria.get(categoria)
        if not itens:
            continue
        with st.expander(f"{rotulo} · {len(itens)}", expanded=len(itens) <= 8):
            st.html(_lista_de_deslizes(materiais, itens))
            termos = list(dict.fromkeys(a.conferir for _, a in itens if a.conferir))[:12]
            if termos:
                st.caption("Conferir nas fontes:")
                with st.container(horizontal=True, gap="small"):
                    for termo in termos:
                        st.page_link(
                            "paginas/busca.py", label=termo, icon=":material/search:", query_params={"q": termo}
                        )


def _texto_marcado(texto: str, achados: list[deslizes.Achado]) -> str:
    partes, pos = [], 0
    for a in achados:
        partes.append(html.escape(texto[pos:a.inicio]))
        dica = a.mensagem + (f" → {a.sugestao}" if a.sugestao and a.sugestao.strip() else "")
        trecho = html.escape(_visivel(texto[a.inicio:a.fim], a.categoria))
        partes.append(f'<mark class="pf-{a.categoria}" title="{html.escape(dica)}">{trecho}</mark>')
        pos = a.fim
    partes.append(html.escape(texto[pos:]))
    return f'<div class="pf-texto">{"".join(partes)}</div>'


def _escolher_material(materiais: list[Material], revisados: list[list[deslizes.Achado]], chave: str) -> int:
    """Com vários materiais, pergunta qual mostrar (só os que têm deslizes)."""
    com_deslizes = [i for i, lista in enumerate(revisados) if lista]
    if len(com_deslizes) == 1:
        return com_deslizes[0]
    return st.selectbox(
        "Material", com_deslizes, format_func=lambda i: f"{materiais[i].nome} · {len(revisados[i])}", key=chave
    )


def _mostrar_texto_marcado(materiais: list[Material], revisados: list[list[deslizes.Achado]]) -> None:
    indice = _escolher_material(materiais, revisados, "cs_marcado_material")
    st.caption("Os deslizes de escrita aparecem destacados. Passe o mouse sobre um trecho para ver a explicação.")
    st.html(_texto_marcado(materiais[indice].texto, revisados[indice]))


def _mostrar_texto_corrigido(materiais: list[Material], revisados: list[list[deslizes.Achado]]) -> None:
    indice = _escolher_material(materiais, revisados, "cs_corrigido_material")
    material, achados = materiais[indice], revisados[indice]
    com_troca = sum(1 for a in achados if a.sugestao is not None)
    st.caption(
        f"Texto com as {com_troca} trocas sugeridas para os deslizes de escrita. Os avisos sem troca "
        "(como parêntese sem par) e as variações ficam para você. Confira antes de usar."
    )
    corrigido = deslizes.corrigir(material.texto, achados)
    st.code(corrigido, language=None, wrap_lines=True, height=320)
    nome = "texto" if material.nome == "Texto colado" else material.nome.rsplit(".", 1)[0]
    st.download_button(
        "Baixar .txt",
        corrigido.encode("utf-8"),
        file_name=f"{nome}-corrigido.txt",
        mime="text/plain",
        icon=":material/download:",
        on_click="ignore",
        key=f"cs_baixar_corrigido_{indice}",
    )


# --- Resultado: tudo junto ------------------------------------------------------------------------


def _relatorio_csv(achados: list[Achado], revisados: list[list[deslizes.Achado]],
                   materiais: list[Material]) -> bytes:
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["Categoria", "Achado", "Forma", "Vezes", "Material", "Parágrafo", "Trecho", "Sugestão"])
    for a in achados:
        for f in a.formas:
            for o in f.ocorrencias:
                material = materiais[o.material]
                antes, trecho, depois = contexto(material.texto, o, 40)
                escritor.writerow([
                    CATEGORIAS[a.categoria], a.titulo, f.rotulo, f.vezes, material.nome,
                    numero_do_paragrafo(material.texto, o.inicio), f"{antes}[{trecho}]{depois}", a.sugestao,
                ])
    for indice, lista in enumerate(revisados):
        material = materiais[indice]
        for a in lista:
            antes, trecho, depois = contexto(material.texto, a, 40)
            escritor.writerow([
                deslizes.CATEGORIAS[a.categoria], a.mensagem, trecho, 1, material.nome,
                numero_do_paragrafo(material.texto, a.inicio), f"{antes}[{trecho}]{depois}", a.sugestao or "",
            ])
    return saida.getvalue().encode("utf-8-sig")


def _mostrar_resultado(achados: list[Achado], revisados: list[list[deslizes.Achado]],
                       materiais: list[Material], glossario: str) -> None:
    total_deslizes = sum(len(lista) for lista in revisados)
    total = len(achados) + total_deslizes
    if not total:
        st.success("Nada encontrado nas verificações marcadas.", icon=":material/task_alt:")
        return

    contagem = Counter(a.categoria for a in achados)
    contagem_deslizes = Counter(a.categoria for lista in revisados for a in lista)
    chips = "".join(
        f'<span class="pf-chip ct-palavra">{html.escape(CATEGORIAS[c])} · {contagem[c]}</span>'
        for c in CATEGORIAS if contagem[c]
    ) + "".join(
        f'<span class="pf-chip pf-{c}">{html.escape(deslizes.CATEGORIAS[c])} · {contagem_deslizes[c]}</span>'
        for c in deslizes.CATEGORIAS if contagem_deslizes[c]
    )
    st.markdown(f"**{total} {'ponto' if total == 1 else 'pontos'} para conferir**")
    st.html(f'<div class="pf-legenda">{chips}</div>')

    if total_deslizes:
        aba_lista, aba_texto, aba_corrigido = st.tabs(["Lista", "Texto marcado", "Texto corrigido"])
    else:
        aba_lista, aba_texto, aba_corrigido = st.container(), None, None

    with aba_lista:
        if achados:
            st.markdown("##### Variações")
            _mostrar_variacoes(achados, materiais, glossario)
        if total_deslizes:
            st.markdown("##### Deslizes de escrita")
            _mostrar_deslizes(materiais, revisados)
        st.download_button(
            "Baixar relatório (.csv)", _relatorio_csv(achados, revisados, materiais), file_name="consistencia.csv",
            mime="text/csv", icon=":material/download:", on_click="ignore",
        )
    if aba_texto is not None:
        with aba_texto:
            _mostrar_texto_marcado(materiais, revisados)
        with aba_corrigido:
            _mostrar_texto_corrigido(materiais, revisados)


# --- Página ------------------------------------------------------------------------------

glossario_escolhido, escolhidas, escolhidos_deslizes = _barra_lateral()

st.title("Consistência")
st.markdown(
    "Veja o que foi escrito de mais de um jeito ao longo do texto, ou entre os materiais da mesma "
    "publicação: nomes, maiúsculas, siglas, números, datas, unidades, títulos e legendas. "
    "Na mesma passada, o app aponta os deslizes de escrita (digitação, pontuação, grafia antiga, "
    "redundâncias, espaços), cada um com a explicação. Nada é trocado sem você ver."
)
st.caption(
    ":material/lock: O texto é analisado aqui mesmo no app: não é guardado nem repassado a outros sites."
)

with st.form("form_consistencia", border=False):
    st.text_area(
        "Texto",
        key="cs_texto",
        height=200,
        max_chars=MAX_CARACTERES,
        placeholder="Cole aqui o texto…",
        persist_state="session",
    )
    st.form_submit_button("Verificar", type="primary", icon=":material/rule:")

st.file_uploader(
    "Ou envie os arquivos da publicação (.docx ou .txt): capítulos, peças, legendas…",
    type=["docx", "txt"],
    accept_multiple_files=True,
    key="cs_arquivos",
    help="Cada arquivo é um material. A verificação compara todos entre si (e com o texto colado, se houver).",
)

glossario = _editor_de_glossario(glossario_escolhido) if glossario_escolhido != SEM_GLOSSARIO else []

materiais = _materiais()
if not materiais:
    st.caption("Quer ver como funciona?")
    st.button("Usar um texto de exemplo", on_click=_usar_exemplo, icon=":material/description:")
elif not escolhidas and not escolhidos_deslizes:
    st.info("Marque pelo menos uma verificação na barra lateral.", icon=":material/info:")
else:
    if len(materiais) > 1:
        st.caption(f"Comparando {len(materiais)} materiais: {', '.join(m.nome for m in materiais)}.")
    # Sem nenhuma categoria marcada, verificar() faria todas: por isso o "if".
    achados = _verificar(tuple(materiais), tuple(escolhidas), tuple(glossario)) if escolhidas else []
    if escolhidos_deslizes:
        revisados = _revisar(tuple(m.texto for m in materiais), tuple(escolhidos_deslizes))
    else:
        revisados = [[] for _ in materiais]
    _mostrar_resultado(achados, revisados, materiais, glossario_escolhido)
