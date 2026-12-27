"""Senza opzioni apre la finestra; con -o o --cartelle lavora da terminale."""
import argparse
import sys
import time
from pathlib import Path

from . import lingua, motore
from .immagini import elenca, scrivi
from .lingua import t

METODI = {"pyramid": "piramide", "depth": "profondita"}


def elabora(foto, uscita, op, mappa):
    inizio = time.time()

    def avanza(f, testo):
        print(f"\r\033[K{f:4.0%}  {testo}", end="", file=sys.stderr, flush=True)

    serie = motore.Serie(foto, op, avanza)
    ris = motore.fondi(serie)
    scrivi(uscita, ris.immagine, foto[serie.rif])
    if mappa:
        import cv2
        cv2.imwrite(str(uscita.with_name(uscita.stem + "_mappa.png")),
                    motore.colora_profondita(ris.profondita, len(serie)))
    print("\r\033[K", end="", file=sys.stderr)
    h, w = ris.immagine.shape[:2]
    print(t("{0}  {1}×{2}, {3} scatti, {4:.0f} s", uscita, w, h, len(foto), time.time() - inizio))
    for a in ris.avvisi:
        print(t("  attenzione:"), a)


def main():
    # la lingua serve prima di tutto il resto: anche --help va tradotto
    prima = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    prima.add_argument("--lingua", "--language", choices=list(lingua.LINGUE))
    scelta = prima.parse_known_args()[0].lingua
    if scelta:
        lingua.cambia(scelta, ricorda=False)
    p = argparse.ArgumentParser(prog="nitido", parents=[prima],
                                description="Focus stacking. " + t(
                                    "Senza opzioni apre la finestra; con -o o --cartelle "
                                    "lavora da terminale."))
    p.add_argument("foto", nargs="*", help=t("foto o cartelle"))
    p.add_argument("-o", "--uscita", "--output", type=Path,
                   help=t("file da creare (.tif, .jpg, .png)"))
    p.add_argument("--cartelle", "--folders", type=Path, metavar="DEST",
                   help=t("ogni cartella è una serie; i risultati vanno in DEST"))
    p.add_argument("--formato", "--format", default="tif", choices=["tif", "jpg", "png"])
    p.add_argument("-m", "--metodo", "--method", default="piramide",
                   type=lambda m: METODI.get(m, m), choices=list(motore.METODI),
                   metavar="{piramide,profondita,pyramid,depth}",
                   help=t("piramide: dettagli fini, peli, bordi (consigliato); profondita: "
                           "superfici lisce, colori fedeli, più lento"))
    d = motore.Opzioni()
    p.add_argument("--selettivita", "--selectivity", type=float, default=d.selettivita)
    p.add_argument("--raggio", "--radius", type=float, default=d.raggio)
    p.add_argument("--levigatura", "--smoothing", type=float, default=d.levigatura)
    p.add_argument("--scala", "--scale", type=float, default=1.0, help=t("0.5 = prova veloce"))
    p.add_argument("--senza-allineamento", "--no-align", action="store_true")
    p.add_argument("--senza-esposizione", "--no-exposure", action="store_true")
    p.add_argument("--mappa", "--map", action="store_true",
                   help=t("salva anche la mappa di profondità"))
    p.add_argument("--sovrascrivi", "--overwrite", action="store_true")
    a = p.parse_args()
    if not a.uscita and not a.cartelle:
        from .finestra import avvia
        return avvia(a.foto)
    op = motore.Opzioni(metodo=a.metodo, allinea=not a.senza_allineamento,
                        esposizione=not a.senza_esposizione, selettivita=a.selettivita,
                        raggio=a.raggio, levigatura=a.levigatura, scala=a.scala)
    if a.cartelle:
        a.cartelle.mkdir(parents=True, exist_ok=True)
        lavori = [(elenca([c]), a.cartelle / f"{Path(c).resolve().name}_nitido.{a.formato}")
                  for c in a.foto if Path(c).is_dir()]
    else:
        lavori = [(elenca(a.foto), a.uscita)]
    errori = 0
    for foto, uscita in lavori:
        try:
            if uscita.exists() and not a.sovrascrivi:
                raise ValueError(t("esiste già (usa --sovrascrivi)"))
            elabora(foto, uscita, op, a.mappa)
        except (ValueError, OSError) as e:
            errori += 1
            print(f"\r\033[K{uscita}: {e}", file=sys.stderr)
    return 1 if errori or not lavori else 0


if __name__ == "__main__":
    sys.exit(main())
