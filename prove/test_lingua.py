"""Ogni testo ha la sua traduzione, e la lingua si cambia senza perdere il lavoro."""
import ast
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NITIDO_LINGUA"] = "it"
QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
from test_finestra import aspetta  # noqa: E402
from test_motore import crea  # noqa: E402
from nitido import finestra, lingua  # noqa: E402


class Lingua(unittest.TestCase):
    def test_tutto_tradotto(self):
        usati = {finestra.INVITO, *finestra.SPIEGA.values()}
        for f in (QUI.parent / "nitido").glob("*.py"):
            for n in ast.walk(ast.parse(f.read_text())):
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "t" \
                        and isinstance(n.args[0], ast.Constant):
                    usati.add(n.args[0].value)
        self.assertGreater(len(usati), 80)
        self.assertEqual(usati - set(lingua.INGLESE), set(), "senza traduzione")
        for k, v in lingua.INGLESE.items():
            segni = lambda s: sorted(re.findall(r"\{.*?\}", s))
            self.assertEqual(segni(k), segni(v), k)
        self.assertEqual(len(set(lingua.INGLESE.values())), len(lingua.INGLESE))

    def test_scelta_iniziale(self):
        vuoto = {k: "" for k in ("NITIDO_LINGUA", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(lingua, "FILE", Path(d) / "nitido" / "lingua"), \
                mock.patch.object(lingua, "attuale", "it"):
            for sistema, attesa in (("it_IT.UTF-8", "it"), ("fr_FR.UTF-8", "en"), ("", "en")):
                with mock.patch.dict(os.environ, {**vuoto, "LANG": sistema}):
                    self.assertEqual(lingua._iniziale(), attesa)
            lingua.cambia("en")
            with mock.patch.dict(os.environ, {**vuoto, "LANG": "it_IT.UTF-8"}):
                self.assertEqual(lingua._iniziale(), "en")      # vince la scelta salvata

    def test_cambio_nella_finestra(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(lingua, "FILE", Path(d) / "cfg" / "lingua"):
            self.addCleanup(setattr, lingua, "attuale", "it")
            (Path(d) / "s").mkdir()
            crea(Path(d) / "s")
            f = finestra.Finestra()
            f.show()
            f.aggiungi([str(Path(d) / "s")])
            f.unisci()
            aspetta(lambda: not f.occupato and not f.lavori)
            ris = f.ris
            testi = lambda: {w.text() for w in f.findChildren(finestra.QWidget)
                             if hasattr(w, "text")} | {w.toolTip() for w in
                                                       f.findChildren(finestra.QWidget)}
            italiano = testi()

            def scegli(codice):
                f.s_lingua.setCurrentIndex(f.s_lingua.findData(codice))
                f.cambia_lingua(0)

            scegli("en")
            self.assertIs(f.ris, ris)
            self.assertEqual(f.b_unisci.text(), "Stack")
            self.assertIn("<b>1. Shots</b> (6)", testi())
            rimasti = {x.replace("<b>", "").replace("</b>", "") for x in testi()} \
                & (set(lingua.INGLESE) - set(lingua.INGLESE.values()))
            self.assertEqual(rimasti, set(), "ancora in italiano")
            f.leggi_punto(.5, .5)
            scegli("it")
            self.assertEqual(testi() - {f.e_stato.text()}, italiano - {f.e_stato.text()}
                             - {x for x in italiano if x.startswith("Fatto")})
            f.salvato = True
            f.close()

    def test_terminale(self):
        def aiuto(*a):
            return subprocess.run([sys.executable, "-m", "nitido", *a, "--help"], text=True,
                                  capture_output=True, cwd=QUI.parent, check=True).stdout
        self.assertIn("photos or folders", aiuto("--language", "en"))
        self.assertIn("foto o cartelle", aiuto())
        with tempfile.TemporaryDirectory() as d:
            _, foto = crea(d)
            esce = Path(d) / "out.jpg"
            r = subprocess.run([sys.executable, "-m", "nitido", *map(str, foto), "--output",
                                str(esce), "--method", "depth", "--scale", ".5", "--language",
                                "en"], text=True, capture_output=True, cwd=QUI.parent)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("6 shots", r.stdout)
            self.assertTrue(esce.exists())


if __name__ == "__main__":
    unittest.main()
