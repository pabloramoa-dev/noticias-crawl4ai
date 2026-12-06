"""Apply the approved editorial paper collage to the existing HyperFrames renderer."""
from pathlib import Path
p = Path("hyperframes/comunicado_dupla.py")
src = p.read_text(encoding="utf-8")
start = src.index("    nome = d.get('nome', '')", src.index("def cena_cartaz("))
scene = '''    arquivo = d.get('recorte')
    if arquivo and Path(arquivo).is_file():
        import base64
        png = base64.b64encode(Path(arquivo).read_bytes()).decode('ascii')
        fonte = esc(d.get('fonte', ''))
        data = esc(d.get('data_recorte', ''))
        miolo = (
            C.paisagem(p['ceu'], 'ct' + cena['id'], com_sol=False)
            + '<div class="qd-veu"></div>'
            + '<div class="ct-card jornal-colagem" data-layout-allow-overlap="true">'
            + '<div class="jornal-papel-fundo"></div><div class="jornal-fita"></div>'
            + '<div class="ct-topo jornal-rotulo">' + esc(d.get('rotulo','NOTÍCIA')) + ' • NO NOTICIÁRIO</div>'
            + '<div class="jornal-fonte">' + fonte + (' • ' + data if data else '') + '</div>'
            + '<div class="jornal-recorte"><img alt="Manchete original do portal" src="data:image/png;base64,' + png + '"/></div>'
            + '<svg class="jornal-tesoura" viewBox="0 0 180 100" aria-hidden="true">'
            + '<g stroke="#333b42" stroke-width="5" stroke-linejoin="round"><path d="M82 47 L8 18 L113 47 L8 76 L82 52" fill="#bfc4c5"/>'
            + '<circle cx="133" cy="26" r="20" fill="none" stroke="#b72835" stroke-width="12"/><circle cx="133" cy="74" r="20" fill="none" stroke="#b72835" stroke-width="12"/><path d="M110 37L83 50L110 62" fill="none" stroke="#b72835" stroke-width="9"/><circle cx="83" cy="50" r="5" fill="#333b42"/></g></svg>'
            + '<svg class="jornal-marca" viewBox="0 0 200 50" preserveAspectRatio="none"><path d="M3 32 Q85 7 194 28 M12 39 Q105 18 185 35" fill="none" stroke="#b72835" stroke-width="5" stroke-linecap="round"/></svg>'
            + '<div class="jornal-credito">MANCHETE ORIGINAL • ' + fonte + '</div></div>'
        )
        return C._scene(cena, p, C.INK, miolo)
'''
src = src[:start] + scene + src[start:]
css = r"""
.jornal-colagem { top:245px!important; left:65px!important; right:65px!important; height:675px; box-sizing:border-box; padding:28px 42px!important; isolation:isolate; border:0!important; border-radius:6px!important; background:#b59062!important; box-shadow:0 12px 22px #263d4c50!important; background-image:repeating-linear-gradient(112deg,#fff0 0px,#fff0 4px,#ffffff0b 5px,#00000008 6px)!important; }
.jornal-papel-fundo { position:absolute; inset:45px 14px 36px 19px; z-index:-1; transform:rotate(-1.5deg); background:repeating-linear-gradient(0deg,#f5edda 0px,#f5edda 33px,#a39b8740 34px,#f5edda 36px); clip-path:polygon(0 2%,7% 0,14% 2%,23% 0,37% 3%,50% 0,68% 2%,81% 0,100% 2%,99% 20%,100% 48%,98% 74%,100% 100%,82% 97%,68% 100%,52% 98%,34% 100%,18% 97%,0 100%,2% 75%,0 50%,1% 25%); }
.jornal-fita { position:absolute; top:10px; right:57px; width:160px; height:44px; background:#e4cc8ca8; transform:rotate(8deg); }
.jornal-rotulo { position:relative; z-index:2; font-size:37px!important; border:0!important; border-radius:3px!important; background:#a62831!important; letter-spacing:1px!important; }
.jornal-fonte { font-family:BarlowCB,sans-serif; font-size:44px; color:#44352c; margin:22px 0 12px; }
.jornal-recorte { position:relative; height:350px; padding:16px; box-sizing:border-box; background:#fff; transform:rotate(-1deg); filter:drop-shadow(0 5px 5px #4c362e55); clip-path:polygon(0 2%,5% 0,12% 2%,23% 0,35% 1%,56% 0,74% 2%,92% 0,100% 1%,99% 18%,100% 43%,99% 75%,100% 98%,85% 100%,72% 98%,50% 100%,29% 98%,13% 100%,0 98%,1% 65%,0 40%); }
.jornal-recorte img { display:block; width:100%; height:100%; object-fit:contain; background:#fff; }
.jornal-tesoura { position:absolute; width:150px; height:90px; left:35px; top:320px; z-index:4; opacity:0; }
.jornal-marca { position:relative; display:block; width:200px; height:40px; margin:-8px auto 0; z-index:2; }
.jornal-credito { font-family:BarlowCB,sans-serif; font-size:31px; color:#534339; text-align:center; margin-top:12px; }
"""
src = src.replace("CSS_CARTAZ = '''", "CSS_CARTAZ = '''" + css, 1)
js = r"""
    var card = document.querySelector("#" + c.id + " .jornal-colagem");
    if (card) {
      var q = c.ini;
      var rec = card.querySelector(".jornal-recorte");
      var tes = card.querySelector(".jornal-tesoura");
      var marca = card.querySelector(".jornal-marca");
      tl.fromTo(card, {y:100,rotation:-3,opacity:0},{y:0,rotation:0,opacity:1,duration:.4,ease:"power2.out"},q);
      tl.fromTo(rec,{clipPath:"inset(0 100% 0 0)",rotation:-2},{clipPath:"inset(0 0% 0 0)",rotation:-1,duration:.8,ease:"power1.inOut"},q+.15);
      tl.fromTo(tes,{x:0,opacity:1,rotation:-5},{x:725,rotation:4,opacity:1,duration:.8,ease:"power1.inOut"},q+.15);
      tl.to(tes,{opacity:0,duration:.16},q+.95);
      tl.fromTo(marca,{clipPath:"inset(0 100% 0 0)",opacity:0},{clipPath:"inset(0 0% 0 0)",opacity:1,duration:.35},q+1.05);
      return;
    }
"""
anchor = '    // CARTAZ: o cartão sobe'
assert anchor in src
src = src.replace(anchor, js + "\n" + anchor, 1)
# Original generated paper rustle, mixed in the existing audio bus, no new licensed sound.
sound = '''    for c in cenas:
        if not p['batidas'][c['batidas'][0]]['dados'].get('recorte'):
            continue
        rng = np.random.default_rng(c['batidas'][0] + 42)
        n = int(.76 * SR)
        t = np.arange(n) / SR
        noise = rng.normal(0, 1, n)
        grain = np.diff(noise, prepend=0)
        envelope = np.sin(np.pi*t/.76)**2 * (.45 + .55*np.sin(2*np.pi*11*t)**2)
        paper = np.asarray(grain * envelope * .014, dtype=np.float32)
        k = int((c['ini']+.15)*SR)
        end = min(k+n, sx.n)
        if end > k:
            sx.bus[k:end] += paper[:end-k]
            sx.usados.append((round(c['ini']+.15,2), 'paper-rustle-original'))
'''
src = src.replace("    return sx\n", sound + "    return sx\n", 1)
compile(src, str(p), "exec")
p.write_text(src, encoding="utf-8")
