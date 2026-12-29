# Mesa de Revisão

App web (Python + Streamlit) com quatro ferramentas, pensado para uso no computador (os ajustes de cada ferramenta ficam na barra lateral). Para quem vai usar o app, o guia completo, em linguagem simples, está em [docs/GUIA.md](docs/GUIA.md) e também na aba **Guia** do próprio app.

- **Busca**: digite uma palavra ou expressão e veja, lado a lado, o que dizem o VOLP da ABL, o Priberam, o Michaelis, o Aulete, o dicionário de sinônimos do Dicio, os manuais de redação do Estadão, do Senado, da Câmara e da Presidência da República, o Blog da Dad Squarisi e o Merriam-Webster (inglês). Cada fonte mostra trechos curtos num cartão com a cor do seu grupo (ortografia, dicionários, sinônimos, estilo, inglês), o link "Abrir na fonte" e um botão "Citar" com a referência no estilo da ABNT.
- **Consistência**: cole um texto ou envie vários arquivos da mesma publicação e veja o que foi escrito de mais de um jeito: nomes (Petrobras/Petrobrás), hífen (e-mail/email), maiúsculas (Presidente/presidente), siglas (usada antes de apresentada, Ibama/IBAMA, plural com apóstrofo), abreviações (nº/n°), números, valores, datas, horas, unidades de medida, títulos e legendas (numeração, rótulos, figuras citadas sem legenda). Cada cliente, editora ou projeto pode ter um glossário próprio (forma adotada e formas a evitar), editado na tela e exportado em .csv. Na mesma passada, aponta os deslizes de escrita (o antigo Pente-fino): digitação, pontuação, grafia anterior ao Acordo de 1990, redundâncias, palavras repetidas, aspas e parênteses sem par (abertos e não fechados, ou cruzados), aspas e travessões, espaços. Cada deslize vem com a explicação, a troca sugerida e um atalho para conferir o termo na Busca, e o texto pode ser visto marcado ou já corrigido.
- **Legibilidade**: escolha o público (didático por faixa etária, publicitário, editorial, técnico) e veja frases e parágrafos longos, palavras longas, voz passiva, orações encadeadas, jargão, densidade informacional e o índice de Flesch adaptado ao português, com as limitações explicadas na própria página.
- **Contador**: caracteres com e sem espaços, palavras, laudas (2.100, 1.800, 1.400 ou 1.250 caracteres), tempo de leitura e de locução, limites de anúncios e redes sociais (inclusive uma peça por linha), SMS e palavras mais repetidas.

O texto colado na Consistência, na Legibilidade e no Contador é analisado no próprio app: não é guardado nem repassado a outros sites. Os glossários da Consistência ficam na pasta `dados/glossarios` do computador onde o app roda (fora do Git). A Busca envia às fontes apenas o termo pesquisado.

## Rodar no computador

Uma vez só, na pasta do projeto:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

Depois, sempre que quiser abrir o app:

```bash
.venv/bin/streamlit run app.py
```

O navegador abre em http://localhost:8501. Para parar, use `Ctrl+C` no terminal.

## Testes

```bash
.venv/bin/python -m pytest            # rápidos, sem internet (HTML salvo em tests/fixtures/)
.venv/bin/python -m pytest -m online  # ao vivo: consultam os sites de verdade
```

Os testes ao vivo servem para descobrir se algum site mudou de layout. Se um deles falhar com a internet normal, a fonte correspondente precisa de ajuste (veja [docs/FONTES.md](docs/FONTES.md)). Enquanto isso, o app não quebra: a fonte com problema mostra "indisponível agora" e o botão "Abrir na fonte".

## Chave do Merriam-Webster (opcional)

Sem chave, o Merriam-Webster aparece só como link. Para ver as definições dentro do app:

1. Crie a conta gratuita em https://dictionaryapi.com/register/index e escolha **Collegiate Dictionary**. O uso gratuito é não comercial, com até 1.000 consultas por dia.
2. No computador: copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e cole a chave em `MW_API_KEY`. Esse arquivo não vai para o GitHub (está no `.gitignore`).
3. Na nuvem: cole a mesma linha em *Settings > Secrets* do app (veja abaixo).

Nunca coloque a chave no código.

## Publicar (grátis) no Streamlit Community Cloud

1. Suba o projeto para um repositório no GitHub. Recomendo **privado**.
2. Em https://share.streamlit.io, entre com o GitHub, clique em *Create app*, escolha o repositório, a branch `main` e o arquivo `app.py`.
3. Em *Advanced settings > Secrets*, cole `MW_API_KEY = "sua-chave"` (se tiver a chave).
4. Para deixar o app só para quem você convidar: no app publicado, *Share* > digite o e-mail da pessoa > *Invite*. Ela entra com a conta Google ou com um link enviado por e-mail.
5. Teste no celular e no computador de quem vai usar.

Bom saber:

- Repositório privado gera um app privado. A conta gratuita permite **um** app privado por vez.
- O app "dorme" depois de 12 horas sem visitas. Na próxima visita, aparece um botão para acordá-lo, e leva cerca de um minuto.
- Algum site pode recusar consultas vindas dos servidores da nuvem, mesmo funcionando no seu computador. Nesse caso, aquela fonte mostra "indisponível agora" com o link para abrir no site.
- O Hugging Face Spaces, citado no plano como alternativa, não serve mais para isso. Desde abril de 2025 o Streamlit só roda lá pelo modelo Docker, e em 2026 houve relatos de que contas gratuitas não podem mais criar Spaces desse tipo.

## Como o projeto está organizado

```
app.py                 # entrada: menu com as páginas
paginas/               # uma tela por arquivo (busca, consistencia, legibilidade, contador, guia)
fontes/                # uma fonte de consulta por arquivo + registro em __init__.py
ferramentas/           # lógica das ferramentas (sem tela) e da leitura de .docx
utils/                 # internet (limite de 1 consulta/s por site), cache, texto, estilo
tests/                 # testes automáticos; fixtures/ guarda respostas reais dos sites
dicionarios/           # manuais de redação guardados no app (Senado, Câmara, Presidência)
docs/                  # guia de uso (GUIA.md), plano original e notas técnicas das fontes
```

**Nova ferramenta:** crie `paginas/minha_ferramenta.py` e acrescente uma linha em `PAGINAS`, no `app.py`. Se houver lógica que dê para testar sem tela, coloque-a em `ferramentas/`.

**Nova fonte:** crie `fontes/minha_fonte.py` com uma classe herdando de `Fonte` (copie `fontes/dad.py` como modelo) e acrescente-a à lista `FONTES` em `fontes/__init__.py`. Com `url_busca` ela já aparece como link; com `_consultar` passa a mostrar trechos.

**Novo erro frequente ou redundância nos deslizes de escrita (aba Consistência):** uma linha em `ERROS_FREQUENTES` ou `REDUNDANCIAS`, em `ferramentas/pente_fino.py`. Depois, um caso em `tests/test_ferramentas.py`.

## Limites conhecidos

| Fonte | O que o app mostra | Observação |
|---|---|---|
| ABL (VOLP) | Grafia oficial e classe gramatical | O link abre a página de busca; é preciso digitar o termo lá. Expressões (a fim de) não constam no VOLP. |
| Priberam | Até 5 acepções, locuções e notas | Usa a versão brasileira do site. |
| Michaelis | Até 5 acepções, expressões e etimologia | |
| Manual do Estadão | Verbetes de dúvidas, grafias, erros e crase | O manual on-line ainda usa a grafia anterior ao Acordo de 1990 (o app avisa). Não tem busca própria: o app lê as páginas por letra. |
| Manual do Senado | Verbetes do manual (edição 2023, guardada no app), com a página | Termos fora do manual são procurados no site. |
| Manuais da Câmara e da Presidência | Verbetes do manual (guardado no app), com a página | Não usam internet. O link abre o PDF oficial na página do verbete. |
| Blog da Dad | Até 3 posts, com o trecho onde o termo aparece | Posts republicados aparecem uma vez só. |
| Merriam-Webster | Definições em inglês | Precisa da chave gratuita. O site recusa acesso automático; o app usa a API oficial. |

O app consulta cada site no máximo uma vez por segundo, guarda as respostas por 24 horas e mostra só trechos curtos, sempre com o nome da fonte e o link.
