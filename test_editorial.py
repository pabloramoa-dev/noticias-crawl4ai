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
        self.assertEqual(script["duracao_referencia_segundos"],100)
        self.assertIn("SIGA",script["falas"][-1]["chamada"])

    def test_ganchos_sem_repeticao_edicao(self):
        stories=[dict(self.story,link=f"https://example.org/{i}",titulo=f"Governo anuncia proposta número {i}") for i in range(5)]
        result=build({"coleta":self.now.isoformat(),"noticias":stories})
        ids=[m["gancho"] for m in result["metadados_editoriais"]]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(sum(f["quem"]=="bira" for f in result["falas"]),5)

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
        draft={"fala":"Segundo CartaCapital, o projeto prevê uma transição de cinco anos para a nova tributação das empresas. Esse prazo é importante porque permite que as empresas adaptem seus processos ao novo sistema. A análise deve observar se as regras de transição reduzem a incerteza, sem presumir que isso acontecerá.","tipo":"analise","evidencias":[{"id":"1","trecho":"O projeto prevê uma transição de cinco anos para a nova tributação das empresas."}]}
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
