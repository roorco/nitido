"""Ctrl+C dal terminale: chiude la finestra, e il secondo interrompe comunque."""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
from test_motore import crea  # noqa: E402

# avvia la finestra; con un argomento unisce anche la serie
AVVIO = """
import sys
from PySide6.QtCore import QTimer
from nitido import finestra
class F(finestra.Finestra):
    def unito(self, r):
        super().unito(r); print("unito", flush=True)
    def dal_vivo(self, s):
        super().dal_vivo(s); print("vivo", flush=True)
    def aggiungi(self, p):
        super().aggiungi(p); QTimer.singleShot(0, self.unisci)
finestra.Finestra = F
print("avvio", flush=True)
sys.exit(finestra.avvia(sys.argv[1:]))
"""


class CtrlC(unittest.TestCase):
    def prova(self, attesa, colpi, *argomenti):
        p = subprocess.Popen([sys.executable, "-c", AVVIO, *argomenti], cwd=QUI.parent,
                             env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            while attesa not in (riga := p.stdout.readline()):
                self.assertTrue(riga, "terminato troppo presto")
            time.sleep(1.5 if attesa == "avvio" else .3)
            for _ in range(colpi):
                p.send_signal(signal.SIGINT)
                time.sleep(1)
            return p.wait(15)
        finally:
            p.kill()
            p.communicate()

    def test_a_riposo(self):
        self.assertEqual(self.prova("avvio", 1), 0)

    def test_mentre_unisce(self):
        with tempfile.TemporaryDirectory() as d:
            crea(d)
            self.assertEqual(self.prova("vivo", 1, d), 0)

    def test_risultato_non_salvato(self):
        """Il primo chiede conferma, il secondo esce."""
        with tempfile.TemporaryDirectory() as d:
            crea(d)
            self.assertEqual(self.prova("unito", 2, d), -signal.SIGINT)


if __name__ == "__main__":
    unittest.main()
