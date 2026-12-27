"""Senza opzioni apre la finestra; con -o o --cartelle lavora da terminale."""
import argparse
import sys
import time
from pathlib import Path

from . import motore
from .immagini import elenca, scrivi


def elabora(foto, uscita, op, mappa):
    t = time.time()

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
    print(f"{uscita}  {w}×{h}, {len(foto)} scatti, {time.time() - t:.0f} s")
    for a in ris.avvisi:
        print("  attenzione:", a)


def main():
    p = argparse.ArgumentParser(prog="nitido", description="Focus stacking.")
    p.add_argument("foto", nargs="*", help="foto o cartelle")
    p.add_argument("-o", "--uscita", type=Path, help="file da creare (.tif, .jpg, .png)")
    p.add_argument("--cartelle", type=Path, metavar="DEST",
                   help="ogni cartella è una serie; i risultati vanno in DEST")
    p.add_argument("--formato", default="tif", choices=["tif", "jpg", "png"])
    p.add_argument("-m", "--metodo", default="piramide", choices=list(motore.METODI),
                   help="piramide: dettagli fini, peli, bordi (consigliato); "
                        "profondita: superfici lisce, colori fedeli, più lento")
    d = motore.Opzioni()
    p.add_argument("--selettivita", type=float, default=d.selettivita)
    p.add_argument("--raggio", type=float, default=d.raggio)
    p.add_argument("--levigatura", type=float, default=d.levigatura)
    p.add_argument("--scala", type=float, default=1.0, help="0.5 = prova veloce")
    p.add_argument("--senza-allineamento", action="store_true")
    p.add_argument("--senza-esposizione", action="store_true")
    p.add_argument("--mappa", action="store_true", help="salva anche la mappa di profondità")
    p.add_argument("--sovrascrivi", action="store_true")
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
                raise ValueError("esiste già (usa --sovrascrivi)")
            elabora(foto, uscita, op, a.mappa)
        except (ValueError, OSError) as e:
            errori += 1
            print(f"\r\033[K{uscita}: {e}", file=sys.stderr)
    return 1 if errori or not lavori else 0


if __name__ == "__main__":
    sys.exit(main())
