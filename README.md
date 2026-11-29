# Notícias Crawl4AI

O GitHub Actions executa a coleta diariamente às 6h e às 17h de Brasília em um runner público Ubuntu. Em **Actions → Coletar notícias**, use **Run workflow** para rodar sob demanda para refazer a pesquisa e gerar a edição. A mesma execução guarda **boletim** (JSON) e **direita-na-pauta** (MP4 e roteiro YAML), por sete dias.

A coleta consulta Gazeta do Povo, Revista Oeste, Jovem Pan, Brasil Paralelo, O Antagonista e Poder360. Câmara, Senado, STF, Planalto e Agência Brasil fornecem referências para apuração. Links institucionais encontrados por similaridade precisam de conferência editorial. A busca pública do Bluesky e os feeds públicos dos canais Jovem Pan News e Gazeta do Povo no YouTube servem como sinais de repercussão. Se uma plataforma limitar o acesso, a coleta segue com as fontes disponíveis. O crawler usa Chromium, consulta robots.txt e pula páginas inacessíveis.

Para entrar no boletim, a matéria precisa ter data de publicação entre o início da execução e 24 horas antes. URLs e títulos semelhantes são agrupados, e a pontuação combina recência, pauta, cobertura de outras fontes, referências institucionais e repercussão pública observável. O resumo usa a descrição editorial ou um trecho inicial da matéria. O filtro editorial exige uma ligação no título ou resumo com a direita brasileira. A edição usa até cinco pautas elegíveis. Se nenhuma passar, só o boletim vazio fica disponível. Bia atribui as informações aos veículos e Bira usa comentários editoriais por tema, identificados como opinião. O HyperFrames aplica o estúdio claro, os personagens do canal, as vozes Kokoro e o rodapé fixo. O fluxo termina no artefato MP4.

Para executar localmente com Python 3.12:

```sh
python -m pip install 'crawl4ai==0.9.6' 'feedparser==6.0.12' 'python-dateutil==2.9.0.post0' 'httpx>=0.28,<1' 'beautifulsoup4>=4.13,<5'
python -m playwright install chromium
python coleta.py
```
