---
tags: [nitido, focus-stacking, software, fotografia]
---
# Nitido

[English](README.en.md)

Unisce scatti con fuoco diverso in un'unica foto nitida.

## Installazione

Linux, con Python 3.12 o più recente e PySide6 (su Arch: `sudo pacman -S pyside6 python-numpy`).
`exiftool` è facoltativo: serve a copiare i dati di scatto.

    git clone https://github.com/roorco/nitido.git && cd nitido && ./installa.sh

Non spostare la cartella dopo l'installazione, oppure rilancia `./installa.sh`.

## Uso

Dal menu delle applicazioni, oppure `nitido` nel terminale.

1. Trascina gli scatti di una serie, o la loro cartella. Se la cartella contiene più
   serie, ciascuna nella sua sottocartella, puoi aprirne una o unirle tutte in fila.
2. Scegli il metodo e premi **Unisci**.
   La foto si compone dal vivo. «Mappa del fuoco» mostra un colore per scatto: passa
   il mouse per leggere quale. «Scatto scelto» ne evidenzia le zone a fuoco.
3. Se serve, **Ritocca**: scegli a sinistra lo scatto da cui copiare e dipingi.
   Spazio mostra lo scatto, Ctrl+rotella cambia il pennello, Ctrl+Z annulla.
4. **Salva**: TIFF a 16 bit, JPEG o PNG, con i dati di scatto dell'originale.

Gli originali restano intatti. In alto a destra scegli la lingua: italiano o inglese.

## Quale metodo?

| | Piramide | Mappa di profondità |
|---|---|---|
| **Come funziona** | Scompone le foto in strati, dal dettaglio fine alle forme grandi, e per ogni strato prende lo scatto più ricco | Per ogni punto trova lo scatto a fuoco e copia i pixel da lì |
| **Adatto a** | Peli, lamelle, rami, bordi sovrapposti | Superfici lisce, sfumature, colori fedeli |
| **Limiti** | Può accentuare grana e contrasto | Sbaglia più facilmente dove un oggetto ne copre un altro; più lento |

Nel dubbio, **Piramide**.

## Da terminale

    nitido CARTELLA -o foto.tif
    nitido 1 2 3 4 --cartelle Risultati --formato jpg    # una serie per cartella
    nitido --help

## Manutenzione

- `./installa.sh` ricrea l'ambiente: serve dopo un cambio di versione di Python.
- `.venv/bin/python -m unittest discover prove` lancia i test.
- `nitido/motore.py`: allineamento e fusione. `finestra.py` e `tela.py`: interfaccia.
  `immagini.py`: lettura e scrittura.

## Licenza

[GPL-3.0](LICENSE)
