import unittest
from datetime import datetime, timezone
from coleta import rank, editorial_reason, CONFIG, same_event
from roteiro import build, HOOKS

class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.now(timezone.utc)
        self.story=dict(titulo="Governo divulga proposta de reforma tributária",resumo="O Congresso discutirá a proposta nesta semana.",fonte="CartaCapital",data=self.now.isoformat(),link="https://example.org/1")
    def test_fontes(self):
        self.assertEqual(len(CONFIG["progressistas"]),20)
        self.assertEqual(len(HOOKS),30)
    def test_filtro(self):
        self.assertTrue(editorial_reason(self.story))
    def test_historico(self):
        self.assertEqual(rank([self.story],[],[],self.now,[self.story]),[])
    def test_rank(self):
        self.assertLessEqual(rank([self.story],[],[],self.now)[0]["pontuacao"],100)
    def test_roteiro(self):
        script=build({"coleta":self.now.isoformat(),"noticias":[self.story]})
        self.assertEqual(script["falas"][0]["cena"],"abertura")
        self.assertTrue(script["falas"][0]["fala"].startswith(self.story["titulo"]))
        self.assertEqual(script["falas"][1]["quem"],"bira")
        self.assertEqual(script["duracao_referencia_segundos"],40)
        self.assertIn("SIGA",script["falas"][-1]["chamada"])

    def test_roteiro_contem_so_a_primeira_pauta_elegivel(self):
        stories=[dict(self.story,link=f"https://example.org/{i}",titulo=f"Governo anuncia proposta número {i}") for i in range(5)]
        result=build({"coleta":self.now.isoformat(),"noticias":stories})
        self.assertEqual(len(result["metadados_editoriais"]),1)
        self.assertEqual(result["titulo"],stories[0]["titulo"])
        self.assertEqual(result["metadados_editoriais"][0]["link"],stories[0]["link"])
        self.assertEqual(sum(f["quem"]=="bira" for f in result["falas"]),1)
        self.assertNotIn(stories[1]["titulo"],str(result))
        self.assertEqual(result["falas"][0]["rotulo"],"NOTÍCIA DO DIA")

    def test_sem_pauta_nao_gera_edicao(self):
        with self.assertRaisesRegex(ValueError,"pauta elegível"):
            build({"coleta":self.now.isoformat(),"noticias":[]})

    def test_coleta_escolhe_a_lider_do_ranking(self):
        historias = [self.story, dict(self.story, titulo="Senado aprova orçamento para saúde e educação",
                                      resumo="Cidadãos terão novo prazo para acessar o benefício público.",
                                      link="https://example.org/2", corpo_disponivel=True)]
        resultado = rank(historias, [], [], self.now, limit=1)
        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["link"], historias[1]["link"])

    def test_fonte_sem_repeticao(self):
        for suffix in (" - Diário do Poder", " – Diário do Poder", " | Diário do Poder", " — Diário do Poder", " | Diário do Poder. Fonte: Diário do Poder."):
            with self.subTest(suffix=suffix):
                title="Carlos rejeita diálogo do PL com Lula"
                story=dict(self.story,titulo=title+suffix,fonte="Diário do Poder",resumo=title+suffix)
                script=build({"coleta":self.now.isoformat(),"noticias":[story]})
                first=script["falas"][0]
                self.assertEqual(first["nome"],title)
                self.assertEqual(first["fonte"],"Diário do Poder")
                self.assertEqual(first["fala"].casefold().count("diário do poder"),1)
                self.assertEqual(first["legenda"],first["fala"])
                self.assertEqual(first["fala"].count(title),1)
                self.assertFalse(any(f["quem"] == "bira" for f in script["falas"]))
    def test_mencao_factual_da_fonte_preservada(self):
        story=dict(self.story,titulo="Diário do Poder entrevista senador",fonte="Diário do Poder",resumo="O senador comentou a proposta.")
        first=build({"coleta":self.now.isoformat(),"noticias":[story]})["falas"][0]
        self.assertEqual(first["fala"].count("Diário do Poder"),1)
        self.assertIn("entrevista senador",first["fala"])

    def test_luto_contexto_especifico(self):
        story=dict(self.story,titulo="Morre Eunício Oliveira, ex-presidente do Senado",
            resumo="O deputado faleceu em Brasília aos 74 anos.",
            contexto_artigo="Eunício Oliveira presidiu o Senado entre 2017 e 2019 e exerceu quatro mandatos como deputado federal.")
        script=build({"coleta":self.now.isoformat(),"noticias":[story]})
        comment=next(f for f in script["falas"] if f["quem"]=="bira")
        self.assertIn("quatro mandatos",comment["fala"])
        self.assertNotIn("reunir votos",comment["fala"])
        self.assertIn("CONTEXTO",comment["rotulo"])
        self.assertEqual(script["metadados_editoriais"][0]["contexto_bira"]["link"],story["link"])

    def test_sem_contexto_nao_inventa(self):
        story=dict(self.story,titulo="Senado publica nota de pesar",resumo="Senado publica nota de pesar.")
        script=build({"coleta":self.now.isoformat(),"noticias":[story]})
        self.assertFalse(any(f["quem"]=="bira" for f in script["falas"]))
        self.assertIsNone(script["metadados_editoriais"][0]["contexto_bira"])

    def test_ia_evidencia_e_revisao(self):
        from unittest.mock import patch
        from analise_ia import elaborate
        story=dict(self.story, contexto_artigo="O projeto prevê uma transição de cinco anos para a nova tributação das empresas.")
        draft={"fala":"O projeto prevê uma transição de cinco anos para a nova tributação das empresas. Esse prazo é importante porque permite que as empresas adaptem seus processos ao novo sistema. A análise deve observar se as regras de transição reduzem a incerteza, sem presumir que isso acontecerá.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos para a nova tributação das empresas."}]}
        review={"aprovado":True,"fatos_sustentados":True,"nota":{"pertinencia":30,"fundamentacao":25,"novidade":20,"profundidade":15,"clareza":10}}
        with patch("analise_ia.providers",return_value=["gemini","groq"]), patch("analise_ia.ask",side_effect=[draft,review]) as call:
            result=elaborate(story, self.story["titulo"])
            self.assertEqual(result["nota"],100)
            self.assertEqual(call.call_args_list[1].args[0],"groq")
            self.assertEqual(result["evidencias"][0]["link"],story["link"])
        from analise_ia import valid_draft, dossier, review_score
        draft["evidencias"][0]["trecho"]="O projeto prevê uma transição de vinte anos para a tributação."
        self.assertIsNone(valid_draft(draft,dossier(story,self.story["titulo"])))
        review["fatos_sustentados"]=False
        self.assertIsNone(review_score(review))

    def test_ia_sem_chave_nao_chama_rede(self):
        from unittest.mock import patch
        from analise_ia import elaborate
        with patch.dict("os.environ",{},clear=True), patch("analise_ia.urllib.request.urlopen") as network:
            self.assertIsNone(elaborate(self.story,self.story["titulo"]))
            network.assert_not_called()

    def test_ia_cota_gratuita_429_e_resposta_invalida(self):
        import io, json, urllib.error
        from unittest.mock import patch
        import analise_ia
        env={"GROQ_API_KEY":"k","GROQ_FREE_TIER_CONFIRMED":"true"}
        ok=io.BytesIO(json.dumps({"choices":[{"message":{"content":'{"aprovado":true}'}}]}).encode())
        limited=urllib.error.HTTPError("u",429,"limite",{"retry-after":"1"},io.BytesIO(b"{}"))
        bad=io.BytesIO(json.dumps({"choices":[{"message":{"content":"sem json"}}]}).encode())
        with patch.dict("os.environ",env,clear=True), patch.object(analise_ia,"_unavailable",set()), \
             patch.object(analise_ia,"_calls",0), patch("analise_ia.time.sleep"), \
             patch("analise_ia.urllib.request.urlopen",side_effect=[limited,ok,bad]) as net:
            self.assertEqual(analise_ia.ask("groq","x",{}),{"aprovado":True})
            self.assertIsNone(analise_ia.ask("groq","x",{}))
            self.assertIn("groq",analise_ia.providers())
            self.assertEqual(net.call_count,3)
            body=json.loads(net.call_args_list[0].args[0].data)
            self.assertNotIn("Python-urllib",net.call_args_list[0].args[0].get_header("User-agent"))
            self.assertLessEqual(body["max_completion_tokens"],analise_ia.LIMITS["groq"]["saida"])

    def test_ia_dossie_cabe_na_cota_groq(self):
        from analise_ia import dossier, LIMITS
        longo="Texto factual da reportagem. "*400
        extra=[dict(link=f"https://example.org/x{i}",fonte="F",titulo="t"*400,resumo="r"*900,contexto_artigo=longo) for i in range(2)]
        story=dict(self.story,contexto_artigo=longo,fontes_oficiais_relacionadas=extra,fontes_alternativas=extra[::-1])
        import json
        tamanho=len(json.dumps(dossier(story,self.story["titulo"]),ensure_ascii=False))
        self.assertLess(tamanho//3+LIMITS["groq"]["saida"]+1500,8000)

    def test_bira_sem_prefixo_e_fonte_visual(self):
        from unittest.mock import patch
        story=dict(self.story, titulo="Congresso discute reforma tributária", resumo="O Congresso discutirá a proposta nesta semana.", fonte="InfoMoney",
            contexto_artigo="A reforma tributária prevê cinco anos de transição para adaptação das empresas ao novo sistema.")
        with patch("roteiro.elaborate",return_value=None):
            script=build({"coleta":self.now.isoformat(),"noticias":[story]})
        comment=next(f for f in script["falas"] if f["quem"]=="bira")
        self.assertNotIn("Mais contexto",comment["fala"])
        self.assertNotIn("Mais detalhes",comment["fala"])
        self.assertNotIn("InfoMoney",comment["fala"])
        self.assertEqual(comment["fonte"],"InfoMoney")
        self.assertIn("InfoMoney",script["falas"][0]["fala"])

    def test_ia_rejeita_prefixo_repetido(self):
        from analise_ia import valid_draft, dossier
        story=dict(self.story,contexto_artigo="O projeto prevê uma transição de cinco anos para a nova tributação das empresas.")
        draft={"fala":"Mais contexto de CartaCapital: o projeto prevê uma transição de cinco anos para a nova tributação das empresas. Esse prazo permite examinar os custos de adaptação e o calendário de mudanças. É importante acompanhar as regras de transição antes de tirar conclusões sobre seus efeitos.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos para a nova tributação das empresas."}]}
        self.assertIsNone(valid_draft(draft,dossier(story,"Fonte: CartaCapital.")))

    def test_ia_gemini_sobrecarregado_usa_reserva_gratuita(self):
        import io, json, urllib.error
        from unittest.mock import patch
        import analise_ia
        env={"GEMINI_API_KEY":"k","GEMINI_FREE_TIER_CONFIRMED":"true"}
        busy=lambda:urllib.error.HTTPError("u",503,"ocupado",{},io.BytesIO(b"{}"))
        ok=io.BytesIO(json.dumps({"candidates":[{"content":{"parts":[{"text":'{"fala":""}'}]}}]}).encode())
        with patch.dict("os.environ",env,clear=True), patch.object(analise_ia,"_unavailable",set()), \
             patch.object(analise_ia,"_calls",0), patch.object(analise_ia,"_used",{"gemini":0,"groq":0}), \
             patch.dict(analise_ia.MODELS,{"gemini":"gemini-3.8-flash"}), \
             patch.dict(analise_ia.FALLBACK,{"gemini":["gemini-3.6-flash"]}), patch("analise_ia.time.sleep"), \
             patch("analise_ia.urllib.request.urlopen",side_effect=[busy(),ok]) as net:
            self.assertEqual(analise_ia.ask("gemini","x",{}),{"fala":""})
            self.assertIn("gemini-3.6-flash",net.call_args_list[-1].args[0].full_url)
            self.assertEqual(analise_ia._used["gemini"],2)

    def test_ia_revisao_guiada_corrige_rascunho(self):
        from unittest.mock import patch
        from analise_ia import elaborate
        story=dict(self.story, contexto_artigo="O projeto prevê uma transição de cinco anos para a nova tributação das empresas.")
        base="O projeto prevê uma transição de cinco anos para a nova tributação das empresas. "
        weak={"fala":base+"Isso certamente vai quebrar milhares de empresas e destruir empregos em todo o país, segundo a análise que fazemos aqui no programa de hoje com muita convicção e sem qualquer dúvida sobre o resultado final.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos"}]}
        good={"fala":base+"O prazo importa porque dá às empresas tempo para adaptar sistemas. Na leitura conservadora, a transição pode reduzir incerteza, mas o efeito concreto ainda depende das regras finais que deputados e senadores vão discutir e votar.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos"}]}
        bad_review={"aprovado":False,"fatos_sustentados":False,"nota":{"pertinencia":20,"fundamentacao":10,"novidade":10,"profundidade":8,"clareza":8},"motivo":"Consequência sem base."}
        ok_review={"aprovado":True,"fatos_sustentados":True,"nota":{"pertinencia":28,"fundamentacao":24,"novidade":17,"profundidade":12,"clareza":9},"motivo":"ok"}
        with patch("analise_ia.providers",return_value=["gemini","groq"]), patch("analise_ia.ask",side_effect=[weak,bad_review,good,ok_review]) as call:
            result=elaborate(story,self.story["titulo"])
        self.assertEqual(result["nota"],90)
        self.assertEqual(result["revisoes"],1)
        self.assertIn("Consequência sem base",call.call_args_list[2].args[2]["problemas"])

    def test_ia_trecho_com_reticencias_e_hifen(self):
        from analise_ia import literal
        texto="Ele afirmou que Rogério Marinho (PL-RN) deve vencer Davi Alcolumbre na disputa. \"Acho que temos votos\", disse o senador."
        self.assertTrue(literal("Rogério Marinho (PL‑RN) deve vencer Davi Alcolumbre ... “Acho que temos votos”",texto))
        self.assertFalse(literal("Davi Alcolumbre deve vencer Rogério Marinho",texto))
        self.assertFalse(literal("“Acho que temos votos” ... Rogério Marinho (PL-RN) deve vencer",texto))

    def test_ia_prioridade_e_limite(self):
        from unittest.mock import patch
        import analise_ia
        env = {"GROQ_API_KEY":"k","GROQ_FREE_TIER_CONFIRMED":"true","GEMINI_API_KEY":"k","GEMINI_FREE_TIER_CONFIRMED":"true"}
        with patch.dict("os.environ",env,clear=True), patch.object(analise_ia,"_unavailable",set()):
            self.assertEqual(analise_ia.providers(),["gemini","groq","qwen"])
            self.assertEqual(analise_ia.REQUEST_TIMEOUT,30)
            with patch.object(analise_ia,"_edition_started",None), patch("analise_ia._elaborate",side_effect=analise_ia.EditorialDeadline):
                self.assertIsNone(analise_ia.elaborate(self.story,self.story["titulo"]))

    def test_ia_revisor_independente_e_dossie_enxuto(self):
        from unittest.mock import patch
        from analise_ia import _elaborate, review_dossier
        story=dict(self.story, contexto_artigo="O projeto prevê uma transição de cinco anos para a nova tributação das empresas.")
        draft={"fala":"O projeto prevê uma transição de cinco anos para a nova tributação das empresas. Esse prazo é importante porque permite que as empresas adaptem seus processos ao novo sistema. A análise deve observar se as regras de transição reduzem a incerteza, sem presumir que isso acontecerá.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos"}]}
        with patch("analise_ia.providers",return_value=["groq"]), patch("analise_ia.ask",side_effect=[draft]) as call:
            self.assertIsNone(_elaborate(story,self.story["titulo"]))
            self.assertEqual(call.call_count,1)
        data={"manchete":"m","fala_bia":"b","fontes":[{"id":"1","texto":"a"},{"id":"2","texto":"b"}]}
        self.assertEqual([s["id"] for s in review_dossier(data,draft)["fontes"]],["1"])

    def test_ia_revisor_mede_novidade_contra_bia_e_nao_usa_memoria(self):
        from analise_ia import REVIEW
        self.assertIn("em relação à fala da Bia", REVIEW)
        self.assertIn("não use conhecimento próprio", REVIEW)

    def test_ia_qwen_revisa_groq_quando_gemini_cai(self):
        import io, json
        from unittest.mock import patch
        import analise_ia
        story=dict(self.story, contexto_artigo="O projeto prevê uma transição de cinco anos para a nova tributação das empresas.")
        draft={"fala":"O projeto prevê uma transição de cinco anos para a nova tributação das empresas. Esse prazo é importante porque permite que as empresas adaptem seus processos ao novo sistema. A análise deve observar se as regras de transição reduzem a incerteza, sem presumir que isso acontecerá.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos"}]}
        review={"aprovado":True,"fatos_sustentados":True,"nota":{"pertinencia":28,"fundamentacao":24,"novidade":17,"profundidade":12,"clareza":9},"motivo":"ok"}
        with patch("analise_ia.providers",return_value=["groq","qwen"]), patch("analise_ia.ask",side_effect=[draft,review]) as call:
            result=analise_ia._elaborate(story,self.story["titulo"])
        self.assertEqual([c.args[0] for c in call.call_args_list],["groq","qwen"])
        self.assertEqual(result["revisor_ia"],"qwen/qwen3.8-27b")
        env={"GROQ_API_KEY":"k","GROQ_FREE_TIER_CONFIRMED":"true"}
        body=io.BytesIO(json.dumps({"choices":[{"message":{"content":"<think>x</think>\n{\"aprovado\": true}"}}]}).encode())
        with patch.dict("os.environ",env,clear=True), patch.object(analise_ia,"_unavailable",set()), \
             patch.object(analise_ia,"_calls",0), patch("analise_ia.time.sleep"), \
             patch("analise_ia.urllib.request.urlopen",return_value=body) as net:
            self.assertEqual(analise_ia.ask("qwen","x",{}),{"aprovado":True})
            sent=json.loads(net.call_args.args[0].data)
            self.assertEqual(sent["model"],"qwen/qwen3.8-27b")
            self.assertNotIn("reasoning_effort",sent)

    def test_pauta_sem_assunto_repetido(self):
        from coleta import diverse
        def it(t, r, c=""):
            return {"titulo": t, "resumo": r, "contexto_artigo": c, "link": "https://example.org/" + t[:12]}
        stf = [it("STF retoma julgamento sobre dosimetria das penas do 8 de janeiro", "Plenário analisa recurso que pode reduzir penas de condenados pelos atos de 8 de janeiro.", "O Supremo retomou o julgamento da dosimetria das penas aplicadas aos condenados pelos atos de 8 de janeiro de 2023."),
               it("Moraes vota contra reduzir penas de condenados pelos atos golpistas", "Relator manteve a dosimetria aplicada aos réus do 8 de janeiro.", "Alexandre de Moraes votou para manter a dosimetria das penas dos condenados pelo 8 de janeiro."),
               it("Fux pede vista e suspende análise da revisão de penas do 8/1", "Pedido de vista interrompe julgamento sobre dosimetria no STF.", "O ministro Luiz Fux pediu vista no julgamento sobre a dosimetria das penas do 8 de janeiro.")]
        outras = [it("Câmara aprova reforma do setor elétrico", "Texto muda regras de tarifas de energia.", "A Câmara aprovou a reforma do setor elétrico."),
                  it("Governo anuncia bloqueio de R$ 5 bilhões no Orçamento", "Fazenda detalha contingenciamento.", "O governo anunciou bloqueio de despesas no Orçamento."),
                  it("STF decide sobre porte de maconha para uso pessoal", "Corte define critério de quantidade.", "O Supremo concluiu julgamento sobre porte de maconha."),
                  it("Senado aprova PEC da segurança pública", "Proposta cria fundo e integra polícias.", "O Senado aprovou a PEC da segurança pública."),
                  it("Alcolumbre marca sabatina de indicado ao TCU", "Sabatina ocorre na próxima semana.", "Alcolumbre marcou a sabatina do indicado ao Tribunal de Contas da União.")]
        filler = [it(f"Tema {i} {t}", f"Detalhes sobre {t}.", f"A matéria trata de {t}.") for i, t in enumerate(
            "imposto de renda|indústria naval|arcabouço fiscal|concessão de rodovias|fraude no INSS|juros e inflação|agência reguladora|cassação de prefeito|Bolsa Família|CPI das bets|crise diplomática|gastos tributários".split("|"))]
        ranked = [stf[0], stf[1], outras[0], stf[2]] + outras[1:]
        escolhidas = diverse(ranked, 5, ranked + filler)
        self.assertEqual(len(escolhidas), 5)
        self.assertEqual(sum("penas" in x["titulo"] for x in escolhidas), 1)
        self.assertIn(outras[2], escolhidas)

    def test_pauta_agrupada_por_ia(self):
        from unittest.mock import patch
        import coleta
        def it(t):
            return {"titulo": t, "resumo": "", "link": "https://example.org/" + t[:15]}
        s = [it("Moraes vota a favor de lei que pode reduzir pena de Bolsonaro"), it("Toffoli segue Moraes e STF tem 2 votos para validar Lei da Dosimetria"),
             it("Zanin vota contra escolas cívico-militares"), it("Pesquisa Gerp sobre a Câmara"), it("Discurso de Lula no Mercosul"),
             it("PF e PRF serão comandadas pelo Ministério da Segurança Pública"), it("Lei da Dosimetria: o que muda")]
        grupos = {"grupos": [["0", "1", "6"], ["2"], ["3"], ["4"], ["5"]]}
        with patch("analise_ia.providers", return_value=["groq"]), patch("analise_ia.ask", return_value=grupos):
            escolhidas = coleta.distinct(s, 5)
        self.assertEqual([x["titulo"] for x in escolhidas], [s[i]["titulo"] for i in (0, 2, 3, 4, 5)])
        with patch("analise_ia.providers", return_value=["groq"]), patch("analise_ia.ask", return_value={"grupos": [["0"]]}):
            self.assertEqual(coleta.distinct(s, 5), s[:5])


class WorkflowDiarioTests(unittest.TestCase):
    def test_um_unico_canal_de_publicacao(self):
        import yaml
        from pathlib import Path
        root = Path(__file__).with_name(".github") / "workflows"
        reel = yaml.load((root/"noticias.yml").read_text(), Loader=yaml.BaseLoader)
        carousel = yaml.load((root/"carrosseis.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(reel["on"]["schedule"], [{"cron": "47 15 * * *", "timezone": "America/Sao_Paulo"}])
        self.assertEqual(reel["on"]["workflow_dispatch"]["inputs"]["edicao_regular"]["options"], ["nenhuma", "18h"])
        self.assertIn("client_payload.edicao == '18h'", reel["jobs"]["coleta"]["if"])
        self.assertIn("client_payload.edicao == '18h'", reel["jobs"]["instagram"]["if"])
        self.assertEqual(set(carousel["on"]), {"workflow_dispatch"})
        self.assertEqual(carousel["permissions"], {"contents": "read"})
        self.assertNotIn("--publicar", (root/"carrosseis.yml").read_text())

    def test_legenda_por_dia_e_deduplicacao_formato_legado(self):
        from pathlib import Path
        import re
        import types
        from unittest.mock import patch
        workflow = (Path(__file__).with_name(".github")/"workflows"/"noticias.yml").read_text()
        source = re.search(r"cat > politica_legenda.py <<'PY'\n(.*?)^          PY$", workflow, re.M | re.S)[1]
        from textwrap import dedent
        meta = types.ModuleType("src.previsao.publish.instagram")
        meta._cfg = lambda: ("test", "test", "test", "")
        meta.base_url = lambda _: "https://example.org"
        ns = {"__name__": "teste"}
        with patch.dict("sys.modules", {meta.__name__: meta}):
            exec(dedent(source), ns)
        caption = "Pauta Política do Dia | 14/12/2026 | notícia do dia"
        story = {"numero":1,"titulo":"Pauta da Câmara","fonte":"Agência Câmara"}
        script = {"metadados_editoriais":[story], "data_edicao":"2026-12-14"}
        self.assertIn("\nFonte: Agência Câmara", ns["montar_legenda"](caption, script))
        with self.assertRaises(ValueError):
            ns["montar_legenda"](caption, dict(script, metadados_editoriais=[story, story]))
        with self.assertRaises(ValueError):
            ns["montar_legenda"](caption, dict(script, data_edicao="2026-12-13"))
        for edition in ("edição das 8h", "edição das 18h", "carrossel 13h", "notícia do dia"):
            with self.subTest(edition=edition), patch("requests.get") as get:
                get.return_value.json.return_value={"data":[{"caption":f"Pauta Política do Dia | 14/12/2026 | {edition}\nTítulo"}]}
                self.assertTrue(ns["edicao_publicada"](caption))
        with patch("requests.get") as get:
            get.return_value.json.return_value={"data":[{"caption":"Pauta Política do Dia | 13/12/2026 | edição das 18h"}]}
            self.assertFalse(ns["edicao_publicada"](caption))

    def test_recorte_do_portal_e_ligado_a_abertura_da_noticia_unica(self):
        from pathlib import Path
        from recortes_reportagens import anexar_recorte
        report = {"coleta": "2026-12-14T18:00:00Z", "noticias": [
            {"titulo":"Câmara publica proposta de orçamento", "resumo":"Câmara publica proposta de orçamento",
             "fonte":"Agência Câmara", "link":"https://example.org/orcamento"}]}
        intro, cta = build(report)["falas"]
        self.assertEqual(intro["rotulo"], "NOTÍCIA DO DIA")
        self.assertTrue(anexar_recorte([intro, cta],1,Path("/tmp/pauta-1.png"),"14/12/2026"))
        self.assertEqual(intro["recorte"],"/tmp/pauta-1.png")
        self.assertEqual(intro["data_recorte"],"14/12/2026")
        self.assertNotIn("recorte",cta)
        self.assertFalse(anexar_recorte([intro, cta],2,Path("/tmp/pauta-2.png"),"14/12/2026"))

    def test_quadro_visual_usa_a_fala_com_evidencia_e_preserva_a_fonte(self):
        from acabamento_diario import destacar, painel
        fala = "O prazo para inscrição foi estendido pela agência. A mudança vale apenas para pedidos novos."
        pauta = {"titulo":"Agência altera prazo","contexto_bira":{"fala":fala,"evidencia":"A mudança vale apenas para pedidos novos."}}
        doc = {"metadados_editoriais":[pauta],"falas":[{"quem":"bira","cena":"cartaz","fala":fala,"fonte":"Agência & Jornal"}]}
        cena=destacar(doc)["falas"][0]
        self.assertEqual(cena["quadro_1"],"O prazo para inscrição foi estendido pela agência.")
        self.assertEqual(cena["quadro_2"],"A mudança vale apenas para pedidos novos.")
        self.assertIn("Agência &amp; Jornal",painel(cena))
        self.assertIn("data-cue=",painel(cena))

    def test_sem_evidencia_nao_inventa_quadro(self):
        from acabamento_diario import destacar, painel
        doc={"metadados_editoriais":[{"titulo":"Câmara vota texto"}],"falas":[{"quem":"bira","cena":"cartaz","fala":"Foi discutido um novo prazo."}]}
        self.assertEqual(painel(destacar(doc)["falas"][0]),"")
        self.assertIn("&lt;teste&gt;",painel({"nome":"<teste>","fonte":"Agência"},abertura=True))
        doc["metadados_editoriais"].append({})
        with self.assertRaises(ValueError):
            destacar(doc)

    def test_linha_do_tempo_exige_duas_datas_na_propria_evidencia(self):
        from acabamento_diario import destacar
        fala="O texto foi sancionado em 26 de novembro de 2025. Ele entra em vigor em 1 de janeiro de 2026."
        contexto={"fala":fala,"evidencia":"A norma foi sancionada em 26 de novembro de 2025."}
        def titulo():
            doc={"metadados_editoriais":[{"titulo":"Nova regra","contexto_bira":contexto}],
                 "falas":[{"quem":"bira","cena":"cartaz","fala":fala}]}
            return destacar(doc)["falas"][0]["quadro_titulo"]
        self.assertNotEqual(titulo(),"Linha do tempo")
        contexto["evidencia"] += " Vigência em 1 de janeiro de 2026."
        self.assertEqual(titulo(),"Linha do tempo")

    def test_workflows_sem_chaves_yaml_duplicadas(self):
        import yaml
        from pathlib import Path

        class LoaderSemDuplicatas(yaml.BaseLoader):
            pass

        def construir(loader, node):
            data = {}
            for kn, vn in node.value:
                key = loader.construct_object(kn)
                if key in data:
                    raise ValueError(f"chave repetida: {key} na linha {kn.start_mark.line + 1}")
                data[key] = loader.construct_object(vn)
            return data

        LoaderSemDuplicatas.add_constructor("tag:yaml.org,2002:map", construir)
        for p in (Path(__file__).with_name(".github")/"workflows").glob("*.yml"):
            with self.subTest(p=p.name):
                yaml.load(p.read_text(encoding="utf-8"), Loader=LoaderSemDuplicatas)
