"""Build the newsroom script from the current run's verified-date candidates."""
import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

COMMENTS = (
    (r"anistia|indulto|oito de janeiro|8 de janeiro", "Na minha leitura, a oposição deve explicar quem seria alcançado pela proposta e cobrar transparência na negociação."),
    (r"emenda|orçamento|imposto|tribut|gasto", "De uma perspectiva fiscal conservadora, vale cobrar o custo da medida, de onde virá o dinheiro e como o Congresso vai fiscalizar a execução."),
    (r"câmara|senado|congresso|bancada|motta|alcolumbre", "Para a direita, a capacidade de reunir votos importa. Minha cobrança é que os acordos venham acompanhados de compromissos públicos."),
    (r"stf|supremo|justiça|ministro", "Na minha leitura, esse tema exige respeito à separação de Poderes, decisões bem fundamentadas e critérios claros, aplicados da mesma forma a todos."),
    (r"uti|hospital|saúde|alta médica|internação", "Aqui, mesmo com o interesse dos eleitores de direita, minha referência é o boletim médico. A recuperação deve ser acompanhada sem especulação."),
    (r"segurança|polícia|crime|violência", "Na minha leitura, segurança pública exige proteção à população, respeito à lei e avaliação de resultados. O anúncio precisa vir acompanhado de indicadores verificáveis."),
    (r"educação|escola|universidade", "Na minha leitura, a prioridade deve ser a aprendizagem e a aplicação transparente dos recursos. É importante conhecer os critérios, os resultados esperados e a forma de avaliação."),
    (r"juros|inflação|economia|pib|dólar", "Minha análise econômica enfatiza estabilidade de preços, responsabilidade fiscal e previsibilidade. Vale acompanhar os dados oficiais e os efeitos concretos sobre famílias e empresas."),
    (r"energia|transporte|saneamento|habitação", "Na minha leitura, é preciso avaliar o custo, a qualidade do serviço e a execução da política. Resultados e contratos devem ser transparentes."),
    (r"eleiç|candid|alianç|partido", "Para o eleitor de direita, vale observar os compromissos assumidos e cobrar que as lideranças expliquem como pretendem colocá-los em prática."),
)
FALLBACK = "Na minha leitura, o ponto central é saber quem será afetado, quais são os custos e quais mecanismos de fiscalização existem. A análise depende desses dados."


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
        intro = " ".join(part for part in (headline, hook["frase"], factual, attribution) if part)
        comment = next((comment for term, comment in COMMENTS if re.search(term, title+" "+summary, re.I)), FALLBACK)
        lines.extend([
            dict(cena="abertura" if index==1 else "cartaz", quem="bia", rotulo=f"{index}/{len(stories)} • NOTÍCIA", nome=title, fonte=source, detalhe=hook["frase"], fala=intro, legenda=intro),
            dict(cena="cartaz", quem="bira", rotulo=f"{index}/{len(stories)} • OPINIÃO", nome=title, fonte="Análise conservadora", fala=comment, legenda=comment),
        ])
        metadata.append(dict(numero=index,gancho=hook["id"],frase=hook["frase"],titulo=title,fonte=source,link=story["link"]))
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
