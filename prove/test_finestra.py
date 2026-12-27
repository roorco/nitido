"""Percorso completo nella finestra, senza schermo: aggiungi, unisci, ritocca, salva."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NITIDO_LINGUA"] = "it"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from test_motore import crea  # noqa: E402
from nitido.finestra import Finestra  # noqa: E402
from nitido.immagini import leggi  # noqa: E402

app = QApplication.instance() or QApplication([])


def aspetta(cond, secondi=40):
    fine = time.time() + secondi
    while not cond():
        app.processEvents()
        time.sleep(.01)
        assert time.time() < fine, "tempo scaduto"


class Percorso(unittest.TestCase):
    def test_tutto(self):
        with tempfile.TemporaryDirectory() as d:
            crea(d, [3, 0, 1, 2, 4, 5])
            f = Finestra()
            f.show()
            self.assertFalse(f.b_unisci.isEnabled())
            f.aggiungi([d])
            self.assertEqual(f.lista.count(), 6)
            aspetta(lambda: f.sorgente is not None)

            f.unisci()                                  # si può fermare
            f.unisci()
            aspetta(lambda: not f.occupato)
            self.assertIsNone(f.ris)

            visti = []
            dal_vivo = f.ridisegna
            f.ridisegna = lambda *a: (visti.append(f.vivo), dal_vivo(*a))
            f.unisci()
            aspetta(lambda: not f.occupato)
            self.assertIsNotNone(f.ris)
            self.assertGreaterEqual(len({id(v[0]) for v in visti if v}), 3)   # si compone
            self.assertIsNone(f.vivo)

            f.viste["mappa"].click()                    # il fuoco va da sinistra a destra
            f.leggi_punto(.05, .5)
            self.assertIn("1.png (1º", f.e_stato.text())
            f.leggi_punto(.95, .5)
            self.assertIn("5.png (6º", f.e_stato.text())
            aspetta(lambda: f.sorgente is not None)
            posto = f.lista.visualItemRect(f.lista.item(0)).center()
            QTest.mouseClick(f.lista.viewport(), Qt.LeftButton, Qt.NoModifier, posto)
            self.assertEqual(f.serie.percorsi[f.sorgente[0]].name, "0.png")

            self.assertIn("dà al risultato", f.e_stato.text())

            f.b_ritocca.setChecked(True)
            prima, prima8 = f.ris.copy(), f.ris8.copy()
            c = QPoint(f.tela.width() // 2, f.tela.height() // 2)
            QTest.mousePress(f.tela, Qt.LeftButton, Qt.NoModifier, c)
            QTest.mouseMove(f.tela, c + QPoint(60, 0))
            QTest.mouseRelease(f.tela, Qt.LeftButton, Qt.NoModifier, c + QPoint(60, 0))
            h, w = f.ris.shape[:2]
            np.testing.assert_allclose(f.ris[h // 2, w // 2], f.sorgente[1][h // 2, w // 2],
                                       atol=1e-5)
            self.assertFalse(np.array_equal(f.ris8, prima8))
            f.annulla()
            np.testing.assert_array_equal(f.ris, prima)
            np.testing.assert_array_equal(f.ris8, prima8)

            esce = Path(d) / "esito.tif"
            f.salva_in(esce, f.serie.percorsi[0])
            aspetta(lambda: not f.occupato)
            self.assertTrue(f.salvato)
            np.testing.assert_allclose(leggi(esce), f.ris, atol=1e-4)
            f.close()


if __name__ == "__main__":
    unittest.main()
