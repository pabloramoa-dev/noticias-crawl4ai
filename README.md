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

## Revisão editorial

Fontes configuradas em fontes.json (20 progressistas e fontes complementares/oficiais). O filtro é de interesse público, não de alinhamento político. Pontuação de 100 pontos: impacto 25, indícios de corroboracao 25, recência 20, consequências 15, novidade 10, repercussão 5. Correspondência automática não comprova a veracidade; o boletim identifica fontes únicas e candidatas à conferência. O cache editorial conserva sete dias de pautas selecionadas em execuções agendadas; não é registro definitivo de publicação. Os 30 formatos em ganchos.json são condicionados ao assunto e registrados no YAML. A primeira fala começa pelo fato; Bira preserva um comentário por notícia. Duração de referência de 100 segundos, sem corte de comentários. O teste de push gera artefatos e não publica.

**Publicação:** permanece bloqueada até configurar a variável IG_CONNECTED_AT com a data/hora real de conexão (ISO 8601 com fuso) e IG_PUBLICATION_ENABLED=true; o prazo mínimo é 96 horas. Não coloque tokens em variáveis públicas. Valide o status da conta antes de habilitar. A métrica real de retenção depende de acesso ao Insights; os metadados editoriais no YAML permitem correlacionar futuras métricas com o roteiro.

### Descoberta, apresentação e métricas
Google Notícias e Google Trends são consultados como sinais de descoberta, não como evidência. O histórico dos formatos dos últimos sete dias reduz repetição entre edições; se as opções adequadas acabarem, o algoritmo permite reutilização. O relatório lista a saúde de cada fonte. O artefato de renderização inclui capa extraída do vídeo e a duração real; a ficha da primeira notícia substitui a vinheta. Os indicadores de progresso (1/5 etc.) são apresentados nas fichas. O arquivo metricas-modelo.csv documenta os dados a exportar do Instagram Insights; execute localmente `python metricas.py seu-arquivo.csv` a cada 15 dias. Não publique os dados privados no repositório público. Para capas personalizadas no Instagram, ainda é necessária configuração e validação da API de publicação da Meta.

A capa JPEG é disponibilizada temporariamente junto do vídeo e encaminhada ao publicador por PREVISAO_CAPA_URL. O registro editorial (roteiro e duração, sem dados privados do Instagram) é retido por 30 dias; vídeo e capa, 7 dias. A aceitação da capa pela Meta ainda deve ser validada após o período de pausa. A coleta real das 20 novas fontes é monitorada em saúde das fontes, sem pressupor que toda fonte estará acessível ou publicará a cada dia.

### Análise editorial por IA (somente plano gratuito)
Crie chaves nos projetos gratuitos, sem faturamento: https://aistudio.google.com/apikey e https://console.groq.com/keys. No GitHub, Settings > Secrets and variables > Actions, adicione os secrets GEMINI_API_KEY e GROQ_API_KEY. Na aba Variables, crie GEMINI_FREE_TIER_CONFIRMED=true e GROQ_FREE_TIER_CONFIRMED=true exclusivamente após confirmar que cada conta está no plano gratuito sem faturamento. O código não consegue verificar o plano pela chave; se a conta migrar para plano pago, desative a variável antes de executar novamente. Sem confirmação ou chave, o provedor não é chamado. Gemini 3.8 Flash é o analista principal e GPT-OSS 120B via Groq é o revisor e reserva. Não há busca Google paga, chamadas batch, ferramentas externas ou upgrade automático. Até 20 chamadas por execução; erro HTTP interrompe novas chamadas ao provedor no boletim. A nota mínima é 85 e cada evidência deve ser um trecho existente nas fontes. Sem aprovação, permanece o contexto factual, jamais o comentário genérico. A nota automatizada não substitui revisão humana. Os metadados guardam modelo, nota e fontes, não chaves. Teste por workflow_dispatch sem marcar publicar_extraordinaria. Os horários e a publicação manual não foram alterados.
