"""Capture public original headlines for the newsroom, with graceful fallback."""
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import urllib.request
import yaml
from playwright.async_api import async_playwright

ROOT = Path.cwd()
OUT = ROOT / "output" / "recortes"
ROTEIRO = ROOT / "roteiro-noticias.yaml"
UA = "PautaPoliticaDoDia/1.0"
def allowed(url):
    u = urlsplit(url)
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password:
        return False
    if "." not in u.hostname or re.fullmatch(r"[0-9.]+", u.hostname):
        return False
    try:
        req = urllib.request.Request(f"{u.scheme}://{u.netloc}/robots.txt", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=8) as resp:
            lines = resp.read(500000).decode("utf-8", "replace").splitlines()
        rp = RobotFileParser()
        rp.parse(lines)
        return rp.can_fetch(UA, url)
    except urllib.error.HTTPError as e:
        return e.code in (404, 410)
    except Exception:
        return False

def anexar_recorte(falas, numero, arquivo, data_exibida):
    """O vínculo da captura não depende do título que aparece na tela."""
    for fala in falas:
        if (fala.get("quem") != "bia" or fala.get("cena") not in ("abertura", "cartaz")):
            continue
        pauta = fala.get("pauta_numero")
        if pauta != numero and not (pauta is None and str(fala.get("rotulo", "")).startswith(f"{numero}/")):
            continue
        fala["recorte"] = str(arquivo.resolve())
        fala["data_recorte"] = data_exibida
        return True
    return False


async def run():
    OUT.mkdir(parents=True, exist_ok=True)
    data = yaml.safe_load(ROTEIRO.read_text(encoding="utf-8"))
    results = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        for m in data["metadados_editoriais"]:
            i, url = m["numero"], m["link"]
            info = {"numero": i, "url": url, "fonte": m["fonte"], "status": "fallback"}
            page = None
            try:
                if not await asyncio.to_thread(allowed, url):
                    raise ValueError("robots.txt não permite ou não foi possível confirmar")
                page = await browser.new_page(viewport={"width": 1024, "height": 900}, device_scale_factor=1.5, locale="pt-BR")
                await page.goto(url, wait_until="domcontentloaded", timeout=22000)
                if urlsplit(page.url).hostname != urlsplit(url).hostname and not await asyncio.to_thread(allowed, page.url):
                    raise ValueError("redirecionamento não autorizado")
                h = page.locator("article h1, main h1, h1").first
                await h.wait_for(state="visible", timeout=7000)
                atual = await h.inner_text()
                words = lambda s: set(re.findall(r"[^\W_]{4,}", s.casefold()))
                a, b = words(atual), words(m["titulo"])
                if len(a & b) < max(2, min(len(a), len(b)) * .45):
                    raise ValueError("manchete não corresponde ao roteiro")
                await h.scroll_into_view_if_needed()
                await asyncio.wait_for(page.evaluate("document.fonts.ready"), timeout=5)
                file = OUT / f"pauta-{i}.png"
                await h.screenshot(path=str(file), timeout=8000, animations="disabled")
                # Only the published headline is reproduced, not the article body or an unlicensed photo.
                if file.stat().st_size < 1000:
                    raise ValueError("captura vazia")
                data_site = await page.locator('meta[property="article:published_time"], meta[itemprop="datePublished"]').first.get_attribute("content", timeout=1200) if await page.locator('meta[property="article:published_time"], meta[itemprop="datePublished"]').count() else None
                data_exibida = ""
                if data_site:
                    from datetime import datetime
                    try:
                        data_exibida = datetime.fromisoformat(data_site.replace("Z","+00:00")).strftime("%d/%m/%Y")
                    except ValueError:
                        pass
                if not anexar_recorte(data["falas"], i, file, data_exibida):
                    raise ValueError("captura sem cena de abertura correspondente")
                info.update(status="capturado", arquivo=file.name, titulo_site=atual)
            except Exception as e:
                info["motivo"] = str(e)[:300]
            finally:
                if page:
                    await page.close()
                results.append(info)
        await browser.close()
    ROTEIRO.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (OUT / "relatorio.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False))
    if not any(r["status"] == "capturado" for r in results):
        print("::warning::Nenhum recorte real obtido; mantendo as fichas jornalísticas originais.")

if __name__ == "__main__":
    asyncio.run(run())
