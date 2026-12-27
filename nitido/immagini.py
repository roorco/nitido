"""Lettura e scrittura delle foto. Dentro il programma: float32 BGR, 0..1."""
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

from .lingua import t

RAW = {".raf", ".cr2", ".cr3", ".nef", ".arw", ".dng", ".orf", ".rw2", ".pef"}
HEIF = {".heic", ".heif"}
COMUNI = {".jpg", ".jpeg", ".tif", ".tiff", ".png"}
ESTENSIONI = RAW | HEIF | COMUNI


def elenca(percorsi):
    """Espande le cartelle e restituisce le foto in ordine di nome."""
    foto = []
    for p in map(Path, percorsi):
        if p.is_dir():
            foto += sorted(f for f in p.iterdir()
                           if f.is_file() and f.suffix.lower() in ESTENSIONI)
        elif p.suffix.lower() in ESTENSIONI and p.is_file():
            foto.append(p)
    return list(dict.fromkeys(foto))


def leggi(percorso, scala=1.0):
    percorso = Path(percorso)
    est = percorso.suffix.lower()
    if est in RAW:
        import rawpy
        with rawpy.imread(str(percorso)) as raw:
            # niente luminosità automatica: varierebbe da uno scatto all'altro
            img = raw.postprocess(use_camera_wb=True, no_auto_bright=True, output_bps=16)
        img = img[..., ::-1]
    elif est in HEIF:
        import pillow_heif
        from PIL import Image, ImageOps
        pillow_heif.register_heif_opener()
        with Image.open(percorso) as im:
            img = np.asarray(ImageOps.exif_transpose(im).convert("RGB"))[..., ::-1]
    else:
        # imdecode invece di imread: applica l'orientamento e accetta ogni nome di file
        dati = np.fromfile(percorso, np.uint8)
        img = cv2.imdecode(dati, cv2.IMREAD_COLOR | cv2.IMREAD_ANYDEPTH)
        if img is None:
            raise ValueError(t("Impossibile leggere {0}", percorso.name))
    fondo = {np.dtype("uint8"): 255.0, np.dtype("uint16"): 65535.0}.get(img.dtype, 1.0)
    img = np.ascontiguousarray(img).astype(np.float32) / fondo
    if scala != 1.0:
        img = cv2.resize(img, None, fx=scala, fy=scala, interpolation=cv2.INTER_AREA)
    return img


def scrivi(percorso, img, origine=None, qualita=95):
    """TIFF e PNG a 16 bit, JPEG a 8. Copia EXIF e profilo colore da `origine`."""
    percorso = Path(percorso)
    est = percorso.suffix.lower()
    if est not in COMUNI:
        raise ValueError(t("Formati di uscita: .jpg, .tif, .png"))
    img = np.clip(img, 0, 1)
    if est in {".jpg", ".jpeg"}:
        dati = (img * 255 + 0.5).astype(np.uint8)
        opzioni = [cv2.IMWRITE_JPEG_QUALITY, qualita,
                   cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444]
    else:
        dati = (img * 65535 + 0.5).astype(np.uint16)
        opzioni = [cv2.IMWRITE_TIFF_COMPRESSION, 8] if est != ".png" else []
    ok, buf = cv2.imencode(est, dati, opzioni)
    if not ok:
        raise ValueError(t("Impossibile scrivere {0}", percorso))
    buf.tofile(percorso)
    if origine and shutil.which("exiftool"):
        # il profilo di un RAW o HEIC non descrive i pixel che abbiamo sviluppato
        icc = ["-icc_profile"] if Path(origine).suffix.lower() in COMUNI else []
        subprocess.run(["exiftool", "-q", "-q", "-m", "-overwrite_original",
                        "-TagsFromFile", str(origine), "-exif:all", *icc,
                        "-Orientation#=1", "-ThumbnailImage=", "-IFD1:all=",
                        str(percorso)], capture_output=True, check=False)
