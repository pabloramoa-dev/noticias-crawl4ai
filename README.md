# Notícias Crawl4AI

O GitHub Actions executa a coleta diariamente às 6h e às 17h de Brasília em um runner público Ubuntu. Em **Actions → Coletar notícias**, use **Run workflow** para rodar sob demanda e abra o artefato **boletim** para baixar o JSON.

A coleta consulta Gazeta do Povo, Revista Oeste, Jovem Pan, Brasil Paralelo e O Antagonista. Câmara, Senado, STF, Planalto e Agência Brasil fornecem referências para apuração. Links institucionais encontrados por similaridade precisam de conferência editorial. A busca pública do Bluesky e os feeds públicos dos canais Jovem Pan News e Gazeta do Povo no YouTube servem como sinais de repercussão. Se uma plataforma limitar o acesso, a coleta segue com as fontes disponíveis. O crawler usa Chromium, consulta robots.txt e pula páginas inacessíveis.

Para entrar no boletim, a matéria precisa ter data de publicação entre o início da execução e 24 horas antes. URLs e títulos semelhantes são agrupados, e a pontuação combina recência, pauta, cobertura de outras fontes, referências institucionais e repercussão pública observável. O resumo usa a descrição editorial ou um trecho inicial da matéria. Quando há menos de cinco pautas distintas, a execução sinaliza coleta incompleta e disponibiliza o que encontrou.

Para executar localmente com Python 3.12:

```sh
python -m pip install 'crawl4ai==0.9.6' 'feedparser==6.0.12' 'python-dateutil==2.9.0.post0' 'httpx>=0.28,<1' 'beautifulsoup4>=4.13,<5'
python -m playwright install chromium
python coleta.py
```
