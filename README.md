# Notícias Crawl4AI

O @odianapolitica tem uma edição regular, em Reel, às **18h de Brasília**. A
coleta compara matérias das últimas 24 horas para escolher **uma única notícia**
pela pontuação editorial, dando peso a impacto público, consequências, fontes,
recência e novidade. O tema é atribuído às fontes que sustentam as informações;
links parecidos não comprovam uma afirmação. Sem pauta elegível, não há edição.

Bia abre com o fato e atribui a fonte. Bira acrescenta contexto quando há
informação verificável. A referência é 40 segundos, sem criar fatos para preencher
tempo. O estúdio, a colagem animada e as vozes Kokoro continuam os mesmos.
O acabamento em SVG/GSAP adiciona cotovelo, punho e indicador articulados,
olhar na direção do gesto e retorno suave. Quando Bira tem contexto com
evidência, o quadro exibe frases completas da própria fala e acompanha as
palavras da legenda. A linha do tempo só aparece com duas datas distintas
escritas também na evidência. Sem recorte de portal, a abertura usa título
e atribuição, sem foto de substituição. O teste de layout bloqueia cortes e
sobreposições; nenhum novo aplicativo ou serviço foi adicionado.

A edição da manhã e os carrosséis automáticos estão desativados. O carrossel
continua disponível apenas para prévia manual. O gatilho externo do Reel recebe
`edicao_regular` com `edicao: 18h`; o agendamento de reserva coleta às 15h47.
O workflow usa o dia da edição para impedir um segundo post, inclusive na
transição a partir do formato antigo.

Para executar localmente com Python 3.12:

```sh
python -m pip install 'crawl4ai==0.9.6' 'feedparser==6.0.12' 'python-dateutil==2.9.0.post0' 'httpx>=0.28,<1' 'beautifulsoup4>=4.13,<5'
python -m playwright install chromium
python coleta.py
```

## Revisão editorial e publicação

As fontes estão em `fontes.json`. A seleção diária usa fontes jornalísticas
e institucionais, sem a etapa de pesquisa de repercussão para preencher cinco
pautas e sem agrupamento de candidatas por IA. A análise e a revisão, quando
habilitadas, ficam restritas à notícia escolhida. O cache editorial dura sete
dias e não comprova publicação. A conta de destino continua sendo verificada.

Em **Actions → Coletar notícias e renderizar edição → Run workflow**, deixe
`edicao_regular` em `nenhuma` para gerar uma prévia sem publicar. Somente
`edicao_regular: 18h` autoriza recuperação da edição do dia, dentro da janela
e quando não há publicação anterior. Push de código roda testes sem coletar
notícias, renderizar ou publicar. Os artefatos do boletim e vídeo ficam sete
dias; os metadados editoriais duram 30 dias.

Para medir retenção no Instagram Insights, use `metricas-modelo.csv` e
`python metricas.py seu-arquivo.csv`. Compare na mesma idade do post e não
publique os dados privados no repositório.

### Análise editorial por IA (somente plano gratuito)
Crie chaves nos projetos gratuitos, sem faturamento: https://aistudio.google.com/apikey e https://console.groq.com/keys. No GitHub, Settings > Secrets and variables > Actions, adicione os secrets GEMINI_API_KEY e GROQ_API_KEY. Na aba Variables, crie GEMINI_FREE_TIER_CONFIRMED=true e GROQ_FREE_TIER_CONFIRMED=true exclusivamente após confirmar que cada conta está no plano gratuito sem faturamento. O código não consegue verificar o plano pela chave; se a conta migrar para plano pago, desative a variável antes de executar novamente. Sem confirmação ou chave, o provedor não é chamado. Gemini 3.8 Flash é o analista principal e GPT-OSS 120B via Groq é o revisor e reserva. Não há busca Google paga, chamadas batch, ferramentas externas ou upgrade automático. Até 20 chamadas por execução, espaçadas para caber nas cotas gratuitas conferidas em 01/12/2026: Gemini 3.8 Flash 5 RPM e 20 requisições/dia; Groq gpt-oss-120b 30 RPM, 8 mil tokens/min e mil requisições/dia. Limite de taxa (429) ou instabilidade (5xx) recebe uma única nova tentativa; outros erros HTTP suspendem o provedor no boletim, e uma resposta malformada afeta só a pauta. A nota mínima é 85 e cada evidência deve ser um trecho existente nas fontes. Sem aprovação, permanece o contexto factual, jamais o comentário genérico. A nota automatizada não substitui revisão humana. Os metadados guardam modelo, nota e fontes, não chaves. Teste sem publicação com `edicao_regular: nenhuma`.
