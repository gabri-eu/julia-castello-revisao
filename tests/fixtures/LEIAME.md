# Fixtures dos testes

Respostas das fontes salvas para os testes rodarem **sem internet**. Se um site
mudar o layout e o leitor quebrar, salve uma resposta nova aqui e ajuste o teste.

| Arquivo | Origem |
|---|---|
| `priberam_*.html` | Recorte real de dicionario.priberam.org/pt-br (dez/2026), só a área `#resultados`. |
| `dad_*.json` | Resposta real da API do WordPress do Blog da Dad (dez/2026). |
| `michaelis_*.html` | Recorte real de michaelis.uol.com.br (dez/2026), só a área `#content`. |
| `senado_*.html` | Recorte real do Manual de Comunicação do Senado (dez/2026): busca e verbetes. |
| `estadao_*.html` | Recorte real do Manual de Redação do Estadão (dez/2026), só o `article.artigo`. |
| `aulete_*.html` | Recorte real de aulete.com.br (dez/2026), só a área `#definicao_verbete_homologado`. |
| `sinonimos_*.html` | Recorte real de sinonimos.com.br (dez/2026), só o `div.content-card`. |
| `abl_*.json` | Resposta real do endpoint do VOLP da ABL (dez/2026). |
| `mw_*.json`, `mw_*.txt` | **Montados** no formato da documentação oficial da API do Merriam-Webster (dictionaryapi.com/products/json); os textos "(definição ilustrativa …)" são de mentira. Com uma chave configurada, dá para trocar por respostas reais. |
