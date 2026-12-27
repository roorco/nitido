"""Serie sintetica con risposta nota. Avvio: .venv/bin/python -m unittest discover prove"""
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nitido import immagini, motore  # noqa: E402

N, H, W = 6, 600, 900
SCALE = 1 + 0.012 * np.arange(N)


def scena():
    r = np.random.default_rng(1)
    s = sum(cv2.resize(r.random((H // k, W // k, 3)), (W, H), interpolation=cv2.INTER_CUBIC) * k ** .5
            for k in (3, 12, 50))
    return ((s - s.min()) / (s.max() - s.min()) * .8 + .1).astype(np.float32)


def crea(cartella, ordine=range(N)):
    """Piano inclinato: il fuoco avanza da sinistra a destra, con breathing."""
    vera = scena()
    prof = np.linspace(0, N - 1, W, dtype=np.float32)[None, :, None]
    foto = []
    for posto, i in enumerate(ordine):
        img, base = np.zeros_like(vera), np.abs(prof - i)
        sfocate = [vera] + [cv2.GaussianBlur(vera, (0, 0), 1.6 * k) for k in range(1, N)]
        for k, f in enumerate(sfocate):
            img += f * np.maximum(0, 1 - np.abs(base - k))
        s = SCALE[i]
        A = np.array([[s, 0, (1 - s) * W / 2 + i], [0, s, (1 - s) * H / 2 - i]])
        img = cv2.warpAffine(img, A, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        p = Path(cartella) / f"{posto}.png"
        immagini.scrivi(p, img * (1 - .03 * (i % 2)))
        foto.append(p)
    return vera, foto


class Motore(unittest.TestCase):
    def verifica(self, metodo, ordine=range(N)):
        with tempfile.TemporaryDirectory() as d:
            vera, foto = crea(d, ordine)
            serie = motore.Serie(foto, motore.Opzioni(metodo=metodo))
            scale = [np.hypot(m[0, 0], m[1, 0]) for m in serie.M]
            np.testing.assert_allclose(np.array(scale) * SCALE.max(), SCALE, atol=.0015)
            ris = motore.fondi(serie).immagine
            # la verità, portata nella geometria del riferimento e della finestra
            i, s = N - 1, SCALE[-1]
            x0, y0, w, h = serie.riquadro
            A = np.array([[s, 0, (1 - s) * W / 2 + i - x0], [0, s, (1 - s) * H / 2 - i - y0]])
            v = cv2.warpAffine(vera, A, (w, h), flags=cv2.INTER_CUBIC)
            # il motore porta tutti alla luce dello scatto di esposizione mediana
            v = v * (1 - .03 * (serie.rif_toni % 2))
            err = lambda a: float(np.sqrt(np.mean((a - v)[20:-20, 20:-20] ** 2)))
            migliore = min(err(serie.scatto(k)) for k in range(N))
            print(f"\n{metodo}: errore {err(ris):.4f}, miglior scatto singolo {migliore:.4f}")
            self.assertLess(err(ris), migliore / 2)

    def test_piramide(self):
        self.verifica("piramide")

    def test_profondita(self):
        self.verifica("profondita")

    def test_fuori_ordine(self):
        self.verifica("profondita", [3, 0, 1, 2, 4, 5])

    def test_esposizione_automatica(self):
        """Tempi diversi con la curva di una fotocamera: i toni tornano uguali."""
        vera = cv2.GaussianBlur(scena(), (0, 0), 2)
        curva = lambda luce: 1 - np.exp(-1.6 * luce)
        with tempfile.TemporaryDirectory() as d:
            foto = [Path(d) / f"{i}.png" for i in range(5)]
            for f, k in zip(foto, (1, 1, 2, 1.6, 1.2)):
                immagini.scrivi(f, curva(k * vera ** 2.2).astype(np.float32))
            serie = motore.Serie(foto, motore.Opzioni(allinea=False))
            s = np.stack([serie.scatto(i) for i in range(5)])
            print(f"\ndifferenza di luce fra scatti: {np.abs(s - s[0]).mean():.4f}")
            self.assertLess(np.abs(s - s[0]).mean(), .012)
            self.assertLess((s > .999).mean(), .001)

    def test_terminale(self):
        """Le opzioni del comando arrivano al motore ciascuna al suo posto."""
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            _, foto = crea(d)
            esce = Path(d) / "esito.tif"
            subprocess.run([sys.executable, "-m", "nitido", *map(str, foto), "-o", str(esce),
                            "--scala", "0.5"], check=True, capture_output=True, timeout=60,
                           cwd=Path(__file__).resolve().parent.parent)
            self.assertLessEqual(max(immagini.leggi(esce).shape), W // 2)

    def test_ritaglio_dall_angolo(self):
        """Riferimento fermo e ritaglio da (0,0): tutti gli scatti di pari misura."""
        vera = scena()
        with tempfile.TemporaryDirectory() as d:
            foto = [Path(d) / "0.png", Path(d) / "1.png"]
            immagini.scrivi(foto[0], vera[:560, :860])
            immagini.scrivi(foto[1], vera[12:572, 9:869])
            serie = motore.Serie(foto, motore.Opzioni())
            for rif in (0, 1):
                inv = np.linalg.inv(serie.M[rif])
                serie.M, serie.rif = [m @ inv for m in serie.M], rif
                serie._ritaglio()
                _, _, w, h = serie.riquadro
                self.assertLess((w, h), (860, 560))
                for i in range(2):
                    self.assertEqual(serie.scatto(i).shape, (h, w, 3))
                motore.fondi(serie)

    def test_zone_uniformi(self):
        """Nero, bianco bruciato e contrasto massimo: nessun pixel vuoto."""
        img = np.zeros((400, 600, 3), np.float32)
        img[:, 200:400] = 1
        img[:, 400:] = (np.indices((400, 200)).sum(0) // 20 % 2)[..., None]
        with tempfile.TemporaryDirectory() as d:
            foto = [Path(d) / f"{i}.png" for i in range(3)]
            for f in foto:
                immagini.scrivi(f, img)
            for sel in (56, 100):
                op = motore.Opzioni(selettivita=sel, allinea=False)
                ris = motore.fondi(motore.Serie(foto, op)).immagine
                np.testing.assert_allclose(ris, img, atol=1e-3)

    def test_trama_tenue(self):
        """La trama a basso contrasto col rumore resta: non viene mediata via."""
        r = np.random.default_rng(2)
        trama = cv2.GaussianBlur(r.standard_normal((400, 600)), (0, 0), 1.2)
        trama = (.5 + .02 * trama / trama.std()).astype(np.float32)
        with tempfile.TemporaryDirectory() as d:
            foto = []
            for i in range(8):
                f = cv2.GaussianBlur(trama, (0, 0), 3 * abs(i - 3)) if i != 3 else trama
                f = f + r.normal(0, .008, f.shape).astype(np.float32)
                foto.append(Path(d) / f"{i}.png")
                immagini.scrivi(foto[-1], cv2.merge([f] * 3))
            ris = motore.fondi(motore.Serie(foto, motore.Opzioni(allinea=False))).immagine
            t, o = trama - trama.mean(), ris[..., 1] - ris[..., 1].mean()
            resta = float((t * o).sum() / (t * t).sum())
            print(f"\ntrama conservata: {resta:.2f}")
            self.assertGreater(resta, .9)

    def test_riflesso_sfocato(self):
        """Un punto luminoso, sfocato, diventa un disco: niente anelli nel risultato."""
        r = np.random.default_rng(3)
        fondo = cv2.GaussianBlur(r.standard_normal((600, 900)), (0, 0), 1.5)
        fondo = (.3 + .006 * fondo / fondo.std()).astype(np.float32)
        yy, xx = np.indices(fondo.shape)
        dist = np.hypot(yy - 300, xx - 450)
        with tempfile.TemporaryDirectory() as d:
            foto = []
            for i in range(4):
                f = cv2.GaussianBlur(fondo, (0, 0), 2.5 * i) if i else fondo.copy()
                raggio = 4 + 9 * i
                f = f + (dist < raggio) * np.float32(min(.65, 3 * (4 / raggio) ** 2 * .65))
                f = f + r.normal(0, .003, f.shape).astype(np.float32)
                foto.append(Path(d) / f"{i}.png")
                immagini.scrivi(foto[-1], cv2.merge([f] * 3))
            op = motore.Opzioni(allinea=False, esposizione=False)
            ris = motore.fondi(motore.Serie(foto, op)).immagine[..., 1]
            corona = (dist > 8) & (dist < 45)
            # la prova vale solo se, senza guardare l'area intorno, gli anelli ci sono
            op.coerenza, op.selettivita = 0.0, 24.0
            senza = motore.fondi(motore.Serie(foto, op)).immagine[..., 1]
            senza = np.sqrt(np.mean((senza - fondo)[corona] ** 2))
            err = np.sqrt(np.mean((ris - fondo)[corona] ** 2))
            print(f"\nerrore attorno al riflesso: {err:.4f}, senza coerenza {senza:.4f}")
            self.assertLess(err, senza * .6)


if __name__ == "__main__":
    unittest.main()
