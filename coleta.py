import asyncio
import json
import re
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
    "Gazeta do Povo": "https://www.gazetadopovo.com.br/",
    "Revista Oeste": "https://revistaoeste.com/",
    "Jovem Pan": "https://jovempan.com.br/noticias/brasil",
    "Brasil Paralelo": "https://www.brasilparalelo.com.br/noticias",
    "O Antagonista": "https://oantagonista.com.br/",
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
BRASILIA = ZoneInfo("America/Sao_Paulo")
STOP = set("para pelo pela sobre após desde como mais entre contra diz que dos das uma com por seu sua sob será são".split())
IMPACT = set("congresso senado governo stf economia inflação saúde educação segurança eleição impostos orçamento justiça".split())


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
        references = []
        for tag in soup.select("article a[href], main a[href]"):
            link = urljoin(url, tag["href"])
            parts = urlsplit(link)
            host = parts.hostname or ""
            if parts.scheme == "https" and host != urlsplit(url).hostname and host.endswith((".gov.br", ".jus.br", ".leg.br")):
                references.append(canonical(link))
        return {"titulo": title, "resumo": summary.strip()[:420], "data": date.isoformat(),
                "fonte": name, "link": url, "links_oficiais_citados": list(dict.fromkeys(references))[:5]}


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
        for item in feedparser.parse(response.content).entries[:15]:
            link = item.get("link")
            published = item.get("published")
            date = timestamp(published)
            if link and date and now - timedelta(hours=24) <= date <= now:
                candidates[canonical(link)] = published

    for anchor in home.select("h2 a[href], h3 a[href], a[href]:has(h2), a[href]:has(h3), article a[href]"):
        link = canonical(urljoin(url, anchor["href"]))
        parts = urlsplit(link)
        if parts.hostname in {host, f"www.{host}"} and len(parts.path.strip("/").split("/")) >= 2:
            candidates.setdefault(link, None)

    items = []
    for link, published in list(candidates.items())[:12]:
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


def rank(media, official, posts, now):
    groups = []
    for item in sorted(media, key=lambda row: row["data"], reverse=True):
        words = tokens(item["titulo"])
        group = next((group for group in groups if item["link"] == group[0]["link"]
                      or similarity(words, tokens(group[0]["titulo"])) >= 0.48), None)
        if group is None:
            groups.append([item])
        else:
            group.append(item)
    ranked = []
    for item, *related in groups:
        words = tokens(item["titulo"])
        official_links = [entry for entry in official if similarity(words, tokens(entry["titulo"])) >= 0.40]
        coverage = sorted({entry["fonte"] for entry in related} - {item["fonte"]})
        links = {entry["link"] for entry in [item, *related]}
        social_links = [post for post in posts if post["tema"] in links]
        age = (now - timestamp(item["data"])).total_seconds() / 3600
        score = 3 * len(coverage) + min(3, len(words & IMPACT)) + 2 * bool(official_links) + min(2, len(social_links)) + (1 - age / 24)
        ranked.append(dict(item, pontuacao=round(score, 3), cobertura=coverage,
                           fontes_oficiais_relacionadas=official_links[:3], redes_sociais=social_links[:3]))
    return sorted(ranked, key=lambda item: (item["pontuacao"], item["data"]), reverse=True)[:5]


async def main():
    now = datetime.now(timezone.utc)
    browser = BrowserConfig(browser_type="chromium", headless=True, verbose=False)
    async with AsyncWebCrawler(config=browser) as crawler, httpx.AsyncClient(timeout=12) as client:
        sources = MEDIA | OFFICIAL
        batches = await asyncio.gather(*(source(crawler, client, name, url, now)
                                         for name, url in sources.items()), return_exceptions=True)
        items = []
        for name, batch in zip(sources, batches):
            if isinstance(batch, Exception):
                print(f"{name}: falha de coleta ({type(batch).__name__}: {batch})")
            else:
                items.extend(batch)
        media = [item for item in items if item["fonte"] in MEDIA]
        official = [item for item in items if item["fonte"] in OFFICIAL]
        topics = rank(media, official, [], now)
        networks = await asyncio.gather(
            bluesky(client, topics, now),
            *(youtube(client, name, channel, topics, now) for name, channel in YOUTUBE.items()),
        )
        posts = [post for network in networks for post in network]
    stories = rank(media, official, posts, now)
    report = {"coleta": now.isoformat(), "noticias": stories}
    Path("boletim.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in stories:
        date = timestamp(item["data"]).astimezone(BRASILIA).strftime("%d/%m/%Y %H:%M")
        print(f'{date} | {item["fonte"]} | {item["titulo"]}\n{item["resumo"]}\n{item["link"]}')
    if len(stories) < 5:
        raise SystemExit(f"Coleta incompleta: {len(stories)} de 5 notícias distintas.")


if __name__ == "__main__":
    asyncio.run(main())
