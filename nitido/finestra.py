"""La finestra: trascina gli scatti, Unisci, ritocca, salva."""
import signal
import sys
import traceback
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import (QLibraryInfo, QObject, QRunnable, QSize, Qt, QThreadPool,
                            QTimer, QTranslator, Signal)
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup,
                               QCheckBox, QComboBox, QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QRadioButton, QSlider, QToolButton,
                               QVBoxLayout, QWidget)

from . import motore
from .immagini import elenca, leggi, scrivi
from . import lingua
from .lingua import t
from .serie import ScegliSerie, nome_libero, trova_serie
from .tela import Tela, a_8bit

INVITO = ("Trascina qui gli scatti di una serie, o la loro cartella.\n\n"
          "Una cartella può contenere anche più serie, ciascuna nella sua sottocartella.")
SPIEGA = {
    "piramide": "Per funghi, insetti, peli, lamelle, rami. Nel dubbio, questa.",
    "profondita": "Per oggetti lisci e compatti: pietre, frutti, ceramica.",
}
DIFFERENZA = """
<h3>Che differenza c'è?</h3>
<p>Ogni scatto è nitido solo in una fetta della scena. I due metodi scelgono le parti
nitide in modo diverso.</p>
<p><b>Piramide</b><br>
Scompone ogni foto in strati, dai dettagli più fini alle forme più grandi. Per ogni strato
prende lo scatto più ricco di dettaglio, poi ricompone la foto.<br>
<b>Bene:</b> peli, lamelle, rametti e bordi che si sovrappongono.<br>
<b>Meno bene:</b> può accentuare un po' la grana e il contrasto.</p>
<p><b>Mappa di profondità</b><br>
Per ogni punto cerca quale scatto è a fuoco, disegna una mappa delle distanze e copia i
pixel da lì.<br>
<b>Bene:</b> superfici continue, sfumature delicate, colori fedeli agli originali.<br>
<b>Meno bene:</b> sbaglia più facilmente dove un oggetto passa davanti a un altro. È più
lento.</p>
<p><b>Come scegliere?</b> Comincia con la Piramide. Se le parti lisce ti sembrano sporche o
troppo contrastate, prova l'altro. Con «Prova veloce» li confronti in poco tempo.</p>
"""


class Segnali(QObject):
    fatto = Signal(object)
    errore = Signal(str)
    annullato = Signal()
    avanza = Signal(float, str)
    vivo = Signal(object)


class Lavoro(QRunnable):
    """Esegue f(segnali) fuori dal filo dell'interfaccia."""

    def __init__(self, f):
        super().__init__()
        self.f, self.segnali = f, Segnali()
        self.setAutoDelete(False)

    def run(self):
        try:
            r = self.f(self.segnali)
        except motore.Annullato:
            self.segnali.annullato.emit()
        except Exception as e:  # qualunque guasto va mostrato, non perso
            traceback.print_exc()
            self.segnali.errore.emit(str(e) or type(e).__name__)
        else:
            self.segnali.fatto.emit(r)


def miniatura(percorso):
    if percorso.suffix.lower() in {".jpg", ".jpeg"}:
        img = cv2.imdecode(np.fromfile(percorso, np.uint8), cv2.IMREAD_REDUCED_COLOR_8)
        if img is None:
            raise ValueError(t("Impossibile leggere {0}", percorso.name))
    else:
        img = a_8bit(leggi(percorso))
    s = 160 / max(img.shape[:2])
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)


class Finestra(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Nitido")
        self.resize(1280, 820)
        self.setAcceptDrops(True)
        self.pool, self.pool_mini = QThreadPool(), QThreadPool()
        self.pool_mini.setMaxThreadCount(3)
        self.lavori = set()
        self.serie = self.ris = self.ris8 = self.mappa8 = self.mappa = None
        self.vivo = None              # (foto, mappa colorata, mappa) mentre unisce
        self.ordine = []              # gli scatti in ordine di fuoco
        self.mini = {}
        self.coda = None              # più serie da unire in fila
        self.sorgente = None          # (indice nella serie, immagine allineata)
        self.annulli, self.tratto = [], None
        self.ferma = self.occupato = False
        self.salvato = True
        self.richiesta = 0
        self._componi()
        self._stato()

    # ------------------------------------------------------------ aspetto
    def _componi(self):
        sin = QWidget()
        sin.setFixedWidth(300)
        v = QVBoxLayout(sin)

        def titolo(testo):
            e = QLabel(f"<b>{testo}</b>")
            v.addWidget(e)
            return e

        self.t_scatti = titolo(t("1. Scatti"))
        r = QHBoxLayout()
        self.b_foto, self.b_cart = QPushButton(t("Aggiungi foto…")), QPushButton(t("Cartella…"))
        self.b_vuota = QPushButton(t("Svuota"))
        for b, f in ((self.b_foto, self.scegli_foto), (self.b_cart, self.scegli_cartella),
                     (self.b_vuota, self.svuota)):
            b.clicked.connect(f)
            r.addWidget(b)
        v.addLayout(r)
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(78, 52))
        self.lista.setSelectionMode(QListWidget.ExtendedSelection)
        self.lista.currentRowChanged.connect(self.scelto_scatto)
        self.lista.itemClicked.connect(self.cliccato_scatto)
        QShortcut(QKeySequence.Delete, self.lista, self.togli_scelti,
                  context=Qt.WidgetShortcut)
        v.addWidget(self.lista, 1)

        titolo(t("2. Metodo"))
        self.r_pir = QRadioButton(t("Piramide: dettagli fini"))
        self.r_prof = QRadioButton(t("Mappa di profondità: superfici lisce"))
        self.r_pir.setChecked(True)
        v.addWidget(self.r_pir)
        v.addWidget(self.r_prof)
        self.e_metodo = QLabel(wordWrap=True)
        v.addWidget(self.e_metodo)
        aiuto = QLabel(t('<a href="#">Quale scelgo?</a>'))
        aiuto.linkActivated.connect(lambda _: self.spiega_metodi())
        v.addWidget(aiuto)
        self.b_regola = QToolButton(text=t("Regolazioni"), checkable=True,
                                    arrowType=Qt.RightArrow, autoRaise=True,
                                    toolButtonStyle=Qt.ToolButtonTextBesideIcon)
        v.addWidget(self.b_regola)
        self.regola = QFrame()
        g = QVBoxLayout(self.regola)
        g.setContentsMargins(12, 0, 0, 0)
        self.c_all = QCheckBox(t("Allinea gli scatti"), checked=True)
        self.c_esp = QCheckBox(t("Uniforma la luminosità"), checked=True)
        g.addWidget(self.c_all)
        g.addWidget(self.c_esp)
        self.e_forza = QLabel()
        self.s_forza = QSlider(Qt.Horizontal)
        g.addWidget(self.e_forza)
        g.addWidget(self.s_forza)
        self.regola.hide()
        v.addWidget(self.regola)
        self.b_regola.toggled.connect(self.regola.setVisible)
        self.b_regola.toggled.connect(
            lambda s: self.b_regola.setArrowType(Qt.DownArrow if s else Qt.RightArrow))
        self.valori = {"piramide": 560, "profondita": 12}
        self.r_pir.toggled.connect(self._cursore)
        self.s_forza.valueChanged.connect(
            lambda x: self.valori.__setitem__(self.metodo(), x))
        self._cursore()

        self.c_prova = QCheckBox(t("Prova veloce, a misura ridotta"))
        v.addWidget(self.c_prova)
        self.b_unisci = QPushButton(t("Unisci"))
        self.b_unisci.setMinimumHeight(44)
        self.b_unisci.setStyleSheet("font-weight: bold; font-size: 13pt")
        self.b_unisci.clicked.connect(self.unisci)
        v.addWidget(self.b_unisci)

        des = QWidget()
        d = QVBoxLayout(des)
        d.setContentsMargins(0, 0, 0, 0)
        barra = QHBoxLayout()
        barra.setContentsMargins(6, 6, 8, 0)
        self.viste, self.gruppo = {}, QButtonGroup(self)
        for nome, testo, aiuto in (
                ("ris", t("Risultato"), t("La foto unita")),
                ("scatto", t("Scatto scelto"), t("Lo scatto selezionato nell'elenco")),
                ("mappa", t("Mappa del fuoco"), t("Da quale scatto viene ogni zona"))):
            b = QPushButton(testo, checkable=True, toolTip=aiuto)
            self.gruppo.addButton(b)
            self.viste[nome] = b
            b.clicked.connect(self.ridisegna)
            barra.addWidget(b)
        self.c_zone = QCheckBox(t("Zone a fuoco"), checked=True,
                                toolTip=t("Nello scatto scelto, evidenzia ciò che entra nel risultato"))
        self.c_zone.toggled.connect(self.ridisegna)
        barra.addWidget(self.c_zone)
        barra.addSpacing(16)
        self.b_adatta, self.b_100 = QPushButton(t("Intera")), QPushButton("100%")
        barra.addWidget(self.b_adatta)
        barra.addWidget(self.b_100)
        barra.addStretch()
        self.s_lingua = QComboBox(toolTip="Lingua / Language")
        for codice, nome in lingua.LINGUE.items():
            self.s_lingua.addItem(nome, codice)
        self.s_lingua.setCurrentIndex(self.s_lingua.findData(lingua.attuale))
        self.s_lingua.activated.connect(self.cambia_lingua)
        barra.addWidget(self.s_lingua)
        self.b_ritocca = QPushButton(t("3. Ritocca"), checkable=True)
        self.b_ritocca.toggled.connect(self.ritocco)
        self.b_annulla = QPushButton(t("Annulla tratto"),
                                     toolTip=t("Toglie l'ultima pennellata (Ctrl+Z)"))
        self.b_annulla.clicked.connect(self.annulla)
        self.b_salva = QPushButton(t("4. Salva…"))
        self.b_salva.clicked.connect(self.salva)
        for b in (self.b_ritocca, self.b_annulla, self.b_salva):
            barra.addWidget(b)
        d.addLayout(barra)

        self.guida = QFrame()
        gr = QHBoxLayout(self.guida)
        gr.setContentsMargins(8, 2, 8, 2)
        self.e_guida = QLabel(wordWrap=True)
        gr.addWidget(self.e_guida, 1)
        gr.addWidget(QLabel(t("Pennello")))
        self.s_raggio = QSlider(Qt.Horizontal, minimum=5, maximum=600, value=80)
        self.s_raggio.setFixedWidth(150)
        gr.addWidget(self.s_raggio)
        self.guida.hide()
        d.addWidget(self.guida)

        self.tela = Tela()
        self.tela.invito = t(INVITO)
        d.addWidget(self.tela, 1)
        self.b_adatta.clicked.connect(self.tela.adatta)
        self.b_100.clicked.connect(lambda: self.tela.mip and self.tela.al_vero())
        self.s_raggio.valueChanged.connect(self._raggio)
        self.tela.raggio_cambiato.connect(self.s_raggio.setValue)
        self.tela.pennellata.connect(self.dipingi)
        self.tela.finita.connect(self.fine_tratto)
        self.tela.sopra.connect(self.leggi_punto)

        basso = QHBoxLayout()
        basso.setContentsMargins(8, 0, 8, 6)
        self.e_stato = QLabel(wordWrap=True)
        self.p_barra = QProgressBar(maximum=1000, textVisible=False)
        self.p_barra.setFixedWidth(220)
        self.p_barra.hide()
        basso.addWidget(self.e_stato, 1)
        basso.addWidget(self.p_barra)
        d.addLayout(basso)

        c = QWidget()
        o = QHBoxLayout(c)
        o.setContentsMargins(0, 0, 0, 0)
        o.addWidget(sin)
        o.addWidget(des, 1)
        self.setCentralWidget(c)
        QShortcut(QKeySequence.Undo, self, self.annulla)
        QShortcut(QKeySequence.Save, self, self.salva)

    def metodo(self):
        return "piramide" if self.r_pir.isChecked() else "profondita"

    def _cursore(self, *_):
        m = self.metodo()
        testo, a, b = ((t("Meno grana  ←  →  più dettaglio"), 140, 1000) if m == "piramide"
                       else (t("Contorni precisi  ←  →  passaggi morbidi"), 4, 60))
        valore = self.valori[m]
        self.s_forza.blockSignals(True)
        self.s_forza.setRange(a, b)
        self.s_forza.setValue(valore)
        self.s_forza.blockSignals(False)
        self.e_forza.setText(testo)
        self.e_metodo.setText(f"<i>{t(SPIEGA[m])}</i>")

    def spiega_metodi(self):
        QMessageBox(QMessageBox.NoIcon, t("I due metodi"), 
                    DIFFERENZA if lingua.attuale == "it" else lingua.INGLESE_DIFFERENZA,
                    QMessageBox.Ok, self).exec()

    def cambia_lingua(self, _):
        """Riscrive i testi sul posto: scatti, risultato e ritocchi restano dove sono."""
        prima, nuova = lingua.attuale, self.s_lingua.currentData()
        if nuova == prima:
            return
        lingua.cambia(nuova)
        traduci_qt(QApplication.instance())
        # dal testo mostrato alla sua chiave italiana
        chiavi = {lingua.TESTI[prima].get(k, k): k for k in lingua.INGLESE}

        def nuovo(testo):
            grezzo = testo.removeprefix("<b>").removesuffix("</b>")
            return testo.replace(grezzo, t(chiavi[grezzo])) if grezzo in chiavi else testo

        for w in self.findChildren(QWidget):
            if isinstance(w, (QLabel, QAbstractButton)):
                w.setText(nuovo(w.text()))
            w.setToolTip(nuovo(w.toolTip()))
        self.tela.invito = t(INVITO)
        self.dici("")
        self._cursore()
        self._guida()
        self._stato()
        self.ridisegna()

    def _raggio(self, r):
        self.tela.raggio = r
        self.tela.update()

    def _stato(self):
        n, libero, ris = self.lista.count(), not self.occupato, self.ris is not None
        self.t_scatti.setText(f"<b>{t('1. Scatti')}</b>{f' ({n})' if n else ''}")
        for b in (self.b_foto, self.b_cart, self.r_pir, self.r_prof, self.regola, self.c_prova,
                  self.s_lingua):
            b.setEnabled(libero)
        self.b_vuota.setEnabled(libero and n > 0)
        self.b_unisci.setText(t("Unisci") if libero else t("Ferma"))
        self.b_unisci.setEnabled(not libero or n >= 2)
        self.viste["ris"].setEnabled(ris or self.vivo is not None)
        self.viste["mappa"].setEnabled(ris or self.vivo is not None)
        self.c_zone.setEnabled(ris)
        self.viste["scatto"].setEnabled(n > 0)
        for b in (self.b_ritocca, self.b_salva):
            b.setEnabled(ris and libero)
        self.b_annulla.setEnabled(bool(self.annulli) and libero)
        self.b_annulla.setVisible(self.b_ritocca.isChecked())

    def dici(self, testo):
        self.e_stato.setText(testo)

    # ------------------------------------------------------------ lavori
    def lancia(self, f, fatto, pool=None, errore=None):
        lav = Lavoro(f)
        self.lavori.add(lav)
        s = lav.segnali
        s.fatto.connect(fatto)
        s.errore.connect(errore or self.guasto)
        for fine in (s.fatto, s.errore, s.annullato):
            fine.connect(lambda *_: self.lavori.discard(lav))
        (pool or self.pool).start(lav)
        return lav

    def inizia(self, testo):
        self.occupato = True
        self.p_barra.setRange(0, 0)
        self.p_barra.show()
        self.dici(testo)
        self._stato()

    def finisci(self, testo=""):
        self.occupato = self.ferma = False
        self.vivo = None
        self.p_barra.hide()
        self.dici(testo)
        self._stato()

    def guasto(self, testo):
        self.finisci(t("Non riuscito."))
        self.torna_allo_scatto()
        if self.coda is not None:     # in fila: si annota e si va avanti
            self.coda["errori"].append(f"{self.coda['nome']}: {testo}")
            return self.prossima()
        QMessageBox.warning(self, "Nitido", testo)

    # ------------------------------------------------------------ scatti
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not self.occupato:
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.aggiungi([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def scegli_foto(self):
        f, _ = QFileDialog.getOpenFileNames(self, t("Scegli gli scatti"))
        self.aggiungi(f)

    def scegli_cartella(self):
        c = QFileDialog.getExistingDirectory(self, t("Scegli una serie, o la cartella che ne contiene più di una"))
        if c:
            self.aggiungi([c])

    def percorsi(self):
        return [self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())]

    def aggiungi(self, percorsi):
        if not percorsi or self.occupato:
            return
        if all(Path(p).is_dir() for p in percorsi):
            serie = trova_serie(percorsi)
            if len(serie) > 1:
                return self.piu_serie(serie, percorsi)
            if serie:
                percorsi = serie[0][1]
        presenti = set(self.percorsi())
        nuovi = [p for p in elenca(percorsi) if p not in presenti]
        if not nuovi:
            return self.dici(t("Qui non ci sono foto nuove da aggiungere."))
        if not self.scarta_risultato():
            return
        for p in nuovi:
            voce = QListWidgetItem(p.name)
            voce.setData(Qt.UserRole, p)
            voce.setSizeHint(QSize(0, 58))
            self.lista.addItem(voce)

            def pronta(img, p=p):
                h, w = img.shape[:2]
                q = QImage(img.data, w, h, img.strides[0], QImage.Format_BGR888)
                self.mini[p] = QPixmap.fromImage(q)
                self.colora_elenco()

            self.lancia(lambda _, p=p: miniatura(p), pronta, self.pool_mini,
                        lambda e: self.dici(e))
        self.dici(t("Quando ci sono tutti, premi «Unisci»."))
        if self.lista.currentRow() < 0:
            self.lista.setCurrentRow(0)
        self._stato()

    # ------------------------------------------------------------ più serie
    def piu_serie(self, serie, cartelle):
        base = Path(cartelle[0]) if len(cartelle) == 1 else Path(cartelle[0]).parent
        d = ScegliSerie(serie, base, self)
        if not d.exec() or not self.scarta_risultato():
            return
        if d.una:
            self.lista.clear()
            self.aggiungi(d.una[1])
        elif d.tutte:
            self.unisci_in_fila(d.tutte, d.destinazione, d.formato.currentData())

    def unisci_in_fila(self, serie, destinazione, est):
        try:
            destinazione.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return self.guasto(t("Non posso creare {0}: {1}", destinazione, e))
        self.c_prova.setChecked(False)
        self.coda = {"restano": list(serie), "totale": len(serie), "dove": destinazione,
                     "est": est, "errori": [], "fatte": 0, "nome": ""}
        self.prossima()

    def prossima(self):
        c = self.coda
        if not c["restano"]:
            return self.fine_fila(t("Finito"))
        c["nome"], foto = c["restano"].pop(0)
        self.scarta_risultato()
        self.lista.clear()
        self.aggiungi(foto)
        self.unisci()

    def fine_fila(self, come):
        c, self.coda = self.coda, None
        self.setWindowTitle("Nitido")
        testo = t("{0}: {1} serie su {2} salvate in {3}.", come, c['fatte'], c['totale'], c['dove'])
        self.dici(testo)
        if c["errori"]:
            QMessageBox.warning(self, "Nitido", testo + t("\n\nNon riuscite:\n")
                                + "\n".join(c["errori"]))

    def togli_scelti(self):
        if self.occupato or not self.lista.selectedItems() or not self.scarta_risultato():
            return
        for voce in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(voce))
        self._stato()
        self.scelto_scatto(self.lista.currentRow())

    def svuota(self):
        if self.scarta_risultato():
            self.lista.clear()
            self.tela.mostra(None)
            self.dici("")
            self._stato()

    def scarta_risultato(self):
        """Dimentica il risultato; chiede prima se non è stato salvato."""
        if self.ris is not None and not self.salvato:
            r = QMessageBox.question(self, "Nitido",
                                     t("Il risultato non è stato salvato. Lo scarto?"))
            if r != QMessageBox.Yes:
                return False
        self.b_ritocca.setChecked(False)
        self.serie = self.ris = self.ris8 = self.mappa8 = self.mappa = self.sorgente = None
        self.ordine = []
        self.colora_elenco()
        self.annulli, self.salvato = [], True
        return True

    def scelto_scatto(self, riga):
        """Carica lo scatto: allineato se c'è un risultato, altrimenti com'è."""
        self.richiesta += 1
        n, self.sorgente = self.richiesta, None
        if riga < 0:
            return
        p, serie = self.lista.item(riga).data(Qt.UserRole), self.serie
        if not self.b_ritocca.isChecked():
            self.viste["scatto"].setChecked(True)

        def carica(_):
            if n != self.richiesta:
                return None               # nel frattempo ne è stato scelto un altro
            if serie is not None:
                i = serie.percorsi.index(p)
                return i, serie.ricorda(i)
            return -1, leggi(p)

        def pronto(r):
            if r is not None and n == self.richiesta:
                self.sorgente = r
                self.ridisegna()

        self.lancia(carica, pronto, errore=self.dici)
        self._guida()

    def cliccato_scatto(self, _):
        """Anche se era già scelto: dalla mappa, un clic deve mostrarlo."""
        if not self.b_ritocca.isChecked():
            self.viste["scatto"].setChecked(True)
            self.ridisegna()

    def ridisegna(self, *_):
        foto, colori = self.vivo[:2] if self.vivo else (self.ris8, self.mappa8)
        if self.viste["mappa"].isChecked() and colori is not None:
            self.tela.mostra(colori)
        elif self.viste["ris"].isChecked() and foto is not None:
            self.tela.mostra(foto)
        elif self.sorgente is not None:
            i, img = self.sorgente
            img = a_8bit(img)
            if i >= 0 and self.mappa is not None and self.c_zone.isChecked():
                img, parte = motore.zone_a_fuoco(img, self.mappa, i, len(self.ordine))
                self.dici(t("{0}: dà al risultato il {1:.0%} della foto.",
                            self.ordine[i].name, parte))
            self.tela.mostra(img)
        self.tela.pennello = self.b_ritocca.isChecked() and self.viste["ris"].isChecked()
        self.tela.update()

    def colora_elenco(self):
        """Accanto a ogni miniatura il colore che lo scatto ha nella mappa."""
        n = len(self.ordine)
        for k in range(self.lista.count()):
            voce = self.lista.item(k)
            p = voce.data(Qt.UserRole)
            mini = self.mini.get(p)
            if mini is None:
                continue
            if p in self.ordine:
                b, g, r = motore.colora_profondita(
                    np.full((1, 1), self.ordine.index(p), np.float32), n)[0, 0].tolist()
                mini = QPixmap(mini)
                d = QPainter(mini)
                d.fillRect(0, 0, mini.width() // 8, mini.height(), QColor(r, g, b))
                d.end()
            voce.setIcon(QIcon(mini))

    def leggi_punto(self, x, y):
        """Nella mappa, dice quale scatto è a fuoco sotto il mouse."""
        mappa = self.vivo[2] if self.vivo else self.mappa
        if mappa is None or not self.viste["mappa"].isChecked() or not self.ordine:
            return
        h, w = mappa.shape
        i = int(np.clip(round(float(mappa[int(y * h), int(x * w)])), 0, len(self.ordine) - 1))
        self.dici(t("Qui è a fuoco {0} ({1}º di {2} in ordine di fuoco)",
                    self.ordine[i].name, i + 1, len(self.ordine)))

    def torna_allo_scatto(self):
        self.ordine = []
        self.colora_elenco()
        self.viste["scatto"].setChecked(True)
        self.ridisegna()

    # ------------------------------------------------------------ fusione
    def unisci(self):
        if self.occupato:
            self.ferma = True
            return self.dici(t("Mi fermo…"))
        if not self.scarta_risultato():
            return
        m, forza = self.metodo(), self.s_forza.value()
        op = motore.Opzioni(metodo=m, allinea=self.c_all.isChecked(),
                            esposizione=self.c_esp.isChecked(),
                            scala=0.33 if self.c_prova.isChecked() else 1.0)
        if m == "piramide":
            op.selettivita = forza / 10
        else:
            op.levigatura = float(forza)
        foto = self.percorsi()

        def lavora(segnali):
            serie = motore.Serie(foto, op, segnali.avanza.emit, lambda: self.ferma)
            n = len(serie)

            def mostra(img, mappa):
                bozza = a_8bit(img)
                segnali.vivo.emit((bozza, motore.mappa_fuoco(bozza, mappa, n), mappa,
                                   serie.percorsi))

            ris = motore.fondi(serie, mostra)
            unita = a_8bit(ris.immagine)
            return serie, ris, unita, motore.mappa_fuoco(unita, ris.profondita, n)

        if self.coda is not None:
            c = self.coda
            self.setWindowTitle(t("Nitido: serie {0}, {1} di {2}", c['nome'],
                                  c['totale'] - len(c['restano']), c['totale']))
        self.inizia(t("Leggo gli scatti…"))
        lav = self.lancia(lavora, self.unito)
        lav.segnali.avanza.connect(self.avanzato)
        lav.segnali.vivo.connect(self.dal_vivo)
        lav.segnali.annullato.connect(self.fermato)

    def fermato(self):
        self.finisci(t("Fermato."))
        self.torna_allo_scatto()
        if self.coda is not None:
            self.fine_fila(t("Fermato"))

    def dal_vivo(self, stato):
        """La foto e la mappa come sono dopo l'ultimo scatto aggiunto."""
        if not self.occupato:
            return
        prima, self.vivo = self.vivo is None, stato[:3]
        if prima:
            self.ordine = list(stato[3])
            self.colora_elenco()
            self.viste["ris"].setChecked(True)
            self._stato()
        if not self.viste["scatto"].isChecked():
            self.ridisegna()

    def avanzato(self, f, testo):
        self.p_barra.setRange(0, 1000)
        self.p_barra.setValue(int(f * 1000))
        if not self.ferma:
            serie = t("Serie {0}: ", self.coda['nome']) if self.coda is not None else ""
            self.dici(serie + testo + "…")

    def unito(self, r):
        self.serie, ris, self.ris8, self.mappa8 = r
        self.ris, self.mappa, self.salvato = ris.immagine, ris.profondita, False
        self.ordine = list(self.serie.percorsi)
        vista = "mappa" if self.viste["mappa"].isChecked() else "ris"
        self.serie._fermo = lambda: False
        h, w = self.ris.shape[:2]
        testo = t("Fatto: {0}×{1}.", w, h)
        if self.serie.op.scala != 1:
            testo += t(" È una prova ridotta: per la foto finale togli «Prova veloce».")
        if ris.avvisi:
            testo += t(" Attenzione, ") + "; ".join(ris.avvisi) + "."
        self.finisci(testo)
        self.scelto_scatto(self.lista.currentRow())
        self.viste[vista].setChecked(True)
        self.colora_elenco()
        self.ridisegna()
        if self.coda is not None:
            c = self.coda
            if ris.avvisi:
                c["errori"].append(t("{0}: salvata, ma ", c['nome']) + "; ".join(ris.avvisi))
            self.salva_in(nome_libero(c["dove"], c["nome"], c["est"]),
                          self.serie.percorsi[self.serie.rif])

    # ------------------------------------------------------------ ritocco
    def ritocco(self, acceso):
        self.guida.setVisible(acceso)
        if acceso:
            self.viste["ris"].setChecked(True)
            self._guida()
        self.ridisegna()
        self._stato()

    def _guida(self):
        voce = self.lista.currentItem()
        self.e_guida.setText(
            t("Dipingi per copiare da <b>{0}</b>. Scegli un altro scatto a "
                    "sinistra; tieni premuto <b>Spazio</b> per vederlo. Rotella: zoom. "
                    "Tasto destro: sposta.", voce.text())
            if voce else t("Scegli a sinistra lo scatto da cui copiare."))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space and self.ris is not None and self.sorgente:
            if not e.isAutoRepeat() and self.tratto is None:
                self.tela.pennello = False
                self.tela.mostra(a_8bit(self.sorgente[1]))
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.ridisegna()
        else:
            super().keyReleaseEvent(e)

    def dipingi(self, x, y, inizio):
        if self.ris is None or self.occupato:
            return
        if inizio:
            if self.sorgente is None:
                return self.dici(t("Un attimo: sto caricando lo scatto."))
            h, w = self.ris.shape[:2]
            self.tratto = {"prima": self.ris.copy(), "maschera": np.zeros((h, w), np.float32),
                           "da": self.sorgente[1], "box": [w, h, 0, 0]}
        tr = self.tratto
        if tr is None:
            return
        h, w = self.ris.shape[:2]
        r = self.tela.raggio
        x0, y0 = max(int(x - r), 0), max(int(y - r), 0)
        x1, y1 = min(int(x + r) + 2, w), min(int(y + r) + 2, h)
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.ogrid[y0:y1, x0:x1]
        d = np.sqrt((xx - x) ** 2 + (yy - y) ** 2) / r
        punta = np.clip((1 - d) / 0.4, 0, 1).astype(np.float32)   # bordo sfumato
        punta = punta * punta * (3 - 2 * punta)
        z = np.s_[y0:y1, x0:x1]
        # Il massimo, non la somma: ripassare nello stesso gesto non indurisce il bordo.
        m = tr["maschera"][z] = np.maximum(tr["maschera"][z], punta)
        a = m[..., None]
        self.ris[z] = tr["prima"][z] * (1 - a) + tr["da"][z] * a
        b = tr["box"]
        tr["box"] = [min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)]
        # mip[0] è ris8 stesso: la vista e i dati restano allineati
        self.tela.aggiorna(x0, y0, x1, y1, a_8bit(self.ris[z]))

    def fine_tratto(self):
        tr, self.tratto = self.tratto, None
        if tr is None or tr["box"][2] <= tr["box"][0]:
            return
        x0, y0, x1, y1 = tr["box"]
        self.annulli.append((x0, y0, tr["prima"][y0:y1, x0:x1].copy()))
        del self.annulli[:-20]
        self.salvato = False
        self._stato()

    def annulla(self):
        if not self.annulli or self.occupato or self.tratto:
            return
        x0, y0, pezzo = self.annulli.pop()
        h, w = pezzo.shape[:2]
        self.ris[y0:y0 + h, x0:x0 + w] = pezzo
        self.ris8[y0:y0 + h, x0:x0 + w] = a_8bit(pezzo)
        self.salvato = False
        self.ridisegna()
        self._stato()

    # ------------------------------------------------------------ salvataggio
    def salva(self):
        if self.ris is None or self.occupato:
            return
        rif = self.serie.percorsi[self.serie.rif]
        proposta = rif.parent.parent / f"{rif.parent.name}_nitido.tif"
        filtri = {t("TIFF 16 bit, per lavorarci ancora (*.tif)"): ".tif",
                  t("JPEG, per condividere (*.jpg)"): ".jpg", t("PNG 16 bit (*.png)"): ".png"}
        dlg = QFileDialog(self, t("Salva la foto unita"), str(proposta.parent))
        dlg.setAcceptMode(QFileDialog.AcceptSave)
        dlg.setNameFilters(list(filtri))
        dlg.setDefaultSuffix("tif")
        dlg.filterSelected.connect(lambda f: dlg.setDefaultSuffix(filtri[f][1:]))
        dlg.selectFile(proposta.name)
        if not dlg.exec():
            return
        nome = Path(dlg.selectedFiles()[0])
        est = filtri.get(dlg.selectedNameFilter(), ".tif")
        finale = nome if nome.suffix.lower() in {".tif", ".tiff", ".jpg", ".jpeg", ".png"} \
            else nome.with_name(nome.name + est)
        if finale in self.serie.percorsi:
            return self.guasto(t("Questo è uno degli scatti originali: scegli un altro nome."))
        if finale != nome and finale.exists():
            r = QMessageBox.question(self, "Nitido", t("{0} esiste già. Lo sostituisco?", finale.name))
            if r != QMessageBox.Yes:
                return
        self.salva_in(finale, rif)

    def salva_in(self, percorso, rif):
        self.b_ritocca.setChecked(False)
        self.inizia(t("Salvo {0}…", percorso.name))

        def fatto(_):
            self.salvato = True
            fermare = self.ferma
            self.finisci(t("Salvato in {0}", percorso))
            if self.coda is not None:
                self.coda["fatte"] += 1
                self.fine_fila(t("Fermato")) if fermare else self.prossima()

        self.lancia(lambda _: scrivi(percorso, self.ris, rif), fatto)

    def closeEvent(self, e):
        if self.ris is not None and not self.salvato and QMessageBox.question(
                self, "Nitido", t("Il risultato non è stato salvato. Esco lo stesso?")) \
                != QMessageBox.Yes:
            return e.ignore()
        self.ferma = True
        self.coda = None
        self.richiesta += 1
        self.pool_mini.clear()
        self.pool.waitForDone()
        self.pool_mini.waitForDone()
        e.accept()


def traduci_qt(app):
    """Anche i pulsanti di Qt (Sì, No, Salva…) nella lingua scelta."""
    if getattr(app, "_nitido_qt", None):
        app.removeTranslator(app._nitido_qt)
    app._nitido_qt = tr = QTranslator(app)
    if tr.load(f"qtbase_{lingua.attuale}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)


def avvia(percorsi=()):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Nitido")
    app.setDesktopFileName("nitido")
    traduci_qt(app)
    f = Finestra()
    f.show()

    def ctrl_c(*_):
        # il primo chiude con garbo, e chiede se c'è un risultato da salvare;
        # il secondo interrompe subito
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        print(t("\nChiudo Nitido… (di nuovo Ctrl+C per uscire subito)"), file=sys.stderr)
        QTimer.singleShot(0, f.close)

    signal.signal(signal.SIGINT, ctrl_c)
    # Python gestisce i segnali solo quando gira: Qt gli cede il passo ogni tanto
    battito = QTimer(f)
    battito.timeout.connect(lambda: None)
    battito.start(200)
    if percorsi:
        f.aggiungi(percorsi)
    return app.exec()
