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
