"""Visore con zoom, spostamento e pennello, fluido anche a 24 MP."""
import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

LIVELLI = 5


def a_8bit(img):
    return cv2.convertScaleAbs(img, alpha=255)


class Tela(QWidget):
    pennellata = Signal(float, float, bool)   # x, y nell'immagine; True = inizio
    finita = Signal()
    raggio_cambiato = Signal(int)
    sopra = Signal(float, float)              # mouse, in parti di immagine (0..1)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMinimumSize(420, 320)
        self.mip, self.zoom, self.origine = [], 1.0, QPointF(0, 0)
        self.adatta_sempre, self.pennello, self.raggio = True, False, 80
        self._presa = self._dipinge = self._ultimo = None
        self.mouse = None
        self.invito = ""

    def mostra(self, img8):
        """img8: BGR uint8. Conserva l'inquadratura se le misure non cambiano."""
        if img8 is None:
            self.mip = []
            return self.update()
        uguale = self.mip and self.mip[0].shape == img8.shape
        self.mip = [np.ascontiguousarray(img8)]
        for _ in range(LIVELLI - 1):
            m = self.mip[-1]
            if min(m.shape[:2]) < 64:
                break
            self.mip.append(cv2.resize(m, (m.shape[1] // 2, m.shape[0] // 2),
                                       interpolation=cv2.INTER_AREA))
        if not uguale:
            self.adatta()
        self.update()

    def aggiorna(self, x0, y0, x1, y1, img8):
        """Sostituisce il solo rettangolo dipinto, a tutte le misure."""
        self.mip[0][y0:y1, x0:x1] = img8
        for k in range(1, len(self.mip)):
            s, h, w = self.mip[k - 1], *self.mip[k].shape[:2]
            x0, y0 = x0 // 2, y0 // 2
            x1, y1 = min((x1 + 1) // 2, w), min((y1 + 1) // 2, h)
            if x1 <= x0 or y1 <= y0:
                break
            self.mip[k][y0:y1, x0:x1] = cv2.resize(
                s[2 * y0:2 * y1, 2 * x0:2 * x1], (x1 - x0, y1 - y0),
                interpolation=cv2.INTER_AREA)
        self.update()

    def adatta(self):
        if self.mip:
            h, w = self.mip[0].shape[:2]
            self.zoom = min(self.width() / w, self.height() / h)
            self.origine = QPointF((self.width() - w * self.zoom) / 2,
                                   (self.height() - h * self.zoom) / 2)
        self.adatta_sempre = True
        self.update()

    def al_vero(self):
        self._zoom_su(1.0, QPointF(self.width() / 2, self.height() / 2))

    def _zoom_su(self, zoom, punto):
        h, w = self.mip[0].shape[:2]
        zoom = min(max(zoom, 0.5 * min(self.width() / w, self.height() / h)), 8)
        self.origine = punto - (punto - self.origine) * (zoom / self.zoom)
        self.zoom, self.adatta_sempre = zoom, False
        self.update()

    def _nell_immagine(self, p):
        q = (p - self.origine) / self.zoom
        return q.x(), q.y()

    # -- eventi
    def resizeEvent(self, _):
        if self.adatta_sempre:
            self.adatta()

    def wheelEvent(self, e):
        if not self.mip:
            return
        d = e.angleDelta().y() / 120
        if self.pennello and e.modifiers() & Qt.ControlModifier:
            self.raggio_cambiato.emit(int(np.clip(self.raggio * 1.15 ** d, 5, 600)))
        else:
            self._zoom_su(self.zoom * 1.2 ** d, e.position())

    def mousePressEvent(self, e):
        if not self.mip:
            return
        if self.pennello and e.button() == Qt.LeftButton:
            self._dipinge = True
            self._ultimo = self._nell_immagine(e.position())
            self.pennellata.emit(*self._ultimo, True)
        elif e.button() in (Qt.LeftButton, Qt.MiddleButton, Qt.RightButton):
            self._presa = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        self.mouse = e.position()
        if self.mip:
            x, y = self._nell_immagine(self.mouse)
            h, w = self.mip[0].shape[:2]
            if 0 <= x < w and 0 <= y < h:
                self.sopra.emit(x / w, y / h)
        if self._dipinge:
            # punti intermedi: un gesto veloce resta una linea continua
            (xa, ya), (x, y) = self._ultimo, self._nell_immagine(e.position())
            passi = int(np.hypot(x - xa, y - ya) / max(self.raggio / 4, 1))
            if passi:
                for t in range(1, passi + 1):
                    self.pennellata.emit(xa + (x - xa) * t / passi,
                                         ya + (y - ya) * t / passi, False)
                self._ultimo = x, y
        elif self._presa is not None:
            self.origine += e.position() - self._presa
            self._presa, self.adatta_sempre = e.position(), False
        self.update()

    def mouseReleaseEvent(self, _):
        if self._dipinge:
            self._dipinge = None
            self.finita.emit()
        self._presa = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, e):
        if self.pennello:
            self.mousePressEvent(e)
        elif self.mip:
            if self.adatta_sempre:
                self._zoom_su(1.0, e.position())
            else:
                self.adatta()

    def leaveEvent(self, _):
        self.mouse = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1c1c1c"))
        if not self.mip:
            p.setPen(QColor("#a8a8a8"))
            f = p.font()
            f.setPointSizeF(f.pointSizeF() * 1.5)
            p.setFont(f)
            p.drawText(self.rect().adjusted(40, 40, -40, -40),
                       Qt.AlignCenter | Qt.TextWordWrap, self.invito)
            return
        # la misura più piccola che basti per lo zoom attuale
        k = 0
        while k + 1 < len(self.mip) and self.zoom * 2 ** (k + 1) <= 1:
            k += 1
        m = self.mip[k]
        h, w = m.shape[:2]
        H, W = self.mip[0].shape[:2]
        immagine = QImage(m.data, w, h, m.strides[0], QImage.Format_BGR888)
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom < 2)
        tutto = QRectF(self.origine.x(), self.origine.y(), W * self.zoom, H * self.zoom)
        vista = tutto.intersected(QRectF(self.rect()))
        sx, sy = w / tutto.width(), h / tutto.height()
        p.drawImage(vista, immagine, QRectF((vista.x() - tutto.x()) * sx,
                                            (vista.y() - tutto.y()) * sy,
                                            vista.width() * sx, vista.height() * sy))
        if self.pennello and self.mouse is not None:
            p.setRenderHint(QPainter.Antialiasing)
            r = self.raggio * self.zoom
            for colore, spess in (("#000000", 3), ("#ffffff", 1.2)):
                p.setPen(QPen(QColor(colore), spess))
                p.drawEllipse(self.mouse, r, r)
