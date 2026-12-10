from copy import deepcopy
import json
from pathlib import Path
import unittest

from clipping_v2.comparison import build, rank, render


FIXTURE = Path(__file__).parent / "fixtures/editorial-2026-12-10"


class EditorialComparison(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((FIXTURE / "collection.json").read_text(encoding="utf-8"))
        self.original = json.loads((FIXTURE / "original.json").read_text(encoding="utf-8"))

    def test_exact_input_preserves_baseline_and_links(self):
        result = build(self.report, self.original)
        self.assertEqual((result["collected"], result["eligible"]), (30, 20))
        self.assertEqual(result["original"], self.original["items"])
        self.assertEqual(build(self.report, self.original), result)
        fiscal, cbs, cbs_committee, direct_selic = result["proposed"][:4]
        self.assertEqual(fiscal["title"], "Pacote fiscal do governo")
        self.assertEqual({link["development"] for link in fiscal["links"]}, {
            "Aprovação na Câmara", "Exclusão da taxação de alta renda do agro",
        })
        self.assertIn("Senado aprova CBS", cbs["title"])
        self.assertIn("Comissão", cbs_committee["title"])
        self.assertTrue(direct_selic["title"].startswith("Copom mantém"))
        self.assertFalse(next(g for g in result["proposed"] if "Papai Noel" in g["title"])["selected"])
        self.assertIn("manifest.json", render(result))

    def test_rejects_different_input(self):
        self.report["sources"][0]["items"][0]["title"] += " alterado"
        with self.assertRaisesRegex(ValueError, "não corresponde"):
            build(self.report, self.original)

    def test_protects_numbers_entities_dates_and_stages(self):
        fiscal = build(self.report, self.original)["proposed"][0]["links"]
        for change in (
            {"title": fiscal[1]["title"] + " em 15%"},
            {"title": fiscal[1]["title"].replace("agro", "setor industrial")},
            {"published_at": "2026-12-08T22:49:00+00:00"},
        ):
            with self.subTest(change=change):
                items = deepcopy(fiscal)
                items[1].update(change)
                self.assertEqual(len(rank(items)), 2)
        base = {"module": "N3", "source_id": "ebc-economia", "source": "Agência Brasil",
                "published_at": "2026-12-10T10:00:00+00:00"}
        titles = [
            "Banco Central confirma manutenção da Selic em 13,75% pelo segundo mês",
            "Banco Central confirma manutenção da Selic em 13,50% pelo segundo mês",
            "Banco Central da Argentina confirma manutenção da Selic em 13,75% pelo segundo mês",
        ]
        items = [dict(base, url=f"https://example.org/{i}", title=title) for i, title in enumerate(titles)]
        self.assertEqual(len(rank(items)), 3)
