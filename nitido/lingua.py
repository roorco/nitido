"""Italiano e inglese. Il testo italiano è la chiave, l'inglese sta qui sotto.

Per aggiungere una lingua: un altro dizionario come INGLESE, e una voce in LINGUE.
"""
import os
from pathlib import Path

FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nitido/lingua"

INGLESE = {
    # finestra
    "Trascina qui gli scatti di una serie, o la loro cartella.\n\nUna cartella può contenere anche più serie, ciascuna nella sua sottocartella.":
        "Drop the shots of one stack here, or their folder.\n\nA folder can also hold several stacks, each in its own subfolder.",
    "Per funghi, insetti, peli, lamelle, rami. Nel dubbio, questa.":
        "For mushrooms, insects, hairs, gills, twigs. If in doubt, pick this.",
    "Per oggetti lisci e compatti: pietre, frutti, ceramica.":
        "For smooth, compact objects: stones, fruit, ceramics.",
    "1. Scatti": "1. Shots",
    "Aggiungi foto…": "Add photos…",
    "Cartella…": "Folder…",
    "Svuota": "Clear",
    "2. Metodo": "2. Method",
    "Piramide: dettagli fini": "Pyramid: fine detail",
    "Mappa di profondità: superfici lisce": "Depth map: smooth surfaces",
    '<a href="#">Quale scelgo?</a>': '<a href="#">Which one should I use?</a>',
    "I due metodi": "The two methods",
    "Regolazioni": "Adjustments",
    "Allinea gli scatti": "Align the shots",
    "Uniforma la luminosità": "Even out the brightness",
    "Meno grana  ←  →  più dettaglio": "Less grain  ←  →  more detail",
    "Contorni precisi  ←  →  passaggi morbidi": "Crisp edges  ←  →  soft transitions",
    "Prova veloce, a misura ridotta": "Quick test, at reduced size",
    "Unisci": "Stack",
    "Ferma": "Stop",
    "Risultato": "Result",
    "La foto unita": "The stacked photo",
    "Scatto scelto": "Selected shot",
    "Lo scatto selezionato nell'elenco": "The shot selected in the list",
    "Mappa del fuoco": "Focus map",
    "Da quale scatto viene ogni zona": "Which shot each area comes from",
    "Zone a fuoco": "Areas in focus",
    "Nello scatto scelto, evidenzia ciò che entra nel risultato":
        "In the selected shot, highlight what goes into the result",
    "Intera": "Fit",
    "3. Ritocca": "3. Retouch",
    "Annulla tratto": "Undo",
    "Toglie l'ultima pennellata (Ctrl+Z)": "Removes the last brush stroke (Ctrl+Z)",
    "4. Salva…": "4. Save…",
    "Pennello": "Brush",
    "Lingua": "Language",
    "Non riuscito.": "It didn't work.",
    "Scegli gli scatti": "Choose the shots",
    "Scegli una serie, o la cartella che ne contiene più di una":
        "Choose a stack, or a folder that holds several",
    "Qui non ci sono foto nuove da aggiungere.": "There are no new photos to add here.",
    "Quando ci sono tutti, premi «Unisci».": "When they are all here, press “Stack”.",
    "Non posso creare {0}: {1}": "I can't create {0}: {1}",
    "Finito": "Finished",
    "{0}: {1} serie su {2} salvate in {3}.": "{0}: {1} of {2} stacks saved in {3}.",
    "\n\nNon riuscite:\n": "\n\nTo check:\n",
    "Il risultato non è stato salvato. Lo scarto?": "The result has not been saved. Discard it?",
    "Il risultato non è stato salvato. Esco lo stesso?":
        "The result has not been saved. Quit anyway?",
    "{0}: dà al risultato il {1:.0%} della foto.": "{0}: provides {1:.0%} of the final photo.",
    "Qui è a fuoco {0} ({1}º di {2} in ordine di fuoco)":
        "{0} is in focus here (shot {1} of {2} in focus order)",
    "Mi fermo…": "Stopping…",
    "Nitido: serie {0}, {1} di {2}": "Nitido: stack {0}, {1} of {2}",
    "Leggo gli scatti…": "Reading the shots…",
    "Fermato.": "Stopped.",
    "Fermato": "Stopped early",
    "Serie {0}: ": "Stack {0}: ",
    "Fatto: {0}×{1}.": "Done: {0}×{1}.",
    " È una prova ridotta: per la foto finale togli «Prova veloce».":
        " This is a reduced test: for the final photo, turn off “Quick test”.",
    " Attenzione, ": " Warning: ",
    "{0}: salvata, ma ": "{0}: saved, but ",
    "Dipingi per copiare da <b>{0}</b>. Scegli un altro scatto a sinistra; tieni premuto <b>Spazio</b> per vederlo. Rotella: zoom. Tasto destro: sposta.":
        "Paint to copy from <b>{0}</b>. Pick another shot on the left; hold <b>Space</b> to see it. Wheel: zoom. Right button: move.",
    "Scegli a sinistra lo scatto da cui copiare.": "Pick the shot to copy from on the left.",
    "Un attimo: sto caricando lo scatto.": "One moment: loading the shot.",
    "TIFF 16 bit, per lavorarci ancora (*.tif)": "16-bit TIFF, for further editing (*.tif)",
    "JPEG, per condividere (*.jpg)": "JPEG, for sharing (*.jpg)",
    "PNG 16 bit (*.png)": "16-bit PNG (*.png)",
    "Salva la foto unita": "Save the stacked photo",
    "Questo è uno degli scatti originali: scegli un altro nome.":
        "This is one of the original shots: choose another name.",
    "{0} esiste già. Lo sostituisco?": "{0} already exists. Replace it?",
    "Salvo {0}…": "Saving {0}…",
    "Salvato in {0}": "Saved in {0}",
    "\nChiudo Nitido… (di nuovo Ctrl+C per uscire subito)":
        "\nClosing Nitido… (Ctrl+C again to quit at once)",
    # più serie
    "Più serie": "Several stacks",
    "Qui ci sono <b>{0} serie</b>, una per cartella. Aprine una, oppure unisci tutte quelle con la spunta.":
        "There are <b>{0} stacks</b> here, one per folder. Open one, or stack all the ticked ones.",
    "{0}   ({1} scatti)": "{0}   ({1} shots)",
    "Cambia…": "Change…",
    "TIFF 16 bit": "16-bit TIFF",
    "Annulla": "Cancel",
    "Apri la selezionata": "Open the selected one",
    "Unisci le {0} spuntate": "Stack the {0} ticked",
    "Unisci quella spuntata": "Stack the ticked one",
    "Risultati in <b>{0}/{1}</b>": "Results in <b>{0}/{1}</b>",
    "Dove salvo i risultati?": "Where should the results go?",
    # motore e file
    "Servono almeno due scatti.": "At least two shots are needed.",
    "Allineo {0} di {1}": "Aligning {0} of {1}",
    "{0} ha dimensioni diverse dagli altri scatti.":
        "{0} has a different size from the other shots.",
    "{0}: allineamento incerto (accordo {1:.2f} con lo scatto precedente)":
        "{0}: uncertain alignment (agreement {1:.2f} with the previous shot)",
    "Gli scatti si sovrappongono troppo poco: sono della stessa serie?":
        "The shots overlap too little: do they belong to the same stack?",
    "{0} {1} di {2}": "{0} {1} of {2}",
    "Fondo": "Merging",
    "Ricompongo": "Rebuilding",
    "Misuro la nitidezza": "Measuring sharpness",
    "Fatto": "Done",
    "Impossibile leggere {0}": "Cannot read {0}",
    "Impossibile scrivere {0}": "Cannot write {0}",
    "Formati di uscita: .jpg, .tif, .png": "Output formats: .jpg, .tif, .png",
    # terminale
    "Senza opzioni apre la finestra; con -o o --cartelle lavora da terminale.":
        "Without options it opens the window; with -o or --folders it works from the terminal.",
    "{0}  {1}×{2}, {3} scatti, {4:.0f} s": "{0}  {1}×{2}, {3} shots, {4:.0f} s",
    "  attenzione:": "  warning:",
    "foto o cartelle": "photos or folders",
    "file da creare (.tif, .jpg, .png)": "file to create (.tif, .jpg, .png)",
    "ogni cartella è una serie; i risultati vanno in DEST":
        "each folder is one stack; results go to DEST",
    "piramide: dettagli fini, peli, bordi (consigliato); profondita: superfici lisce, colori fedeli, più lento":
        "pyramid: fine detail, hairs, edges (recommended); depth: smooth surfaces, faithful colours, slower",
    "0.5 = prova veloce": "0.5 = quick test",
    "salva anche la mappa di profondità": "also save the depth map",
    "esiste già (usa --sovrascrivi)": "already exists (use --overwrite)",
}

INGLESE_DIFFERENZA = """
<h3>What is the difference?</h3>
<p>Each shot is sharp only in one slice of the scene. The two methods pick the sharp parts
in different ways.</p>
<p><b>Pyramid</b><br>
Splits every photo into layers, from the finest detail to the largest shapes. For each layer
it takes the shot with the most detail, then puts the photo back together.<br>
<b>Good at:</b> hairs, gills, twigs and overlapping edges.<br>
<b>Less good:</b> it can slightly increase grain and contrast.</p>
<p><b>Depth map</b><br>
For every point it finds which shot is in focus, draws a map of the distances and copies the
pixels from there.<br>
<b>Good at:</b> continuous surfaces, delicate gradients, colours true to the originals.<br>
<b>Less good:</b> it goes wrong more easily where one object passes in front of another. It
is slower.</p>
<p><b>How to choose?</b> Start with Pyramid. If the smooth parts look dirty or too
contrasty, try the other one. “Quick test” lets you compare them in little time.</p>
"""

LINGUE = {"it": "Italiano", "en": "English"}
TESTI = {"it": {}, "en": INGLESE}


def _iniziale():
    """NITIDO_LINGUA, poi la scelta salvata, poi il sistema: italiano o, se no, inglese."""
    scelta = os.environ.get("NITIDO_LINGUA", "")
    if scelta not in LINGUE:
        try:
            scelta = FILE.read_text().strip()
        except OSError:
            scelta = ""
    if scelta in LINGUE:
        return scelta
    sistema = next((os.environ[v] for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
                    if os.environ.get(v)), "")
    return "it" if sistema.lower().startswith("it") else "en"


attuale = _iniziale()


def cambia(codice, ricorda=True):
    global attuale
    attuale = codice
    if ricorda:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(codice + "\n")


def t(testo, *valori):
    """Il testo nella lingua attuale, con {0}, {1}… sostituiti dai valori."""
    testo = TESTI[attuale].get(testo, testo)
    return testo.format(*valori) if valori else testo
