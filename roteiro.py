"""Build the newsroom script from the current run's verified-date candidates."""
import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from analise_ia import elaborate

# O contexto é extraído da notícia, nunca de um banco de opiniões genéricas.
SENSITIVE = re.compile(r"\b(?:morreu|morre|morte|falec\w*|velório|sepultamento|luto)\b", re.I)
STOP_CONTEXT = set("para pela pelo pelos pelas sobre como mais entre após antes este esta isso esse essa foram será sido estão que uma das dos com por sua seu seus suas nos nas aos ao não também disse segundo nesta neste".split())
NOISE = re.compile(r"leia também|clique aqui|assine|newsletter|publicidade|todos os direitos|compartilhe|siga nas redes|veja também|receba notícias", re.I)

def context_tokens(text):
    return set(re.findall(r"[^\W_]{3,}", text.casefold())) - STOP_CONTEXT

def context_sentences(text):
    for sentence in re.split(r"(?<=[.!?])\s+", clean(text)):
        sentence = sentence.strip()
        if not 8 <= len(sentence.split()) <= 35 or not sentence.endswith((".", "!", "?")):
            continue
        if NOISE.search(sentence) or re.search(r'[“”"]', sentence) or sentence.endswith("?"):
            continue
        if re.match(r"(?i)^(?:ele|ela|eles|elas|isso|isto|essa|esse|o mesmo|a mesma)\b", sentence):
            continue
        yield sentence

def distinct_fact(sentence, narrated):
    words, prior = context_tokens(sentence), context_tokens(narrated)
    return len(words - prior) >= 4 and len(words & prior) / max(1, len(words)) < .65

def contextual_comment(story, title, summary, narrated):
    """Select a new, attributable detail; no inferred consequences or invented facts."""
    anchor = context_tokens(title + " " + summary)
    candidates = []
    sources = [(story, "artigo principal")]
    # A similar headline is not proof of corroboration. Only use a related
    # institutional article with strong lexical anchoring; attribution remains explicit.
    for entry in story.get("fontes_oficiais_relacionadas", []):
        other = context_tokens(entry.get("titulo", ""))
        head = context_tokens(title)
        if len(head & other) >= 3 and len(head & other) / max(1, min(len(head), len(other))) >= .60:
            sources.append((entry, "fonte institucional relacionada"))
    for entry, kind in sources:
        source = clean(entry.get("fonte", story["fonte"]))
        for sentence in context_sentences(entry.get("contexto_artigo", "") + " " + entry.get("resumo", "")):
            sentence = clean_source(sentence, source)
            words = context_tokens(sentence)
            if not distinct_fact(sentence, narrated) or len(words & anchor) < 2:
                continue
            if SENSITIVE.search(title) and not re.search(r"mandato|presid|minist|carreira|trajetória|homenage|luto|velório|cerimônia|família|parlament|congresso|senado|câmara|deputad", sentence, re.I):
                continue
            score = 2 * len(words & anchor) + min(8, len(words - context_tokens(narrated)))
            score += 3 * bool(re.search(r"\d|mandato|prazo|vigência|decisão|votação|luto|presid|minist", sentence, re.I))
            candidates.append((score, sentence, source, entry.get("link", story["link"]), kind))
    if not candidates:
        return None
    _, sentence, source, link, kind = max(candidates, key=lambda x: x[0])
    return dict(fala=f"Mais contexto, de {source}: {sentence}", fonte=source, link=link, tipo=kind, evidencia=sentence)


def clean(text):
    text = " ".join(text.split())
    return re.sub(r"\s*(?:Leia (?:mais|na Gazeta do Povo)|Clique aqui)[.!]?$", "", text, flags=re.I).strip()


def clean_source(text, source):
    """Remove assinatura editorial anexada, nunca menções que sejam parte do fato."""
    text = clean(text)
    name = re.escape(source.strip())
    if not name:
        return text
    suffix = re.compile(
        rf"(?:\s+[-–—|·•]\s*|\s*[|·•]\s*|\s+Fonte\s*:\s*|\s*[.!?]\s*Fonte\s*:\s*){name}\s*[.!?]?\s*$",
        re.I,
    )
    while True:
        updated = suffix.sub("", text).strip()
        if updated == text:
            break
        text = updated
    return re.sub(rf"^\s*Fonte\s*:\s*{name}\s*[.!?–—|:]\s*", "", text, flags=re.I).strip()


def mentions_source(text, source):
    return bool(source.strip() and re.search(rf"(?<!\w){re.escape(source.strip())}(?!\w)", text, re.I))


def fact_key(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


HOOKS = json.loads(Path(__file__).with_name("ganchos.json").read_text(encoding="utf-8"))
CTA = (
    "Siga o Direita na Pauta para acompanhar as próximas notícias.",
    "Notícias e comentários todos os dias. Siga o perfil.",
    "Acompanhe os próximos desdobramentos aqui no Direita na Pauta.",
    "Siga o perfil para não perder a próxima edição.",
    "Informação e análise, sem enrolação. Siga o Direita na Pauta.",
)
def choose_hook(story, used, seed, recent=()):
    text = story["titulo"] + " " + story["resumo"]
    available = [h for h in HOOKS if h["id"] not in used and (not h["pattern"] or re.search(h["pattern"], text, re.I))]
    fresh = [h for h in available if h["id"] not in recent]
    available = fresh or available
    specific = [h for h in available if h["pattern"]]
    candidates = specific or available or [HOOKS[0]]
    number = int(hashlib.sha256((seed+story["link"]).encode()).hexdigest()[:12],16)
    return candidates[number % len(candidates)]

def trim(text, max_words):
    if len(text.split()) <= max_words:
        return text
    result = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if len(" ".join(result+[sentence]).split()) > max_words:
            break
        result.append(sentence)
    return " ".join(result).strip()

def build(report):
    stories = report["noticias"][:5]
    if not stories:
        raise ValueError("A edição precisa de pelo menos uma pauta elegível.")
    date = datetime.fromisoformat(report["coleta"]).astimezone(ZoneInfo("America/Sao_Paulo"))
    seed = date.strftime("%Y-%m-%d-%H")
    lines, used, metadata = [], set(), []
    history_file = Path('.editorial/ganchos.json')
    try:
        history = json.loads(history_file.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        history = []
    from datetime import timedelta
    history = [h for h in history if datetime.fromisoformat(h['data']) >= date-timedelta(days=7)]
    for index, story in enumerate(stories, 1):
        source = clean(story["fonte"])
        title = clean_source(story["titulo"], source)
        summary = clean_source(story["resumo"], source).rstrip(".!? ")
        summary = re.sub(r"\b8 de janeiro\b", "oito de janeiro", summary, flags=re.I)
        hook = choose_hook(story, used, seed, {h['id'] for h in history})
        used.add(hook["id"])
        factual = trim(summary+".", 32)
        if not factual or fact_key(factual) == fact_key(title):
            factual = ""
        headline = title.rstrip(".!? ") + "."
        # Nome da fonte entra uma única vez, salvo menções que façam parte do próprio fato.
        # A ficha visual continua trazendo a fonte em campo próprio.
        attribution = "" if mentions_source(headline + " " + factual, source) else "Fonte: " + source + "."
        hook_phrase = "" if SENSITIVE.search(title) else hook["frase"]
        intro = " ".join(part for part in (headline, hook_phrase, factual, attribution) if part)
        comment = elaborate(story, intro) or contextual_comment(story, title, summary, intro)
        # Se o artigo não traz contexto novo, separar o resumo factual da manchete.
        # Se nem isso for possível, omitir a fala em vez de fabricar análise.
        if comment is None and factual and len(context_tokens(factual) - context_tokens(headline)) >= 3:
            intro = " ".join(part for part in (headline, hook_phrase, attribution) if part)
            comment = dict(fala=f"Mais detalhes, de {source}: {factual}", fonte=source,
                           link=story["link"], tipo="resumo factual", evidencia=factual)
        lines.append(dict(cena="abertura" if index==1 else "cartaz", quem="bia", rotulo=f"{index}/{len(stories)} • NOTÍCIA", nome=title, fonte=source, detalhe=hook_phrase or "Informação", fala=intro, legenda=intro))
        if comment:
            lines.append(dict(cena="cartaz", quem="bira", rotulo=f"{index}/{len(stories)} • {'ANÁLISE' if comment.get('tipo') == 'analise IA' else 'CONTEXTO'}", nome=title, fonte=comment["fonte"], fala=comment["fala"], legenda=comment["fala"]))
        metadata.append(dict(numero=index,gancho=hook["id"],frase=hook_phrase,titulo=title,fonte=source,link=story["link"],contexto_bira=comment, motivo_sem_contexto=None if comment else "sem informação adicional verificável"))
    if report.get("registrar_ganchos"):
        history_file.parent.mkdir(exist_ok=True)
        history_file.write_text(json.dumps(history + [{"id":m["gancho"], "data":date.isoformat()} for m in metadata], ensure_ascii=False, indent=2), encoding="utf-8")
    cta = CTA[int(hashlib.sha256(seed.encode()).hexdigest()[:8],16)%len(CTA)]
    lines.append(dict(cena="cta", quem="bia", chamada="SIGA @DIREITANAPAUTA", sub="Notícias e comentários", fala=cta))
    caption = "Direita na Pauta | Notícias e comentários\n" + "\n".join(f"{m['numero']}. {m['titulo']} — {m['fonte']}" for m in metadata) + "\n@direitanapauta"
    return dict(tipo="aviso", apresenta="bia", titulo=metadata[0]["titulo"],
                etiquetas=["POLÍTICA", date.strftime("%d/%m")], selo="NOTÍCIAS",
                trilha=True, falas=lines, legenda=caption, metadados_editoriais=metadata,
                duracao_referencia_segundos=100)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("boletim", type=Path)
    parser.add_argument("saida", type=Path)
    parser.add_argument("--registrar-ganchos", action="store_true")
    args = parser.parse_args()
    report = json.loads(args.boletim.read_text(encoding="utf-8"))
    report["registrar_ganchos"] = args.registrar_ganchos
    args.saida.write_text(yaml.safe_dump(build(report), allow_unicode=True, sort_keys=False), encoding="utf-8")


if __name__ == "__main__":
    main()
