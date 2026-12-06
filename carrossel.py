"""Carrosséis jornalísticos independentes dos Reels. Sem segredos no repositório."""
import argparse, json, os, re, subprocess, time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
import requests
from PIL import Image, ImageDraw, ImageFont

TZ = ZoneInfo("America/Sao_Paulo")
OUT = Path("carrossel-out")
MODELOS = {
    "10": ["VOCÊ ACHA ISSO JUSTO?", "E AGORA, BRASIL?", "A PERGUNTA QUE FICA"],
    "13": ["A CONTA CHEGOU!", "QUEM GANHA E QUEM PERDE?", "QUANTO ISSO CUSTA AO BRASILEIRO?"],
    "20": ["OS NÚMEROS NÃO MENTEM", "O QUE FALOU × O QUE FEZ", "A INTERNET NÃO ESQUECE", "O DETALHE QUE QUASE NINGUÉM PERCEBEU"],
}
PROMPT = """Editor jornalístico. Escolha uma única pauta comprovada, de interesse público, adequada ao horário e aos modelos fornecidos.
Use manchete específica, forte, verdadeira, sem insinuar culpa, esconder contexto ou apresentar opinião como fato.
Prefira uma fonte oficial primária com conteúdo que sustente os fatos; não considere links de similaridade como confirmação.
Compare períodos equivalentes e informe a base de comparação; diferencie proposta de lei, aprovação e vigência.
Não invente declarações, valores, consequências, fotos ou fontes. Não use informações externas.
Responda JSON: {"modelo":"um dos modelos","titulo":"manchete até 90 caracteres","slides":[{"titulo":"até 48 caracteres","texto":"paráfrase factual até 220 caracteres","fonte":0,"evidencia":"trecho literal que fundamenta o texto"}],"pergunta":"pergunta aberta até 100 caracteres","tema":"título da pauta"}.
Exatamente quatro slides factuais distintos, cada evidência presente na fonte indicada. A pergunta não presume uma acusação. Se não houver material suficiente, responda {"skip":true}."""

def limpa(s):
    return " ".join(str(s or "").split())

def words(s):
    return set(re.findall(r"\w{4,}", s.casefold())) - {"sobre","para","como","entre","desta","desse","nesta","brasil","brasileiro","governo","política","pauta","notícia"}

def parecido(a,b):
    x,y=words(a),words(b)
    return bool(x and y and len(x&y)>=3 and len(x&y)/min(len(x),len(y))>=.65)

def fonte(entry):
    url=entry.get("link","")
    if urlsplit(url).scheme!="https":
        return None
    return {"nome":limpa(entry.get("fonte")), "url":url, "data":limpa(entry.get("data")),
            "texto":"\n".join(limpa(entry.get(k))[:n] for k,n in (("titulo",300),("resumo",500),("contexto_artigo",1800)))}

def gerar(slot, anteriores):
    from analise_ia import ask, providers
    report=json.loads(Path("boletim.json").read_text())
    for story in report.get("noticias",[]):
        if any(parecido(story.get("titulo",""),x) for x in anteriores):
            continue
        sources=[]
        for e in [story]+story.get("fontes_oficiais_relacionadas",[])[:2]+story.get("fontes_alternativas",[])[:2]:
            f=fonte(e)
            if f and f["url"] not in [x["url"] for x in sources]:
                sources.append(f)
        # Exigir pelo menos duas fontes candidatas; o editor deve validar o conteúdo de cada uma.
        if len(sources)<2:
            continue
        if any(f["url"] in x for f in sources for x in anteriores):
            continue
        if "groq" not in providers():
            return None
        draft=ask("groq",PROMPT,{"modelos":MODELOS[slot],"fontes":sources,"pauta":story.get("titulo")})
        if not isinstance(draft,dict) or draft.get("skip"):
            continue
        try:
            if draft["modelo"] not in MODELOS[slot] or len(draft["slides"])!=4:
                continue
            if not 8<=len(draft["titulo"])<=90 or not 8<=len(draft["pergunta"])<=100:
                continue
            for slide in draft["slides"]:
                f=sources[slide["fonte"]]
                if not 5<=len(slide["titulo"])<=48 or not 20<=len(slide["texto"])<=220:
                    raise ValueError("comprimento")
                if len(limpa(slide["evidencia"]))<16 or limpa(slide["evidencia"]).casefold() not in limpa(f["texto"]).casefold():
                    raise ValueError("evidência ausente")
                if any(n not in f["texto"] for n in re.findall(r"\d+(?:[.,]\d+)*",slide["texto"])):
                    raise ValueError("número sem evidência")
            if len({limpa(s["texto"]).casefold() for s in draft["slides"]})!=4:
                continue
            review=ask("groq","Revise factualidade: cada afirmação, título, números, período, pergunta e contexto devem ser integralmente sustentados pelas fontes. Reprove qualquer inferência não sustentada, omissão enganosa ou acusação. Responda somente {\"aprovado\":true} ou {\"aprovado\":false}.",{"rascunho":draft,"fontes":sources})
            if not isinstance(review,dict) or review.get("aprovado") is not True:
                continue
            draft["fontes"]=sources
            draft["tema"]=story["titulo"]
            return draft
        except (KeyError,IndexError,TypeError,ValueError):
            continue
    return None

def cfg():
    token=os.environ.get("IG_ACCESS_TOKEN","")
    user=os.environ.get("IG_USER_ID","")
    if not token or not user:
        raise RuntimeError("Credenciais Instagram ausentes")
    host="graph.instagram.com" if token.startswith("IG") else "graph.facebook.com"
    return "https://"+host+"/"+(os.environ.get("META_GRAPH_VERSION") or "v26.0"),user,token

def api(method,path,**params):
    base,_,token=cfg()
    try:
        r=requests.request(method,base+"/"+path,params=params if method=="GET" else None,
                           data=dict(params,access_token=token) if method!="GET" else None,
                           headers={"Authorization":"Bearer "+token},timeout=35)
        if not r.ok:
            raise RuntimeError("Meta HTTP "+str(r.status_code)+" na etapa "+path.rsplit("/",1)[-1])
        return r.json()
    except requests.RequestException:
        raise RuntimeError("Falha de conexão Meta; confira o perfil antes de repetir.") from None

def conta():
    _,user,_=cfg()
    if api("GET",user,fields="id,username").get("username","").casefold()!="odianapolitica":
        raise RuntimeError("Conta incorreta: publicação bloqueada.")
    return user

def historico(user,day):
    rows=api("GET",user+"/media",fields="id,caption,timestamp",limit=50).get("data",[])
    out=[]
    for r in rows:
        try:
            if datetime.fromisoformat(r["timestamp"]).astimezone(TZ).date()==day:
                out.append(r.get("caption") or "")
        except (ValueError,KeyError):
            pass
    return out

def header(day,slot):
    return f"Pauta Política do Dia | {day:%d/%m/%Y} | carrossel {slot}h"

def ja_publicado(rows,h):
    return any(limpa(x.split("\n",1)[0]).casefold()==h.casefold() for x in rows)

def font(size,bold=False):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf",size)

def texto(draw,text,xy,maxw,maxh,start=66,minsize=34,bold=False,color="#F9FAFB"):
    x,y=xy
    for size in range(start,minsize-1,-2):
        f=font(size,bold)
        lines=[]
        for para in str(text).split("\n"):
            line=""
            for w in para.split():
                trial=(line+" "+w).strip()
                if draw.textlength(trial,font=f)>maxw and line:
                    lines.append(line);line=w
                else: line=trial
            lines.append(line)
        step=int(size*1.27)
        if len(lines)*step<=maxh and all(draw.textlength(l,font=f)<=maxw for l in lines):
            for l in lines:
                draw.text((x,y),l,font=f,fill=color)
                y+=step
            return y
    raise ValueError("Texto excede área disponível")

def render(draft,day,slot):
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("slide-*.jpg"):
        f.unlink()
    slides=[(draft["modelo"],draft["titulo"],"DESLIZE PARA ENTENDER")]
    for s in draft["slides"]:
        f=draft["fontes"][s["fonte"]]
        slides.append((s["titulo"],s["texto"],"Fonte: "+f["nome"]))
    slides.append(("QUAL A SUA OPINIÃO?",draft["pergunta"],"Comente • Compartilhe • Siga @odianapolitica"))
    for i,(title,body,foot) in enumerate(slides,1):
        im=Image.new("RGB",(1080,1350),"#101922")
        d=ImageDraw.Draw(im)
        accent={"10":"#E84249","13":"#EAC65B","20":"#78BDF0"}[slot]
        d.rectangle((0,0,1080,20),fill=accent)
        d.rectangle((64,90,1016,182),fill="#233343")
        texto(d,"O DIA NA POLÍTICA",(87,111),720,60,38,28,True)
        d.text((880,115),f"{i:02d}/06",font=font(32,True),fill=accent)
        d.text((70,220),f"{day:%d/%m/%Y}  •  EDIÇÃO {slot}H",font=font(30),fill="#C1CDD5")
        d.rectangle((70,306,82,1085),fill=accent)
        y=texto(d,title,(110,330),880,350,84 if i in (1,6) else 66,40,True,accent)
        texto(d,body,(110,max(610,y+42)),880,440,70 if i==1 else 53,34,True if i==1 else False)
        d.rectangle((70,1130,1010,1135),fill=accent)
        texto(d,foot,(70,1160),940,110,34,25,True)
        d.text((70,1290),"@odianapolitica",font=font(28),fill="#C1CDD5")
        im.save(OUT/f"slide-{i:02d}.jpg",quality=94,subsampling=0)
    used=sorted({s["fonte"] for s in draft["slides"]})
    cap=header(day,slot)+"\n\n"+draft["titulo"]+"\n\n"+"\n".join(s["titulo"]+": "+s["texto"] for s in draft["slides"])+"\n\n"+draft["pergunta"]+"\nSiga @odianapolitica.\n\nFontes:\n"+"\n".join(draft["fontes"][i]["nome"]+": "+draft["fontes"][i]["url"] for i in used)
    if len(cap.encode("utf-16-le"))//2>2200:
        raise ValueError("Legenda ultrapassa limite; publicação bloqueada.")
    (OUT/"legenda.txt").write_text(cap,encoding="utf-8")
    (OUT/"editorial.json").write_text(json.dumps(draft,ensure_ascii=False,indent=2),encoding="utf-8")

def wait_ready(id):
    end=time.monotonic()+180
    while time.monotonic()<end:
        s=api("GET",id,fields="status_code").get("status_code")
        if s=="FINISHED": return
        if s in {"ERROR","EXPIRED"}: raise RuntimeError("Container "+s)
        time.sleep(5)
    raise RuntimeError("Container não ficou pronto.")

def publish(slot,day):
    user=conta()
    cap=(OUT/"legenda.txt").read_text()
    if ja_publicado(historico(user,day),header(day,slot)):
        print("Edição já publicada; encerrando.");return
    repo=os.environ["GITHUB_REPOSITORY"]
    tag="ig-carrossel-"+os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]
    files=sorted(OUT.glob("slide-*.jpg"))
    if len(files)!=6: raise RuntimeError("Carrossel incompleto.")
    if subprocess.check_output(["gh","api","repos/"+repo,"--jq",".visibility"],text=True).strip()!="public":
        raise RuntimeError("Repositório não público; mídia não disponível à Meta.")
    subprocess.run(["gh","release","create",tag,*map(str,files),"--repo",repo,"--title",tag,"--notes","Mídia temporária do carrossel"],check=True)
    try:
        children=[]
        for f in files:
            u=f"https://github.com/{repo}/releases/download/{tag}/{f.name}"
            child=api("POST",user+"/media",image_url=u,is_carousel_item="true")["id"]
            wait_ready(child);children.append(child)
        parent=api("POST",user+"/media",media_type="CAROUSEL",children=",".join(children),caption=cap)["id"]
        wait_ready(parent)
        if ja_publicado(historico(user,day),header(day,slot)):
            print("Edição já publicada; encerrando.");return
        mid=api("POST",user+"/media_publish",creation_id=parent)["id"]
        print("Carrossel publicado no @odianapolitica. ID:",mid)
        (OUT/"publicado.json").write_text(json.dumps({"media_id":mid,"edicao":header(day,slot)}))
    finally:
        subprocess.run(["gh","release","delete",tag,"--repo",repo,"--cleanup-tag","--yes"],check=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--slot",choices=MODELOS,required=True)
    p.add_argument("--curado")
    p.add_argument("--publicar",action="store_true")
    args=p.parse_args()
    now=datetime.now(TZ);day=now.date()
    if args.publicar:
        if not 0 <= (now - now.replace(hour=int(args.slot),minute=0,second=0,microsecond=0)).total_seconds() <= 4*3600:
            raise SystemExit("Fora da janela de publicação.")
        rows=historico(conta(),day)
        if ja_publicado(rows,header(day,args.slot)):
            print("Edição já publicada.");return
    else: rows=[]
    if args.curado:
        draft=json.loads(Path(args.curado).read_text())
        if draft.pop("data")!=day.isoformat() or draft["modelo"] not in MODELOS[args.slot]:
            raise SystemExit("Pedido manual vencido ou modelo incorreto.")
        if any(parecido(draft["tema"],line) for row in rows for line in row.splitlines()):
            print("Pauta já usada hoje; não publicar duplicidade.");return
    else:
        # Comparação linha a linha permite detectar títulos das cinco pautas dos Reels.
        draft=gerar(args.slot,[line for row in rows for line in row.splitlines()])
    if not draft:
        print("Sem pauta validada; carrossel não publicado.");return
    render(draft,day,args.slot)
    if args.publicar: publish(args.slot,day)

if __name__=="__main__":
    main()
