"""Cartelle con più serie: riconoscimento, scelta, unione in fila."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NITIDO_LINGUA"] = "it"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PySide6.QtCore import Qt  # noqa: E402
from test_finestra import aspetta  # noqa: E402
from test_motore import crea  # noqa: E402
from nitido import finestra  # noqa: E402
from nitido.serie import ScegliSerie, trova_serie  # noqa: E402


class PiuSerie(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        for n in ("10", "2", "2-preprocess"):
            (self.d / n).mkdir()
            crea(self.d / n)
        (self.d / "Nitido").mkdir()
        crea(self.d / "Nitido")

    def test_riconosce(self):
        serie = trova_serie([self.d])
        self.assertEqual([n for n, _ in serie], ["2", "2-preprocess", "10"])
        s = ScegliSerie(serie, self.d)
        self.assertEqual([n for n, _ in s._spuntate()], ["2", "10"])
        self.assertEqual(s.b_tutte.text(), "Unisci le 2 spuntate")

    def test_in_fila_con_un_errore(self):
        (self.d / "2" / "3.png").write_bytes(b"rotta")
        vecchio = self.d / "Nitido" / "10_nitido.jpg"
        vecchio.write_bytes(b"da non toccare")

        def sceglie(dialogo):
            dialogo.formato.setCurrentIndex(1)
            dialogo.unisci_tutte()
            return True

        f = finestra.Finestra()
        f.show()
        with mock.patch.object(ScegliSerie, "exec", sceglie), \
                mock.patch.object(finestra.QMessageBox, "warning") as avviso:
            f.aggiungi([str(self.d)])
            self.assertIsNotNone(f.coda)
            aspetta(lambda: f.coda is None and not f.occupato)
        self.assertIn("1 serie su 2", f.e_stato.text())
        self.assertIn("3.png", avviso.call_args[0][2])
        self.assertEqual(vecchio.read_bytes(), b"da non toccare")
        self.assertTrue((self.d / "Nitido" / "10_nitido_2.jpg").stat().st_size > 1000)
        f.close()

    def test_apre_una(self):
        def sceglie(dialogo):
            dialogo.lista.setCurrentRow(2)
            dialogo.apri()
            return True

        f = finestra.Finestra()
        with mock.patch.object(ScegliSerie, "exec", sceglie):
            f.aggiungi([str(self.d)])
        self.assertEqual({p.parent.name for p in f.percorsi()}, {"10"})
        self.assertIsNone(f.coda)
        f.close()


if __name__ == "__main__":
    unittest.main()
