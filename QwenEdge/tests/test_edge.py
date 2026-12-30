import importlib.util
import io
import json
import tarfile
import unittest
from unittest.mock import patch

from edge.core import ROOT, CAT, valid_tag
from edge.retrieval import search, answer
from edge.experiments import pct
from edge.server import stream
from sync import pack


def module(path):
    spec = importlib.util.spec_from_file_location("testhelper", ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


monitor = module("11_power/monitor.py")
comparison = module("12_report/compare.py")


class Checks(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(CAT), 5)
        for data in CAT.values():
            self.assertRegex(data["sha256"], "^[0-9a-f]{64}$")
            self.assertRegex(data["rev"], "^[0-9a-f]{40}$")
            self.assertGreater(data["size"], 400000000)

    def test_workload(self):
        cases = json.loads((ROOT/"09_quality/cases.json").read_text(encoding="utf8"))
        self.assertEqual(len({c["q"] for c in cases}), 12)
        self.assertTrue(all(c["answers"] for c in cases))

    def test_first_result(self):
        self.assertIn("18080", search("设备 J7 的服务端口是多少？")[0][2])
        self.assertIn("19090", search("K2 的归档端口是多少？")[0][2])

    def test_no_evidence(self):
        self.assertIn("资料不足", answer("zxcvunknown1234"))

    def test_quantile(self):
        self.assertEqual(pct(list(range(20, 0, -1)), .95), 19)
        self.assertEqual(pct([3], .5), 3)

    def test_measure(self):
        s = monitor.parse("RAM 3456/7620MB GR3D_FREQ 43%@[612] gpu@49.5C cpu@45C VDD_IN 8200mW/7100mW")
        self.assertEqual(s["gpu_pct"], 43)
        self.assertEqual(s["ram_mb"], 3456)
        self.assertEqual(s["gpu_c"], 49.5)
        self.assertAlmostEqual(monitor.summarize([s]*4, 2)["approx_board_j"], 16.4)
        self.assertNotIn("approx_board_j", monitor.summarize([monitor.parse("RAM 1/2MB")]*5, 2))

    def test_sse(self):
        events = [dict(content=""),dict(content="模型"),dict(stop=True, timings=dict(prompt_n=8,
                  predicted_n=2, predicted_per_second=10, prompt_ms=33, draft_n=2, draft_n_accepted=1))]
        raw = "".join("data: "+json.dumps(e)+"\n\n" for e in events).encode()
        with patch("edge.server.request", return_value=io.BytesIO(raw)):
            self.assertEqual(stream("test", 2)["accepted"], 1)
        with patch("edge.server.request", return_value=io.BytesIO(raw)):
            with self.assertRaises(RuntimeError):
                stream("test", 5)

    def test_guard(self):
        with self.assertRaises(ValueError):
            valid_tag("../../outside")
        with self.assertRaises(ValueError):
            comparison.compare({"options":{"tokens":2}}, {"options":{"tokens":3}})

    def test_code_pack(self):
        import tempfile
        with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            from pathlib import Path
            name = Path(tmp.name)
        try:
            pack(name, False)
            with tarfile.open(name) as archive:
                names = archive.getnames()
                self.assertIn("10_rag/notes/operations.md", names)
                self.assertIn("03_models/models.json", names)
                self.assertEqual({n[:2] for n in names if n.endswith("/README.md") and n[:2].isdigit()},
                                 {f"{i:02d}" for i in range(1,14)})
                self.assertIn("examples/windows/README.md", names)
                self.assertFalse(any(n.startswith(("runs/", "vendor/", "models/")) for n in names))
        finally:
            name.unlink()
