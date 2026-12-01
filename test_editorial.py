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
