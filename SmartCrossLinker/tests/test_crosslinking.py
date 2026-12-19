import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from smart_cross_linker import Topic, load_topics, suggest, OllamaEmbedder
from smart_cross_linker.corpus import canonical_route
from smart_cross_linker.embeddings import chunks
from smart_cross_linker.cli import main

ROOT = Path(__file__).resolve().parents[1]

def topic(name, text, version="1", locale="en", destinations=()):
    return Topic(name+".md", "/"+name+"/", name, text, version, locale, destinations)

class CorpusTests(unittest.TestCase):
    def test_demo(self):
        docs, skipped = load_topics(ROOT/"examples/content")
        self.assertEqual((len(docs),len(skipped)),(9,1))
        self.assertNotIn("/docs/v1/draft/",[t.route for t in docs])
    def test_manifest_and_static_existing_link(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"a.md").write_text("---\ntitle: First\n---\nSSH public key [second](b.md).\n\n```sh\nSECRET_TOKEN\n```\n")
            (p/"b.md").write_text("---\ntitle: Second\n---\nSSH public key authentication.")
            (p/"hidden.md").write_text("Not published.")
            manifest=p/"routes.json"
            manifest.write_text(json.dumps({"a.md":"/published/a/","b.md":"/published/b/"}))
            docs,skipped=load_topics(p,manifest)
            self.assertEqual(len(skipped),1)
            self.assertNotIn("SECRET_TOKEN",docs[0].text)
            report=suggest(docs,mode="tfidf",min_score=0)
            self.assertEqual(report["pages"]["/published/a"]["related"],[])
            self.assertEqual(report["pages"]["/published/b"]["related"][0]["url"],"/published/a/")
            self.assertEqual(len(suggest(docs,mode="tfidf",min_score=0,include_existing=True)["pages"]["/published/a"]["related"]),1)
    def test_duplicate_and_missing_routes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"a.md").write_text("---\nslug: /same/\n---\nA")
            (p/"b.md").write_text("---\nslug: /same\n---\nB")
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                load_topics(p)
            (p/"b.md").write_text("No slug")
            with self.assertRaisesRegex(ValueError,"internal absolute path"):
                load_topics(p)
    def test_bad_routes(self):
        for route in ["https://example.org","//example.org","/a?x=y","/a#x","/a/../b","/%2fexample","/a\\b"]:
            with self.subTest(route=route), self.assertRaises(ValueError):
                canonical_route(route)
    def test_exclusions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name, flag in [("a","draft: true"),("b","noindex: true"),("c","crosslink: false")]:
                (p/(name+".md")).write_text("---\n"+flag+"\n---\nTest")
            self.assertEqual(len(load_topics(p)[1]),3)

class RankingTests(unittest.TestCase):
    def setUp(self):
        self.docs,_=load_topics(ROOT/"examples/content")
    def test_modes_scope_and_relevance(self):
        for mode in ["tfidf","lsi","hybrid"]:
            with self.subTest(mode=mode):
                r=suggest(self.docs,mode=mode,lsi_dimensions=4,top_k=3,min_score=.2)
                self.assertEqual(r["effective_method"],mode)
                self.assertEqual(r["pages"]["/docs/v1/database-backup"]["related"][0]["url"],"/docs/v1/recovery/")
                self.assertEqual(r["pages"]["/docs/v2/sftp"]["related"],[])
                self.assertEqual(r["pages"]["/de/docs/v1/ssh"]["related"],[])
                for key,page in r["pages"].items():
                    self.assertLessEqual(len(page["related"]),3)
                    for link in page["related"]:
                        target=r["pages"][canonical_route(link["url"])]
                        self.assertNotEqual(key,canonical_route(link["url"]))
                        self.assertEqual((page["version"],page["locale"]),(target["version"],target["locale"]))
                        self.assertGreaterEqual(link["score"],.2)
    def test_hybrid_formula_and_determinism(self):
        r=suggest(self.docs,lsi_dimensions=4,min_score=.1)
        self.assertEqual(r,suggest(self.docs,lsi_dimensions=4,min_score=.1))
        for page in r["pages"].values():
            for link in page["related"]:
                self.assertAlmostEqual(link["score"],.6*link["lexical_score"]+.4*link["semantic_score"],places=5)
    def test_tiny_corpus_fallback(self):
        r=suggest([topic("a","ssh key"),topic("b","ssh key")],mode="lsi")
        self.assertEqual(r["effective_method"],"tfidf")
        self.assertTrue(r["warnings"])
    def test_empty_corpus_and_vocabulary(self):
        self.assertEqual(suggest([])["pages"],{})
        r=suggest([topic("a","the and"),topic("b","of the")])
        self.assertFalse(r["pages"]["/a"]["related"])
    def test_fake_embeddings(self):
        class Fake:
            model="test"
            def encode(self,texts):
                return [[1,0],[1,0],[0,1]]
        r=suggest([topic("a","cryptography"),topic("b","authentication"),topic("c","gardening")],
                  mode="ollama",embedder=Fake(),semantic_weight=1,min_score=.5)
        self.assertEqual(r["pages"]["/a"]["related"][0]["url"],"/b/")
        self.assertEqual(r["config"]["embedding_model"],"test")
        self.assertEqual(r["pages"]["/a"]["related"][0]["lexical_score"],0)
    def test_invalid_vectors(self):
        class Fake:
            def encode(self,texts): return [[0,0],[1,1]]
        with self.assertRaisesRegex(ValueError,"embedding"):
            suggest([topic("a","ssh"),topic("b","key")],mode="ollama",embedder=Fake())
    def test_bad_parameters(self):
        for args in [{"top_k":0},{"min_score":1.1},{"semantic_weight":-1},{"lsi_dimensions":0}]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                suggest(self.docs,**args)

class OllamaTests(unittest.TestCase):
    def test_local_only(self):
        with self.assertRaisesRegex(ValueError,"Non-loopback"):
            OllamaEmbedder(base_url="https://external.example")
        self.assertEqual(OllamaEmbedder().endpoint,"http://127.0.0.1:11434/api/embed")
    def test_chunking_and_aggregation(self):
        provider=OllamaEmbedder(batch_size=1)
        spans=chunks("word "*1200)
        self.assertGreater(len(spans),1)
        self.assertTrue(all(len(s)<=1600 for s in spans))
        with patch.object(provider,"_embed",side_effect=lambda texts:np.tile([1.,0.],(len(texts),1))) as fn:
            np.testing.assert_allclose(provider.encode(["word "*1200,"second"]),[[1,0],[1,0]])
            self.assertEqual(fn.call_count,len(spans)+1)

class CliTests(unittest.TestCase):
    def test_output_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); content=p/"content"; content.mkdir()
            for name in ("a","b"):
                (content/(name+".md")).write_text("---\nslug: /"+name+"/\n---\nSSH authentication key.")
            before={f.name:f.read_bytes() for f in content.iterdir()}
            out=p/"out.json"
            self.assertEqual(main(["--content",str(content),"--output",str(out)]),0)
            self.assertEqual(json.loads(out.read_text())["schema_version"],1)
            self.assertEqual(before,{f.name:f.read_bytes() for f in content.iterdir()})
            snapshot=out.read_bytes()
            self.assertEqual(main(["--content",str(content),"--output",str(out),"--top-k","0"]),2)
            self.assertEqual(snapshot,out.read_bytes())

if __name__=="__main__":
    unittest.main()
