"""Riconosce le serie dentro una cartella e lascia scegliere che cosa farne."""
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

from .immagini import elenca
from .lingua import t

USCITA = "Nitido"      # la cartella dei risultati, da non rileggere come serie
# cartelle prodotte da programmi di stacking: elencate, ma senza spunta
PRODOTTE = re.compile(r"^pre$|stack|preprocess|bunch|aligned|output|risultat", re.I)


def _naturale(p):
    """2 prima di 10."""
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", p.name)]


def trova_serie(cartelle):
    """[(nome, foto)] per ogni cartella, e per le sue sottocartelle, con almeno due foto."""
    serie = []
    for c in map(Path, cartelle):
        sotto = [d for d in c.iterdir()
                 if d.is_dir() and d.name != USCITA and not d.name.startswith(".")]
        for d in [c, *sorted(sotto, key=_naturale)]:
            foto = elenca([d])
            if len(foto) >= 2:
                serie.append((d.name, foto))
    return serie


class ScegliSerie(QDialog):
    """Dopo exec(): `una` è la serie da aprire, oppure `tutte` quelle da unire."""

    def __init__(self, serie, base, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Più serie"))
        self.resize(520, 520)
        self.serie, self.una, self.tutte = serie, None, []
        self.destinazione = Path(base) / USCITA
        v = QVBoxLayout(self)
        v.addWidget(QLabel(t("Qui ci sono <b>{0} serie</b>, una per cartella. Aprine una, oppure "
                "unisci tutte quelle con la spunta.", len(serie)),
                           wordWrap=True))
        self.lista = QListWidget()
        for nome, foto in serie:
            voce = QListWidgetItem(t("{0}   ({1} scatti)", nome, len(foto)))
            prodotta = PRODOTTE.search(nome) or foto[0].parent == Path(base)
            voce.setCheckState(Qt.Unchecked if prodotta else Qt.Checked)
            self.lista.addItem(voce)
        self.lista.setCurrentRow(next((k for k in range(len(serie)) if self.lista.item(k)
                                       .checkState() == Qt.Checked), 0))
        self.lista.itemChanged.connect(self._conta)
        self.lista.itemDoubleClicked.connect(self.apri)
        v.addWidget(self.lista, 1)

        r = QHBoxLayout()
        self.e_dest = QLabel(wordWrap=True)
        r.addWidget(self.e_dest, 1)
        b = QPushButton(t("Cambia…"))
        b.clicked.connect(self._cambia)
        r.addWidget(b)
        self.formato = QComboBox()
        self.formato.addItem(t("TIFF 16 bit"), ".tif")
        self.formato.addItem("JPEG", ".jpg")
        r.addWidget(self.formato)
        v.addLayout(r)

        r = QHBoxLayout()
        annulla, self.b_apri, self.b_tutte = (QPushButton(t("Annulla")),
                                              QPushButton(t("Apri la selezionata")), QPushButton())
        for b, f in ((annulla, self.reject), (self.b_apri, self.apri),
                     (self.b_tutte, self.unisci_tutte)):
            b.clicked.connect(f)
            r.addWidget(b)
        v.addLayout(r)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.b_tutte.setDefault(True)
        self._scrivi_dest()
        self._conta()

    def _spuntate(self):
        return [s for k, s in enumerate(self.serie)
                if self.lista.item(k).checkState() == Qt.Checked]

    def _conta(self, *_):
        n = len(self._spuntate())
        self.b_tutte.setText(t("Unisci le {0} spuntate", n) if n != 1
                             else t("Unisci quella spuntata"))
        self.b_tutte.setEnabled(n > 0)

    def _scrivi_dest(self):
        self.e_dest.setText(t("Risultati in <b>{0}/{1}</b>",
                              self.destinazione.parent.name, self.destinazione.name))
        self.e_dest.setToolTip(str(self.destinazione))

    def _cambia(self):
        c = QFileDialog.getExistingDirectory(self, t("Dove salvo i risultati?"))
        if c:
            self.destinazione = Path(c)
            self._scrivi_dest()

    def apri(self, *_):
        if self.lista.currentRow() >= 0:
            self.una = self.serie[self.lista.currentRow()]
            self.accept()

    def unisci_tutte(self):
        self.tutte = self._spuntate()
        self.accept()


def nome_libero(cartella, nome, est):
    """Un file che non esiste ancora: i risultati di prima non si toccano."""
    p, k = cartella / f"{nome}_nitido{est}", 2
    while p.exists():
        p, k = cartella / f"{nome}_nitido_{k}{est}", k + 1
    return p
