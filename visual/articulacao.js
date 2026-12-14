  // Piloto: SVG de duas ligações rígidas com dobradiça real no cotovelo.
  // O gesto segue o tempo do próprio episódio, sem outro motor de animação.
  function instalaBraco(prefixo, lado, manga, pele) {
    var svg=document.getElementById(prefixo+"-svg"), sign=lado==="D"?1:-1;
    var ombro=svg.getAttribute(lado==="D"?"data-ombro":"data-ombro-e").trim().split(" ").map(Number);
    var velho=svg.querySelector("#"+prefixo+"-braco"+lado), ns="http://www.w3.org/2000/svg";
    var tag=function(nome,attrs,pai){
      var x=document.createElementNS(ns,nome);
      Object.keys(attrs).forEach(function(k){x.setAttribute(k,attrs[k]);});
      (pai||svg).appendChild(x);
      return x;
    };
    var g=tag("g",{id:prefixo+"-articulado","aria-hidden":"true"});
    velho.before(g); velho.style.visibility="hidden";
    var contorno="#172838";
    var borda=tag("path",{fill:"none",stroke:contorno,"stroke-width":43,"stroke-linejoin":"round","stroke-linecap":"round"},g);
    var tecido=tag("path",{fill:"none",stroke:manga,"stroke-width":31,"stroke-linejoin":"round","stroke-linecap":"round"},g);
    var dobra=tag("path",{fill:"none",stroke:contorno,"stroke-width":4,"stroke-linecap":"round",opacity:.42},g);
    var mao=tag("g",{id:prefixo+"-punho-articulado"},g);
    var indicador=tag("g",{id:prefixo+"-indicador-articulado"},mao);
    var idContorno=tag("path",{fill:"none",stroke:contorno,"stroke-width":19,"stroke-linecap":"round"},indicador);
    var idPele=tag("path",{fill:"none",stroke:pele,"stroke-width":10,"stroke-linecap":"round"},indicador);
    var palma=tag("path",{d:"M-15 6 Q-24 -4 -19 -19 Q-15 -31 -4 -31 Q12 -34 19 -21 Q26 -9 15 6 Q4 16 -15 6Z",fill:pele,stroke:contorno,"stroke-width":6,"stroke-linejoin":"round"},mao);
    var riscos=tag("path",{d:"M-11 -13 Q-8 -20 -3 -21 M0 -12 Q4 -18 8 -18 M10 -9 Q12 -13 14 -13",fill:"none",stroke:contorno,"stroke-width":2.1,"stroke-linecap":"round"},mao);
    // Descanso, mão aberta, apontar e marcar um segundo ponto sem mover punho.
    var estados={
      neutro:{x:ombro[0]+sign*65,y:581,rot:sign*18,dedo:0,ponta:0,abre:0},
      palma:{x:ombro[0]+sign*127,y:531,rot:sign*39,dedo:0,ponta:0,abre:.8},
      aponta:{x:ombro[0]+sign*128,y:319,rot:sign*13,dedo:sign*13,ponta:1,abre:0},
      ajuste:{x:ombro[0]+sign*128,y:319,rot:sign*13,dedo:sign*47,ponta:1,abre:0}
    };
    var v=Object.assign({},estados.neutro), a=99, b=99;
    function atualizar(){
      var dx=v.x-ombro[0],dy=v.y-ombro[1],d0=Math.hypot(dx,dy),dist=Math.max(14,Math.min(a+b-2,d0));
      var ux=dx/d0,uy=dy/d0,wx=ombro[0]+ux*dist,wy=ombro[1]+uy*dist;
      var proj=(a*a-b*b+dist*dist)/(2*dist), aberto=Math.sqrt(Math.max(0,a*a-proj*proj));
      var bx=ombro[0]+ux*proj,by=ombro[1]+uy*proj;
      var ex=bx-sign*Math.abs(uy)*-aberto, ey=by-sign*(uy<0?-1:1)*ux*aberto;
      // A solução externa mantém o cotovelo longe do rosto. As duas partes não esticam.
      var caminho="M"+ombro[0]+" "+ombro[1]+" L"+ex+" "+ey+" L"+wx+" "+wy;
      borda.setAttribute("d",caminho); tecido.setAttribute("d",caminho);
      dobra.setAttribute("d","M"+(ex-sign*6)+" "+(ey-6)+" q"+(sign*9)+" "+1+" "+(sign*12)+" "+8);
      mao.setAttribute("transform","translate("+wx+" "+wy+") rotate("+v.rot+")");
      indicador.setAttribute("transform","rotate("+v.dedo+" 0 -17)");
      indicador.setAttribute("opacity",Math.min(1,v.ponta*3).toFixed(3));
      var alonga=31+24*v.ponta;
      var forma="M0 -19 Q"+(2+2*(1-v.ponta))+" "+(-alonga+8)+" 1 "+(-alonga);
      idContorno.setAttribute("d",forma);idPele.setAttribute("d",forma);
      riscos.setAttribute("opacity",(.18+.62*v.abre).toFixed(3));
      palma.setAttribute("transform","scale("+(1+.10*v.abre)+" "+(1-.08*v.abre)+")");
      g.dataset.pose=[ex,ey,wx,wy,v.rot,v.dedo,v.ponta].map(function(z){return z.toFixed(3);}).join(",");
    }
    atualizar();
    function vai(key,t,d){
      tl.to(v,Object.assign({},estados[key],{duration:d,ease:"sine.inOut",onUpdate:atualizar}),Math.max(0,t));
    }
    function diagonal(t,d,alvo){
      var pub="#"+prefixo+"-pupilas";
      tl.to(pub,{x:sign*(alvo?8:1),y:alvo?-7:0,duration:d,ease:"sine.inOut"},t);
    }
    function gesto(t,fim,temPalma){
      if(temPalma) vai("palma",t-.73,.39);
      vai("aponta",t-.30,.47);
      diagonal(Math.max(0,t-.19),.28,true);
      if (fim-t>1.85) vai("ajuste",t+.50,.38);
      var voltar=Math.max(t+.20,Math.min(t+1.33,fim-.58));
      vai("neutro",voltar,.55);
      diagonal(voltar,.35,false);
    }
    return {gesto:gesto,vai:vai};
  }
  var bracos={
    bia:instalaBraco("ap","D","#6D294B","#B46D4E"),
    bira:instalaBraco("bp","E","#203852","#D19872")
  };
  var palavrasGestos=Array.from(document.querySelectorAll(".lg-w[data-s]"));
  function alvoGestos(b,token,fallback){
    var achou=palavrasGestos.find(function(p){
      var s=Number(p.dataset.s);
      return s>b.ini+.23 && s<b.fim-.55 && p.textContent.toLowerCase().replace(/[^a-zà-ú]/g,"")===token;
    });
    return achou ? Number(achou.dataset.s) : b.ini+fallback;
  }
  // Cada personagem só gesticula na própria fala. Em temas sensíveis, fica em repouso.
  if (!window.__ODP_SENSIVEL) D.batidas.forEach(function (b,k) {
    var quem = window.__DUPLA.falante[k], arm=bracos[quem];
    var c=D.cenas.find(function(scene){return scene.batidas.some(function(ref){return ref.i===k;});});
    if(!arm||!c||b.fim-b.ini<1.8) return;
    if(c.tipo==="abertura"){
      arm.gesto(b.ini + .92,b.fim,false);
    }else if(c.tipo==="cartaz"){
      var card=document.querySelector("#"+c.id+" .odp-tela");
      if(!card) return;
      var key=card.querySelector("[data-cue]");
      var t=alvoGestos(b,key ? key.dataset.cue : "",Math.min(1.15,(b.fim-b.ini)/3));
      t=Math.max(b.ini+.43,Math.min(t,b.fim-1.13));
      if(b.fim-b.ini>=3.5 && t-b.ini>1.6) arm.vai("palma",b.ini+.30,.4);
      arm.gesto(t,b.fim,t-b.ini>=1);
    }else if(c.tipo==="cta"){
      arm.vai("palma",b.ini+.43,.50);
      arm.vai("neutro",Math.min(b.ini+1.8,b.fim-.55),.50);
    }
  });
  D.cenas.forEach(function (c) {
    var card=document.querySelector("#"+c.id+" .odp-tela");
    if(!card)return;
    var rows=Array.from(card.querySelectorAll(".odp-linha"));
    tl.fromTo(card,{opacity:0,y:26},{opacity:1,y:0,duration:.36,ease:"power2.out",immediateRender:false},c.ini);
    tl.fromTo(rows,{opacity:0,y:10},{opacity:1,y:0,duration:.25,stagger:.09,ease:"power2.out",immediateRender:false},c.ini+.16);
    rows.forEach(function(row,j){
      var b=D.batidas[c.batidas[0].i];
      var t=alvoGestos(b,row.dataset.cue,Math.min(.8+j,Math.max(.35,b.fim-b.ini-.6)));
      if(j)tl.to(rows[j-1],{backgroundColor:"#EEF4F7",borderColor:"#D7E5EC",duration:.27},t);
      tl.to(row,{backgroundColor:"#D5EFE8",borderColor:"#82B7AD",duration:.3,ease:"power2.out"},t);
    });
  });
