"""Acabamento isolado do Reel diário. Não muda apuração, vozes ou publicação."""
import argparse
from html import escape
import json
from pathlib import Path
import re
import unicodedata

import yaml

ASSETS = Path(__file__).resolve().parent / "visual"
SENSIVEL = re.compile(r"\b(morte|morreu|mortes|luto|v[íi]timas|massacre|chacina|falecimento|vel[óo]rio)\b",re.I)
EFEITO = re.compile(r"\b(passa[m]? a|entra em vigor|passará|prevê|terá|terão|teriam|deverá|devem|muda|altera|proíbe|autoriza|estende|aumenta|reduz)\b",re.I)
DATA = re.compile(r"\b(?:\d{1,2}/\d{1,2}/\d{4}|\d{1,2}(?:º)? de [a-zç]+ de \d{4})\b",re.I)
AUX = {"como","para","pelo","mais","esse","essa","disse","sobre","isso","este","desde","dessa","deste","foram","quando","notícia","também"}
BUBBLE = '<svg viewBox="0 0 200 140" aria-hidden="true"><path d="M29 17H172Q190 17 190 38V91Q190 111 169 111H90L48 137V111H29Q10 111 10 91V38Q10 17 29 17Z" fill="#D5EFE8" stroke="#126F6F" stroke-width="7"/><circle cx="57" cy="65" r="7" fill="#126F6F"/><circle cx="100" cy="65" r="7" fill="#126F6F"/><circle cx="143" cy="65" r="7" fill="#126F6F"/></svg>'


def clean(x):
    return " ".join(str(x or "").split())


def clause_words(text):
    return re.findall(r"[^\W\d_]+",text.casefold(),re.UNICODE)


def cue(text, previous=()):
    return next((w for w in clause_words(text) if len(w)>=5 and w not in AUX and w not in previous), "")


def destacar(roteiro):
    """Usa somente frases completas já presentes na fala de contexto."""
    pautas=roteiro["metadados_editoriais"]
    if len(pautas)!=1:
        raise ValueError("O estúdio diário requer exatamente uma reportagem")
    pauta=pautas[0]
    roteiro["sensivel_visual"]=bool(SENSIVEL.search(clean(pauta.get("titulo"))))
    for b in roteiro["falas"]:
        if b.get("cena")=="cta" and not roteiro["sensivel_visual"]:
            texto="Qual ponto dessa notícia você quer que a gente explique melhor? Comenta aqui e segue o Pauta Política do Dia."
            b.update(chamada="QUAL PONTO MERECE EXPLICAÇÃO?",sub="COMENTE E SIGA @ODIANAPOLITICA",fala=texto,legenda=texto)
        if b.get("quem")!="bira" or b.get("cena")!="cartaz":
            continue
        contexto=pauta.get("contexto_bira") or {}
        fala=clean(b.get("fala"))
        if not fala or not contexto.get("evidencia") or fala!=clean(contexto.get("fala")):
            continue
        # Delimitadores preservam números como 12,5 e abreviações com iniciais.
        frases=[v.strip() for v in re.split(r"(?<=[!?])\s+|(?<=[.!?])\s+(?=[A-ZÁÀÉÍÓÚÂÃÊÔÕÇ])",fala)]
        completas=[v for v in frases if 24<=len(v)<=190 and v[-1] in ".!?"]
        if not completas:
            continue
        primeiro=completas[0]
        segundo=next((v for v in completas[1:] if len(v)<=126 and len(primeiro)+len(v)<=265 and v!=primeiro),"")
        b["quadro_1"]=primeiro
        b["quadro_cue_1"]=cue(primeiro)
        if segundo:
            b["quadro_2"]=segundo
            b["quadro_cue_2"]=cue(segundo,clause_words(primeiro))
        datas=[DATA.search(v) for v in (primeiro,segundo)]
        evid=clean(contexto["evidencia"]).casefold()
        if all(datas) and datas[0][0]!=datas[1][0] and all(m[0].casefold() in evid for m in datas):
            b["quadro_titulo"]="Linha do tempo"
        elif EFEITO.search(primeiro):
            b["quadro_titulo"]="O que muda na prática"
        else:
            b["quadro_titulo"]="Entenda o contexto"
    return roteiro


def painel(d,abertura=False):
    if abertura:
        nome=clean(d.get("nome"))
        title="Notícia do dia"
        rows=[(nome,"")] if nome else []
    else:
        title=d.get("quadro_titulo") or "Entenda o contexto"
        rows=[(clean(d.get(f"quadro_{i}")),clean(d.get(f"quadro_cue_{i}"))) for i in (1,2)]
    rows=[(text,key) for text,key in rows if text]
    if not rows:
        return ""
    lin="".join(f'<div class="odp-linha{" odp-longa" if len(text)>100 else ""}" data-cue="{escape(key,quote=True)}">{escape(text)}</div>' for text,key in rows)
    fonte=clean(d.get("fonte"))
    credit=f'<div class="odp-fonte">Fonte: {escape(fonte)}</div>' if fonte else ""
    rotulo="MANCHETE" if abertura else "O DIA NA POLÍTICA"
    return (f'<section class="odp-tela{" odp-abertura" if abertura else ""}" data-qa-bounds="true">'
            f'<div class="odp-rot">{rotulo}</div><div class="odp-titulo">{escape(title)}</div>{lin}{credit}</section>')


def patch(motor, roteiro):
    """Instala extensões depois da colagem, no checkout temporário do motor."""
    src=motor.read_text(encoding="utf-8")
    css=(ASSETS/"estudio.css").read_text(encoding="utf-8")
    js=(ASSETS/"articulacao.js").read_text(encoding="utf-8")
    tag='def cena_cartaz(p, cena, bat):'
    anchor='\nJS_DUPLA ='
    if src.count(tag)!=1 or src.count(anchor)!=1:
        raise ValueError("Motor compartilhado mudou; valide antes de publicar")
    if 'C.FAB[\'abertura\'] = cena_cartaz' not in src:
        raise ValueError("Abertura editorial não instalada")
    # Renderiza o painel somente quando há conteúdo factual preparado. A colagem
    # de portal continua sendo a primeira opção; se faltar, o painel cite a fonte.
    src=src.replace(tag,tag.replace("cena_cartaz","_cartaz_original"),1)
    extra=f"""
from acabamento_diario import painel as _painel_odp
import re as _re_odp

def cena_cartaz(p, cena, bat):
    d=bat[cena['batidas'][0]]['dados']
    abrir=cena['tipo']=='abertura'
    if abrir and d.get('recorte') and Path(d['recorte']).is_file() and {{colagem}}:
        return _cartaz_original(p,cena,bat)
    miolo=_painel_odp(d,abrir)
    if not miolo:
        return _cartaz_original(p,cena,bat)
    return C._scene(cena,p,C.INK,C.paisagem(p['ceu'],'pol'+cena['id'],com_sol=False)+'<div class="qd-veu"></div>'+miolo)

_html_odp_base=html_comunicado
def html_comunicado(p, falante, boca_outro, extras):
    h=_html_odp_base(p,falante,boca_outro,extras)
    chave='  window.__timelines["main"] = tl;'
    if h.count(chave)!=1:
        raise RuntimeError('Ponto de articulação no HTML mudou')
    h=h.replace('</style>', {css!r}+'</style>',1)
    h=h.replace(chave, 'window.__ODP_SENSIVEL='+{json.dumps(roteiro["sensivel_visual"])!r}+';\\n'+{js!r}+'\\n'+chave, 1)
    h=_re_odp.sub(r'(<div class="cta-mascote">)<svg.*?</svg>',lambda m:m.group(1)+{BUBBLE!r},h,count=1,flags=_re_odp.S)
    return h

""".replace("{colagem}",str("jornal-colagem" in src))
    src=src.replace(anchor,"\n"+extra+anchor,1)
    compile(src,str(motor),"exec")
    motor.write_text(src,encoding="utf-8")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("motor",type=Path)
    p.add_argument("roteiro",type=Path)
    a=p.parse_args()
    doc=destacar(yaml.safe_load(a.roteiro.read_text(encoding="utf-8")))
    patch(a.motor,doc)
    a.roteiro.write_text(yaml.safe_dump(doc,allow_unicode=True,sort_keys=False),encoding="utf-8")
    print("Visual diário: braços articulados, quadro editorial e fecho verificado.")

if __name__=="__main__":
    main()
