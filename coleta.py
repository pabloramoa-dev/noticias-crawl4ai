import asyncio
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import httpx
from bs4 import BeautifulSoup
from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
from dateutil.parser import parse

MEDIA = {
    "Gazeta do Povo": "https://www.gazetadopovo.com.br/republica/",
    "Revista Oeste": "https://revistaoeste.com/",
    "Jovem Pan": "https://jovempan.com.br/politica/",
    "Brasil Paralelo": "https://www.brasilparalelo.com.br/noticias",
    "O Antagonista": "https://oantagonista.com.br/",
    "Poder360": "https://www.poder360.com.br/poder-politica/",
}
OFFICIAL = {
    "Agência Brasil": "https://agenciabrasil.ebc.com.br/",
    "Câmara": "https://www.camara.leg.br/noticias/",
    "Senado": "https://www12.senado.leg.br/noticias",
    "STF": "https://noticias.stf.jus.br/",
    "Planalto": "https://www.gov.br/planalto/pt-br/acompanhe-o-planalto/noticias",
}
YOUTUBE = {
    "Jovem Pan News": "UCP391YRAjSOdM_bwievgaZA",
    "Gazeta do Povo": "UCWdGgeyOnCOGnvhNdbVl1dQ",
}
CONFIG = json.loads(Path(__file__).with_name("fontes.json").read_text(encoding="utf-8"))
MEDIA.update(CONFIG["progressistas"])
MEDIA.update(CONFIG["complementares"])
OFFICIAL.update(CONFIG["oficiais"])
BRASILIA = ZoneInfo("America/Sao_Paulo")
STOP = set("para pelo pela sobre após desde como mais entre contra diz que dos das uma com por seu sua sob será são".split())
IMPACT = set("congresso senado governo stf economia inflação saúde educação segurança eleição impostos orçamento justiça".split())


RIGHT_ACTORS = re.compile(
    r"\b(?:bolsonaro|valdemar costa neto|nikolas ferreira|rogério marinho|"
    r"sóstenes cavalcante|tarcísio de freitas|ronaldo caiado|romeu zema|"
    r"tereza cristina|damares alves|bia kicis|carol de toni|"
    r"partido liberal|partido novo|movimento brasil livre|bolsonar\w*)\b",
    re.I,
)
RIGHT_POLITICS = re.compile(r"\bdireita\b", re.I)
BRAZIL_POLITICS = re.compile(
    r"\b(?:brasil(?:eir[oa]s?)?|brasília|lula|planalto|stf|alcolumbre|hugo motta|"
    r"congresso nacional|câmara dos deputados|oito de janeiro|8 de janeiro)\b", re.I,
)
PARTY_ROLE = re.compile(r"(?i:\b(?:bancada|presidente|deputad[oa]|senador[a]?|candidat[oa]|líder|partido)\s+(?:(?:d[oa]|pelo|pela)\s+)?)PL\b|\(PL(?:-[A-Z]{2})?\)")


PUBLIC = re.compile(r"polític|governo|congresso|câmara|senado|stf|justiça|eleiç|partido|minist|prefeit|deputad|senador|presidente|econom|imposto|tribut|juros|inflação|orçamento|segurança|saúde|educação|trabalh|direit|lei\b|projeto|fiscal|corrup|energia|saneamento|transporte|meio ambiente|habitação|previdência|salário|pib\b|dólar", re.I)
def editorial_reason(item):
    if PUBLIC.search(item["titulo"] + " " + item["resumo"]):
        return "Interesse público, independentemente da orientação editorial"
    return None


def tokens(title):
    return set(re.findall(r"[^\W\d_]{3,}", title.casefold())) - STOP


def similarity(a, b):
    return len(a & b) / max(1, len(a | b))


def canonical(url):
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def timestamp(value):
    try:
        date = parse(value)
        return date.replace(tzinfo=date.tzinfo or BRASILIA).astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def meta(soup, *names):
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return tag["content"]
    return None


async def page(crawler, url):
    result = await crawler.arun(url, config=CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS, check_robots_txt=True,
        wait_until="domcontentloaded", page_timeout=12000,
    ))
    if not result.success:
        return None
    return BeautifulSoup(result.html, "html.parser")


def extract(soup, url, name, date_hint=None):
    headline = soup.find("h1")
    title = meta(soup, "og:title") or (headline.get_text(" ", strip=True) if headline else "")
    published = meta(soup, "article:published_time", "datePublished", "pubdate", "dc.date")
    if not published:
        match = re.search(r'"datePublished"\s*:\s*"([^"]+)"', str(soup))
        published = match[1] if match else date_hint
    date = timestamp(published)
    summary = meta(soup, "og:description", "description")
    if not summary:
        paragraph = soup.select_one("article p")
        summary = paragraph.get_text(" ", strip=True) if paragraph else ""
    if title and date and summary:
        body = " ".join(p.get_text(" ", strip=True) for p in soup.select("article p")[:12])
        body = re.sub(r"\s+", " ", body).strip()
        references = []
        for tag in soup.select("article a[href], main a[href]"):
            link = urljoin(url, tag["href"])
            parts = urlsplit(link)
            host = parts.hostname or ""
            if parts.scheme == "https" and host != urlsplit(url).hostname and host.endswith((".gov.br", ".jus.br", ".leg.br")):
                references.append(canonical(link))
        return {"titulo": title, "resumo": summary.strip()[:420], "data": date.isoformat(),
                "fonte": name, "link": url, "links_oficiais_citados": list(dict.fromkeys(references))[:5], "corpo_disponivel": len(body) >= 80, "contexto_artigo": body[:4200]}


async def source(crawler, client, name, url, now):
    home = await page(crawler, url)
    if home is None:
        print(f"{name}: página indisponível ou limitada por robots.txt")
        return []

    host = urlsplit(url).hostname.removeprefix("www.")
    candidates = {}
    for feed in home.select('link[type="application/rss+xml"], link[type="application/atom+xml"]')[:2]:
        feed_url = urljoin(url, feed.get("href", ""))
        if urlsplit(feed_url).hostname not in {host, f"www.{host}"}:
            continue
        robots = crawler.robots_parser
        try:
            if not await robots.can_fetch(feed_url, "noticias-crawl4ai"):
                continue
            response = await client.get(feed_url)
            response.raise_for_status()
        except httpx.HTTPError:
            continue
        for item in feedparser.parse(response.content).entries[:35]:
            link = item.get("link")
            published = item.get("published")
            date = timestamp(published)
            if link and date and now - timedelta(hours=24) <= date <= now:
                candidates[canonical(link)] = published

    for anchor in home.select("h2 a[href], h3 a[href], a[href]:has(h2), a[href]:has(h3), article a[href]"):
        link = canonical(urljoin(url, anchor["href"]))
        parts = urlsplit(link)
        if parts.hostname in {host, f"www.{host}"} and bool(parts.path.strip("/")):
            candidates.setdefault(link, None)

    items = []
    for link, published in list(candidates.items())[:35]:
        if urlsplit(link).hostname not in {host, f"www.{host}"}:
            continue
        soup = await page(crawler, link)
        item = extract(soup, link, name, published) if soup else None
        if item and now - timedelta(hours=24) <= timestamp(item["data"]) <= now:
            items.append(item)
    print(f"{name}: {len(items)} matérias nas últimas 24 horas")
    return items


async def youtube(client, name, channel, items, now):
    try:
        response = await client.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": channel})
        response.raise_for_status()
    except httpx.HTTPError as error:
        print(f"YouTube / {name}: {error}")
        return []
    matches = []
    fresh_count = 0
    for video in feedparser.parse(response.content).entries:
        date = timestamp(video.get("published"))
        if not date or not now - timedelta(hours=24) <= date <= now:
            continue
        fresh_count += 1
        for item in items:
            if similarity(tokens(video.title), tokens(item["titulo"])) >= 0.30:
                matches.append({"autor": name, "data": date.isoformat(), "link": video.link,
                                "tema": item["link"]})
    print(f"YouTube / {name}: {fresh_count} publicações recentes, {len(matches)} correspondências")
    return matches


async def bluesky(client, items, now):
    endpoint = "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts"
    matches = []
    for item in items:
        query = " ".join(sorted(tokens(item["titulo"]), key=lambda word: (-len(word), word))[:2])
        try:
            response = await client.get(endpoint, params={"q": query, "lang": "pt", "limit": 15})
            response.raise_for_status()
        except httpx.HTTPError as error:
            print(f"Bluesky indisponível: {error}")
            return matches
        for post in response.json().get("posts", []):
            record = post.get("record", {})
            date = timestamp(record.get("createdAt"))
            if date and now - timedelta(hours=24) <= date <= now and similarity(tokens(record.get("text", "")), tokens(item["titulo"])) >= 0.25:
                author = post["author"]["handle"]
                matches.append({"autor": author, "data": date.isoformat(),
                                "link": f"https://bsky.app/profile/{author}/post/{post['uri'].rsplit('/', 1)[-1]}",
                                "tema": item["link"]})
    return list({(post["tema"], post["link"]): post for post in matches}.values())


def editorial_event(item):
    text = f'{item["titulo"]} {item["resumo"]}'.casefold()
    if "michelle" in text and "senado" in text and re.search(r"comando|chefiar|presidência|alcolumbre", text):
        return "michelle-disputa-senado"
    if re.search(r"\bcarlos\b", text) and re.search(r"anistia|indulto", text) and re.search(r"\bpt\b|edinho", text):
        return "carlos-resposta-anistia"
    if "valdemar" in text and "lula" in text and re.search(r"encontr|reuni|convers", text):
        return "valdemar-encontro-lula"
    if "bolsonaro" in text and re.search(r"\b(?:uti|df star|boletim médico)\b", text):
        return "bolsonaro-boletim-hospital"
    return None


HISTORY = Path(".editorial/historico.json")
UPDATE = re.compile(r"aprova|rejeita|suspende|revoga|publica|anuncia|decide|condena|absolve|recurso|resultado|nova decisão|novo balanço|atualiza", re.I)

def load_history(now):
    try:
        rows = json.loads(HISTORY.read_text(encoding="utf-8"))
        return [r for r in rows if timestamp(r.get("data")) and timestamp(r["data"]) >= now - timedelta(days=7)]
    except (OSError, ValueError, TypeError):
        return []

def same_event(a, b):
    if a.get("link") == b.get("link"):
        return True
    at, bt = tokens(a["titulo"]), tokens(b["titulo"])
    ae, be = editorial_event(a), editorial_event(b)
    return bool(ae and ae == be) or similarity(at, bt) >= .48 or (
        len(at & bt) >= 4 and similarity(at, bt) >= .35 and
        similarity(tokens(a.get("resumo", "")), tokens(b.get("resumo", ""))) >= .28
    )

MONTHS = {m: str(i) for i, m in enumerate("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(), 1)}
TOPIC_STOP = STOP | set("ainda também nesta neste nesse nessa sexta segunda terça quarta quinta sábado domingo hoje ontem anos ano feira disse afirmou segundo pode deve vai foram está estão após antes durante".split())

def topic_words(item):
    text = " ".join((item.get("titulo", ""), item.get("titulo", ""), item.get("resumo", ""), item.get("contexto_artigo", "")[:900]))
    text = unicodedata.normalize("NFKC", text).casefold()
    # "8/1", "8 de janeiro" e "8/01" são o mesmo marco: viram uma só palavra.
    text = re.sub(r"\b(\d{1,2})\s*(?:/\s*0?(\d{1,2})\b|de\s+(janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro))",
                  lambda m: " data%s%s " % (m.group(1), m.group(2) or MONTHS.get(m.group(3), "")), text)
    words = re.findall(r"[^\W_]{3,}", text)
    # Radical de 6 letras: pena/penas, julgamento/julgar, condenados/condenação contam juntos.
    return [w[:6] for w in words if w not in TOPIC_STOP]

# Instituições e verbos de rotina aparecem em pautas diferentes; não provam assunto repetido.
GENERIC = {w[:6] for w in """stf supremo tribunal federal ministro ministra ministros julgamento julga julgar plenário
corte justiça câmara senado congresso deputado deputados senador senadores governo presidente
projeto proposta votação vota votar decisão decide aprova aprovou analisa análise relator
partido federal nacional brasil brasileiro""".split()}

def rare_overlap(a, b, df, total):
    """Palavras raras em comum (nomes, termos técnicos) entre as duas matérias."""
    limit = max(3, total * .04)
    return len({w for w in a if df[w] <= limit and w not in GENERIC} & set(b))

def topic_vectors(items):
    """TF-IDF de título + resumo + início da matéria: palavras raras (dosimetria, Alcolumbre)
    pesam mais que as comuns (STF, governo), separando assunto repetido de assunto vizinho."""
    docs = [Counter(topic_words(item)) for item in items]
    total = len(docs) or 1
    df = Counter(word for doc in docs for word in doc)
    vectors = []
    for doc in docs:
        vec = {w: (1 + math.log(n)) * math.log((1 + total) / (1 + df[w])) for w, n in doc.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1
        vectors.append({w: v / norm for w, v in vec.items()})
    return vectors

def cosine(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(w, 0) for w, v in a.items())

SAME_TOPIC = .30

def diverse(ranked, limit, corpus=()):
    """Escolhe as mais bem pontuadas sem repetir assunto: cinco notícias diferentes por edição."""
    pool = list(ranked) + [x for x in corpus if x not in ranked]
    vectors = dict(zip(map(id, pool), topic_vectors(pool)))
    df = Counter(w for x in pool for w in vectors[id(x)])
    def same_topic(a, b):
        score = cosine(vectors[id(a)], vectors[id(b)])
        return score >= SAME_TOPIC or (score >= .15 and rare_overlap(vectors[id(a)], vectors[id(b)], df, len(pool)) >= 3)
    chosen = []
    for item in ranked:
        repeated = next((c for c in chosen if same_event(item, c) or same_topic(item, c)), None)
        if repeated:
            print(f'Pauta repetida descartada: "{item["titulo"][:90]}" (mesmo assunto de "{repeated["titulo"][:60]}")')
            continue
        chosen.append(item)
        if len(chosen) == limit:
            break
    return chosen

GROUP_PROMPT = """Você é editor de um boletim de política. Agrupe as pautas que tratam do MESMO assunto: o mesmo julgamento, a mesma lei, a mesma votação, a mesma investigação ou o mesmo acontecimento, incluindo votos, reações, bastidores, explicações e desdobramentos dele. Pautas de assuntos diferentes ficam em grupos separados, mesmo quando envolvem o mesmo órgão (STF, Câmara, Senado) ou a mesma pessoa. Responda {"grupos":[["0","4"],["1"],["2","3"]]} usando cada id exatamente uma vez."""

def ai_groups(stories):
    """Agrupamento semântico por IA gratuita (Groq, com Gemini de reserva); None se indisponível."""
    try:
        import analise_ia
    except Exception:
        return None
    data = {"pautas": [{"id": str(i), "titulo": s["titulo"], "resumo": s.get("resumo", "")[:220]}
                       for i, s in enumerate(stories)]}
    for provider in ("groq", "gemini"):
        if provider not in analise_ia.providers():
            continue
        answer = analise_ia.ask(provider, GROUP_PROMPT, data)
        groups = answer.get("grupos") if isinstance(answer, dict) else None
        ids = [str(i) for group in groups or [] if isinstance(group, list) for i in group]
        if groups and sorted(ids) == sorted(map(str, range(len(stories)))):
            return [[int(i) for i in group] for group in groups if group]
        print(f"Agrupamento por IA ({provider}) inválido; usando a comparação automática.")
    return None

def distinct(stories, limit=5):
    """Cinco pautas de assuntos diferentes, na ordem de pontuação."""
    groups = ai_groups(stories)
    if not groups:
        return stories[:limit]
    group_of = {i: n for n, group in enumerate(groups) for i in group}
    chosen, used = [], {}
    for i, story in enumerate(stories):
        if group_of[i] in used:
            print(f'IA: pauta repetida descartada: "{story["titulo"][:90]}" (mesmo assunto de "{used[group_of[i]]["titulo"][:60]}")')
            continue
        used[group_of[i]] = story
        chosen.append(story)
        if len(chosen) == limit:
            break
    return chosen

def is_update(item, previous):
    return (item["link"] != previous["link"] and
            timestamp(item["data"]) > timestamp(previous["data"]) and
            bool(UPDATE.search(item["titulo"])) and
            len(tokens(item["titulo"]) - tokens(previous["titulo"])) >= 3)

def rank(media, official, posts, now, history=(), limit=5):
    groups = []
    for item in sorted(media, key=lambda row: row["data"], reverse=True):
        group = next((g for g in groups if any(same_event(item, p) for p in g)), None)
        if group is None:
            groups.append([item])
        else:
            group.append(item)
    ranked = []
    for group in groups:
        item = max(group, key=lambda x: (bool(x.get("corpo_disponivel")), len(x["resumo"]), x["data"]))
        related = [x for x in group if x is not item]
        words = tokens(item["titulo"])
        official_links = [entry for entry in official if same_event(item, entry)]
        cited = item.get("links_oficiais_citados", [])
        coverage = sorted({entry["fonte"] for entry in related} - {item["fonte"]})
        links = {entry["link"] for entry in group}
        social_links = [post for post in posts if post["tema"] in links]
        previous = next((p for p in history if same_event(item, p)), None)
        if previous and not is_update(item, previous):
            continue
        age = max(0, (now - timestamp(item["data"])).total_seconds()/3600)
        txt = item["titulo"] + " " + item["resumo"]
        impact = min(25, 12 + 3 * len(words & IMPACT) + 6 * bool(PUBLIC.search(txt)))
        confidence = min(25, 8 + 5 * len(coverage) + 5 * bool(official_links) + 2 * bool(cited) + 2 * bool(item.get("corpo_disponivel")))
        fresh = max(0, 20 * (1-age/24))
        consequence = min(15, 5 + 5 * bool(PUBLIC.search(txt)) + 5 * bool(re.search(r"\d|prazo|benefício|aprova|decide", txt, re.I)))
        novelty = 7 if previous else 10
        social = min(5, len({x["autor"] for x in social_links}))
        score = impact + confidence + fresh + consequence + novelty + social
        ranked.append(dict(item, pontuacao=round(score, 2), pontuacao_detalhada=dict(impacto=impact,corroboracao=confidence,recencia=round(fresh,2),consequencias=consequence,novidade=novelty,repercussao=social),
                           cobertura=coverage, fontes_alternativas=[{"fonte": x["fonte"],"link": x["link"],"titulo":x["titulo"],"resumo":x["resumo"],"data":x["data"],"contexto_artigo":x.get("contexto_artigo","")[:2500]} for x in related[:6]],
                           fontes_oficiais_relacionadas=official_links[:3], redes_sociais=social_links[:3],
                           confirmacao="corroboracao candidata; verificar conteúdo" if coverage or official_links else "fonte única; atribuir explicitamente",
                           atualizacao=bool(previous)))
    ranked = sorted(ranked, key=lambda item: (item["pontuacao"], item["data"]), reverse=True)
    return diverse(ranked, limit, media)

async def discovery(client, topics, now):
    feeds = [
        ("Google Trends", "https://trends.google.com/trending/rss?geo=BR"),
        ("Google Notícias", "https://news.google.com/rss/search?q=politica+brasil+when%3A1d&hl=pt-BR&gl=BR&ceid=BR%3Apt-419"),
    ]
    async def scan(name, url):
        try:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            rows = feedparser.parse(response.content).entries[:40]
            result = []
            for row in rows:
                title = row.get("title", "")
                date = timestamp(row.get("published"))
                if date and not now-timedelta(hours=24) <= date <= now:
                    continue
                for item in topics:
                    if similarity(tokens(title), tokens(item["titulo"])) >= .30:
                        result.append(dict(autor=name, data=date.isoformat() if date else None,
                                           link=row.get("link", url), tema=item["link"]))
            print(f"{name}: {len(rows)} sinais de descoberta; {len(result)} correspondências")
            return result
        except Exception as error:
            print(f"{name}: indisponível ({type(error).__name__})")
            return []
    return [p for result in await asyncio.gather(*(scan(n,u) for n,u in feeds)) for p in result]

async def main():
    now = datetime.now(timezone.utc)
    browser = BrowserConfig(browser_type="chromium", headless=True, verbose=False)
    async with AsyncWebCrawler(config=browser) as crawler, httpx.AsyncClient(timeout=12) as client:
        sources = MEDIA | OFFICIAL
        history = load_history(now)
        semaphore = asyncio.Semaphore(8)
        async def bounded(name, url):
            async with semaphore:
                return await source(crawler, client, name, url, now)
        batches = await asyncio.gather(*(bounded(name, url)
                                         for name, url in sources.items()), return_exceptions=True)
        items = []
        health = {}
        for name, batch in zip(sources, batches):
            if isinstance(batch, Exception):
                health[name] = {"status": "erro", "quantidade": 0}
                print(f"{name}: falha de coleta ({type(batch).__name__}: {batch})")
            else:
                health[name] = {"status": "ok" if batch else "sem matérias extraídas", "quantidade": len(batch)}
                items.extend(batch)
        all_media = [item for item in items if item["fonte"] in MEDIA]
        media = []
        for item in all_media:
            reason = editorial_reason(item)
            if reason:
                media.append(dict(item, criterio_editorial=reason))
        print(f"Filtro editorial: {len(media)} de {len(all_media)} matérias elegíveis")
        official = [item for item in items if item["fonte"] in OFFICIAL]
        topics = rank(media, official, [], now, history, limit=20)
        networks = await asyncio.gather(
            bluesky(client, topics, now),
            discovery(client, topics, now),
            *(youtube(client, name, channel, topics, now) for name, channel in YOUTUBE.items()),
        )
        posts = [post for network in networks for post in network]
    # 15 candidatas já sem repetição evidente; a IA gratuita confere o assunto e escolhe 5 diferentes.
    stories = distinct(rank(media, official, posts, now, history, limit=15), 5)
    report = {"coleta": now.isoformat(), "noticias": stories, "saude_fontes": health, "total_fontes": len(sources), "total_candidatas": len(media), "sinais_sociais": len(posts)}
    Path("boletim.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in stories:
        date = timestamp(item["data"]).astimezone(BRASILIA).strftime("%d/%m/%Y %H:%M")
        print(f'{date} | {item["fonte"]} | {item["titulo"]}\n{item["resumo"]}\n{item["link"]}')
    print(f"Resultado: {len(stories)} de até 5 pautas distintas.")
    if stories:
        HISTORY.parent.mkdir(exist_ok=True)
        HISTORY.write_text(json.dumps(history + [{k:s[k] for k in ("titulo","resumo","data","link")} for s in stories], ensure_ascii=False, indent=2), encoding="utf-8")
    if not stories:
        raise SystemExit("Nenhuma pauta elegível nas últimas 24 horas.")


if __name__ == "__main__":
    asyncio.run(main())
