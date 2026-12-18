# Plano: Busca integrada de vocabulário para revisão de texto

Para executar com o Claude Code. Cole a seção "Prompt inicial" no Claude Code e deixe ele seguir as fases, uma por vez.

## 1. Objetivo

App web simples (Python + Streamlit), hospedado de graça, onde a usuária (revisora de texto):
1. digita uma palavra ou expressão;
2. marca quais fontes quer consultar;
3. vê o resultado separado por fonte, com link para abrir a página original.

## 2. Fontes

| id | Fonte | Tipo | URL base |
|---|---|---|---|
| abl | ABL, Vocabulário Ortográfico (VOLP) | ortografia | https://www.academia.org.br/nossa-lingua/busca-no-vocabulario |
| estadao | Manual de Redação do Estadão | estilo | https://www.estadao.com.br/manualredacao/ |
| senado | Manual de Comunicação do Senado | estilo | https://www12.senado.leg.br/manualdecomunicacao |
| dad | Blog da Dad Squarisi (Correio Braziliense) | dúvidas de uso | https://blogs.correiobraziliense.com.br/dad/ |
| michaelis | Michaelis | dicionário | https://michaelis.uol.com.br/ |
| priberam | Priberam | dicionário | https://dicionario.priberam.org/ |
| mw | Merriam-Webster | dicionário (inglês) | https://www.merriam-webster.com/ |

Achados da checagem prévia (devem ser confirmados pelo Claude Code, com o navegador/DevTools ou testes reais):
- Priberam: padrão de URL `https://dicionario.priberam.org/<palavra>`. É o mais simples.
- ABL: a página monta os resultados com JavaScript (provável chamada AJAX). Não há URL de resultado óbvia. É preciso descobrir o endpoint real (aba Network do navegador).
- Blog da Dad: é WordPress. Testar a busca `?s=termo` e, se existir, `/wp-json/wp/v2/posts?search=termo`.
- Merriam-Webster: existe API oficial (dictionaryapi.com). Verificar se o plano gratuito serve para uso não comercial; precisa de chave (guardar nos Secrets do Streamlit, nunca no código).
- Estadão, Senado e Michaelis: estrutura de busca não confirmada. Investigar. Estadão e Michaelis podem bloquear robôs.

## 3. Decisão de arquitetura (importante)

Nem toda fonte vai deixar o app ler o resultado automaticamente (bloqueio de robôs, JavaScript, termos de uso). Por isso cada fonte tem dois níveis:

- Nível 1, link direto: o app monta a URL de busca da fonte e mostra um botão "Abrir na fonte". Funciona sempre.
- Nível 2, resultado dentro do app: o app busca a página, extrai um trecho (definição, regra, post) e mostra por fonte.

Regra: se o Nível 2 falhar (erro, bloqueio, vazio, tempo esgotado), o app mostra o Nível 1 com um aviso curto. Uma fonte com problema nunca derruba as outras.

## 4. Estrutura do projeto

```
busca-vocabulario/
  app.py                  # interface Streamlit
  fontes/
    __init__.py           # registro: lista de todas as fontes
    base.py               # classe base e tipo Resultado
    priberam.py
    mw.py
    dad.py
    senado.py
    michaelis.py
    estadao.py
    abl.py
  utils/
    http.py               # requests com User-Agent, timeout, tentativas
    texto.py              # normalização (acentos, minúsculas, espaços)
  tests/
    test_fontes.py        # testes com HTML salvo (sem internet)
    fixtures/             # HTML de exemplo de cada fonte
  requirements.txt
  README.md
  .streamlit/secrets.toml.example
```

Contrato de cada fonte (`base.py`):
- `id`, `nome`, `tipo`
- `url_busca(termo) -> str` (Nível 1)
- `buscar(termo) -> Resultado` (Nível 2)
- `Resultado`: `status` ("ok", "sem_resultado", "erro", "so_link"), `itens` (lista de título + trecho + url), `url_busca`, `mensagem`

## 5. Interface (app.py)

- Título e campo de texto para o termo.
- Barra lateral com uma caixa de seleção por fonte, agrupadas por tipo (ortografia, estilo, dicionários, inglês). Botões "marcar todas" e "limpar". Lembrar a seleção durante a sessão (`st.session_state`).
- Botão "Buscar" (ou Enter).
- Resultado: um bloco (`st.expander`, aberto) por fonte marcada, na ordem escolhida, com nome, status, até 3 itens com trecho e botão "Abrir na fonte".
- Buscas em paralelo (`ThreadPoolExecutor`, timeout de uns 8 s por fonte) e barra de progresso.
- Cache (`st.cache_data`, TTL de 24 h) por par fonte + termo.
- Tudo em português do Brasil. Visual limpo e legível (a usuária lê muito).

## 6. Fases

### Fase 0: esqueleto e links (MVP útil em um dia)
1. Criar a estrutura, `requirements.txt` (streamlit, requests, beautifulsoup4, lxml) e ambiente virtual.
2. Implementar a classe base e as 7 fontes só com Nível 1 (links).
3. Montar a interface completa com seleção de fontes e blocos por fonte.
4. Rodar local: `streamlit run app.py`.
Aceite: digitar "exceção", marcar 3 fontes e ver 3 blocos com links que abrem a busca correta.

### Fase 1: fontes fáceis (Nível 2)
Ordem: Priberam, Merriam-Webster (API), Blog da Dad (WordPress). Para cada uma: inspecionar a resposta real, salvar HTML de exemplo em `tests/fixtures/`, escrever o parser, escrever teste.
Aceite: três fontes mostrando definição/trecho dentro do app, com fallback funcionando quando a internet falha.

### Fase 2: fontes médias
Senado, Michaelis, Estadão. Investigar o formato da busca; se bloquearem, deixar em Nível 1 e documentar no README.

### Fase 3: ABL (VOLP)
Descobrir o endpoint AJAX pelo DevTools. Se for estável e simples (JSON), implementar. Se exigir navegador de verdade, manter em Nível 1 (não usar Playwright/Selenium no Streamlit gratuito).

### Fase 4: qualidade
- Normalização do termo (aceitar com/sem acento, maiúsculas).
- Mensagens de erro claras por fonte.
- Cache e limite de requisições (no máximo 1 por segundo por site).
- Testes rodando com `pytest`.
- README com instruções.

### Fase 5: publicação
1. Criar repositório no GitHub (público ou privado).
2. Em share.streamlit.io, conectar o repositório e apontar para `app.py`.
3. Colocar chaves (ex.: Merriam-Webster) em Settings, Secrets.
4. Testar no celular e no computador da usuária.
Observação: no plano gratuito o app "dorme" após alguns dias sem uso e demora um pouco para acordar. Alternativa gratuita: Hugging Face Spaces (verificar se o SDK Streamlit ainda é suportado).

## 7. Riscos e cuidados

- Bloqueio por IP: sites podem recusar os servidores do Streamlit Cloud mesmo funcionando no seu computador. Testar sempre depois de publicar. O fallback por link resolve.
- Termos de uso e direitos autorais: mostrar só trechos curtos, sempre com link e nome da fonte; não copiar bases inteiras; respeitar robots.txt e limitar a frequência. Se uma fonte proibir, fica só com o link.
- Mudança de layout: sites mudam e o parser quebra. Por isso os testes com HTML salvo e a mensagem de "fonte indisponível" em vez de erro.
- Chaves de API: só em Secrets, nunca no GitHub.

## 8. Ideias para depois (não fazer agora)

- Histórico de buscas e favoritos.
- Grupos salvos de fontes ("só estilo", "só dicionários").
- Fontes extras (VOLP em PDF, Houaiss, dicionário de sinônimos, Google Books Ngram para frequência de uso).
- Busca por várias palavras de uma vez (lista colada).

## 9. Prompt inicial para o Claude Code

```
Leia o arquivo PLANO_busca_vocabulario.md. Sou iniciante em programação, então explique cada passo e cada comando que eu devo rodar, em texto simples. Comece pela Fase 0: crie a estrutura do projeto, o ambiente virtual, o requirements.txt e o app Streamlit com as 7 fontes apenas com links de busca. Antes de codar, me diga em poucas linhas o que vai criar. Ao terminar, me diga exatamente como rodar e testar. Não avance para a Fase 1 até eu confirmar que a Fase 0 funcionou.
```

## 10. Situação (18/12/2026)

- Fases 0 a 4: concluídas. As 7 fontes têm Nível 2 (trecho dentro do app), com Nível 1 (link) como reserva quando a fonte falha. Detalhes técnicos de cada uma em `docs/FONTES.md`.
- A pasta do projeto é a raiz `julia_castello_revisao/` (não `busca-vocabulario/`). O app virou multipágina (`paginas/`) para crescer.
- Diferenças em relação ao plano: o cache é próprio (`utils/cache.py`) em vez de `st.cache_data`, porque funciona dentro das consultas em paralelo e guarda erros por só 2 minutos. O link da ABL não leva o termo (o site só busca por formulário).
- Ferramentas além do plano: botão "Citar" (referência ABNT) em cada resultado, Pente-fino (revisão automática de digitação, pontuação, grafia anterior ao Acordo e redundâncias) e Contador (caracteres, laudas, limites de plataformas, SMS).
- Fase 5: o projeto está pronto para publicar (passo a passo no README). Falta criar o repositório no GitHub, conectar no share.streamlit.io e testar nos aparelhos de quem vai usar. O Hugging Face Spaces deixou de ser alternativa gratuita simples (veja o README).
- Testes: `pytest` (sem internet) e `pytest -m online` (sites reais).
