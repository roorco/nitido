"""Allineamento e fusione di una serie di scatti a fuoco variabile."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Lock

import cv2
import numpy as np

from .immagini import leggi
from .lingua import t

LUMA = np.array([[0.114, 0.587, 0.299]], np.float32)  # pesi in ordine BGR


class Annullato(Exception):
    pass


@dataclass(kw_only=True)   # per nome: aggiungerne una non sposta le altre
class Opzioni:
    metodo: str = "piramide"      # "piramide" | "profondita"
    allinea: bool = True
    esposizione: bool = True
    selettivita: float = 56.0     # alto: vince lo scatto migliore; basso: media
    guida: float = 1.0            # quanto le scale grandi decidono per quelle fini
    coerenza: float = 4.0         # quanto conta il fuoco dell'area circostante
    area: float = 0.008           # raggio di quell'area, in parti del lato lungo
    soglia: float = 1.2           # dettaglio (centesimi) sotto cui le tonalità si mescolano
    raggio: float = 2.0           # finestra (px) su cui si misura la nitidezza
    levigatura: float = 12.0      # solo profondità: morbidezza della mappa
    scala: float = 1.0


@dataclass
class Risultato:
    immagine: np.ndarray
    profondita: np.ndarray | None
    avvisi: list = field(default_factory=list)


def luma(img):
    return cv2.transform(img, LUMA)


# ---------------------------------------------------------------- allineamento

def _similitudine(a, b, tx, ty):
    return np.array([[1 + a, -b, tx], [b, 1 + a, ty], [0, 0, 1]], np.float64)


def _campiona(img, M, forma):
    """Campiona img nei punti M·x, con x sulla griglia di uscita."""
    return cv2.warpAffine(img, M[:2], (forma[1], forma[0]),
                          flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=-1)


def _porta_a_scala(M, s):
    """Riscrive M per un'immagine ingrandita di s, con centri dei pixel a .5."""
    S = np.array([[s, 0, (s - 1) / 2], [0, s, (s - 1) / 2], [0, 0, 1]])
    return S @ M @ np.linalg.inv(S)


def stima(fisso, mobile):
    """Similitudine M tale che mobile(M·x) ≈ fisso(x). Restituisce M e l'accordo.

    Gauss-Newton dal grande al piccolo; guadagno e scarto di luminosità sono
    incognite come le altre, così l'esposizione non disturba la geometria.
    """
    pir = [(fisso, mobile)]
    while min(pir[-1][0].shape) > 120:
        pir.append(tuple(cv2.pyrDown(i) for i in pir[-1]))
    M = np.eye(3)
    for liv in range(len(pir) - 1, -1, -1):
        T, I = pir[liv]
        if liv < len(pir) - 1:
            # pyrDown campiona i pixel pari: gli indici raddoppiano senza mezzo pixel
            M = np.diag([2., 2., 1.]) @ M @ np.diag([.5, .5, 1.])
        h, w = T.shape
        n = max(h, w) / 2
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        x, y = (x - w / 2) / n, (y - h / 2) / n
        # Le coordinate normalizzate tengono ben condizionato il sistema.
        C = np.array([[1 / n, 0, -w / 2 / n], [0, 1 / n, -h / 2 / n], [0, 0, 1]])
        Ci = np.linalg.inv(C)
        for _ in range(25):
            W = _campiona(I, M, T.shape)
            ok = cv2.erode((W >= 0).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            if ok.mean() < 0.2:
                return np.eye(3), 0.0
            gx = cv2.Sobel(W, cv2.CV_32F, 1, 0, scale=n / 8)[ok]
            gy = cv2.Sobel(W, cv2.CV_32F, 0, 1, scale=n / 8)[ok]
            xo, yo, Wo, To = x[ok], y[ok], W[ok], T[ok]
            J = np.stack([gx * xo + gy * yo, gy * xo - gx * yo, gx, gy, Wo,
                          np.ones_like(Wo)])
            r = To - Wo
            A0 = np.stack([Wo, np.ones_like(Wo)])
            k = np.linalg.lstsq((A0 @ A0.T).astype(float), A0 @ r, rcond=None)[0]
            e = np.abs(r - k @ A0)
            soglia = 2.5 * np.median(e) + 1e-6
            peso = np.minimum(1, soglia / np.maximum(e, 1e-9))  # Huber
            JP = J * peso
            d = np.linalg.lstsq((JP @ J.T).astype(float), JP @ r, rcond=None)[0]
            M = M @ Ci @ _similitudine(*d[:4]) @ C
            if np.abs(d[:4]).max() * n < 0.01:
                break
    W = _campiona(pir[0][1], M, fisso.shape)
    ok = W >= 0
    a, b = fisso[ok], W[ok]
    return M, float(np.corrcoef(a, b)[0, 1])


# ---------------------------------------------------------------- esposizione

def _curva(x, c):
    """Curva dei toni con nero e bianco fermi: non brucia le luci."""
    return x + x * (1 - x) * (c[0] + c[1] * x)


def _stima_curva(x, y, rigore):
    """Coefficienti di _curva tali che _curva(x) ≈ y, poco sensibili agli intrusi."""
    A = np.stack([x * (1 - x), x * x * (1 - x)], 1).astype(np.float64)
    d, p, c = (y - x).astype(np.float64), np.ones(len(x)), np.zeros(2)
    freno = np.diag([1e-6, rigore]) * len(x)
    for _ in range(6):
        c = np.linalg.solve((A * p[:, None]).T @ A + freno, (A * p[:, None]).T @ d)
        e = np.abs(d - A @ c)
        p = np.minimum(1, (1.5 * np.median(e) + 1e-6) / np.maximum(e, 1e-9))
    return c


def confronta_toni(fisso, mobile, M):
    """La curva che porta i toni di `mobile` su quelli di `fisso`.

    Una fotocamera comprime le luci: cambiando esposizione le ombre variano molto più
    dei bianchi, e un solo moltiplicatore lascerebbe chiazze. Si guardano immagini
    molto ammorbidite, così la differenza di fuoco conta poco.
    """
    W = _campiona(mobile, M, fisso.shape)
    ok = cv2.erode((W >= 0).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    W = np.where(ok, W, fisso)
    s = max(fisso.shape) / 50
    a, b = (cv2.GaussianBlur(i.astype(np.float32), (0, 0), s) for i in (fisso, W))
    z = (np.s_[::6], np.s_[::6])
    a, b, ok = a[z], b[z], ok[z]
    usa = ok & (b > .02) & (b < .97) & (a < .97)
    return _stima_curva(b[usa], a[usa], 1e-4) if usa.sum() > 200 else np.zeros(2)


# ---------------------------------------------------------------- la serie

class Serie:
    """Scatti ordinati, con la loro geometria comune."""

    def __init__(self, percorsi, opzioni, avanza=None, fermo=None):
        if len(percorsi) < 2:
            raise ValueError(t("Servono almeno due scatti."))
        self.percorsi, self.op = list(percorsi), opzioni
        self._avanza = avanza or (lambda frazione, testo: None)
        self._fermo = fermo or (lambda: False)
        self.avvisi, self._cache, self._chiave = [], OrderedDict(), Lock()
        self._prepara()

    def __len__(self):
        return len(self.percorsi)

    def avanza(self, frazione, testo):
        if self._fermo():
            raise Annullato
        self._avanza(frazione, testo)

    def _piccola(self, p):
        img = luma(leggi(p, self.op.scala))
        s = min(1.0, 1500 / max(img.shape))
        return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), img.shape, s

    def _prepara(self):
        n = len(self)
        # toni[i]: come i toni dello scatto i diventano quelli del primo
        griglia = np.linspace(0, 1, 513)
        M, toni = [np.eye(3)], [griglia]
        precedente = None
        with ThreadPoolExecutor(3) as ex:
            for i, (img, forma, s) in enumerate(ex.map(self._piccola, self.percorsi)):
                self.avanza(0.35 * i / n, t("Allineo {0} di {1}", i + 1, n))
                if i == 0:
                    self.forma = forma
                elif forma != self.forma:
                    raise ValueError(t("{0} ha dimensioni diverse dagli altri scatti.",
                                       self.percorsi[i].name))
                else:
                    if self.op.allinea:
                        m, accordo = stima(precedente, img)
                        if accordo < 0.85:
                            self.avvisi.append(
                                t("{0}: allineamento incerto (accordo {1:.2f} con lo "
                                  "scatto precedente)", self.percorsi[i].name, accordo))
                    else:
                        m = np.eye(3)
                    c = confronta_toni(precedente, img, m) if self.op.esposizione else (0, 0)
                    toni.append(np.interp(_curva(griglia, c), griglia, toni[-1]))
                    M.append(_porta_a_scala(m, 1 / s) @ M[-1])
                precedente = img
        scale = np.array([np.sqrt(abs(np.linalg.det(m[:2, :2]))) for m in M])
        ordine = self._ordine_fuoco(scale)
        if ordine is not None:
            self.percorsi = [self.percorsi[i] for i in ordine]
            M, toni = [M[i] for i in ordine], [toni[i] for i in ordine]
            scale = scale[ordine]
        # Riferimento: lo scatto con il campo più stretto (scala maggiore). Gli altri
        # lo coprono tutto, quindi non restano margini vuoti da ritagliare.
        self.rif = int(np.argmax(scale)) if self.op.allinea else n // 2
        inv = np.linalg.inv(M[self.rif])
        self.M = [m @ inv for m in M]
        # Luce di riferimento: lo scatto di esposizione mediana.
        self.rif_toni = int(np.argsort([t[256] for t in toni])[n // 2])
        base = np.maximum.accumulate(toni[self.rif_toni])
        self.curve = [_stima_curva(griglia, np.interp(t, base, griglia), 0) for t in toni]
        self._ritaglio()

    @staticmethod
    def _ordine_fuoco(scale):
        """L'ingrandimento segue il fuoco: rivela gli scatti fuori sequenza.

        Capita con il bracketing che parte dal fuoco corrente e poi torna indietro.
        """
        campo = scale.max() - scale.min()
        if campo < 0.01:
            return None  # ingrandimento quasi costante: non dice nulla
        verso = 1 if np.polyfit(np.arange(len(scale)), scale, 1)[0] >= 0 else -1
        ritorno = (np.maximum.accumulate(verso * scale) - verso * scale).max()
        return np.argsort(verso * scale, kind="stable") if ritorno > 0.15 * campo else None

    def _ritaglio(self):
        """Rettangolo coperto da tutti gli scatti (rotazioni piccole)."""
        h, w = self.forma
        x0 = y0 = 0.0
        x1, y1 = w - 1.0, h - 1.0
        for m in self.M:
            # angoli dello scatto riportati sulla griglia di riferimento
            q = np.linalg.inv(m) @ np.array([[0, w - 1, w - 1, 0], [0, 0, h - 1, h - 1],
                                             [1, 1, 1, 1.]])
            x0, x1 = max(x0, q[0, 0], q[0, 3]), min(x1, q[0, 1], q[0, 2])
            y0, y1 = max(y0, q[1, 0], q[1, 1]), min(y1, q[1, 2], q[1, 3])
        # il millesimo assorbe l'arrotondamento: 1e-13 non deve diventare un pixel
        x0, y0 = int(np.ceil(x0 - 1e-3)), int(np.ceil(y0 - 1e-3))
        x1, y1 = int(x1 + 1e-3), int(y1 + 1e-3)
        self.riquadro = x0, y0, x1 - x0 + 1, y1 - y0 + 1
        if self.riquadro[2] < w * 0.3 or self.riquadro[3] < h * 0.3:
            raise ValueError(t("Gli scatti si sovrappongono troppo poco: sono della stessa serie?"))

    def scatto(self, i):
        """Lo scatto i, allineato e corretto in luminosità."""
        img = leggi(self.percorsi[i], self.op.scala)
        x0, y0, w, h = self.riquadro
        m = self.M[i] @ np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1.]])
        if np.abs(m - np.eye(3)).max() > 1e-9:
            img = cv2.warpAffine(img, m[:2], (w, h),
                                 flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_REFLECT_101)
        else:
            img = img[:h, :w].copy()  # nessuno spostamento, ma il ritaglio resta
        np.clip(img, 0, 1, out=img)
        c = self.curve[i].astype(np.float32)
        if np.abs(c).max() > 1e-4:
            img = np.clip(_curva(img, c), 0, 1)
        return img

    def ricorda(self, i, quanti=4):
        """Come scatto(), ma tiene in memoria gli ultimi usati (per il ritocco)."""
        with self._chiave:
            if i not in self._cache:
                self._cache[i] = self.scatto(i)
            self._cache.move_to_end(i)
            while len(self._cache) > quanti:
                self._cache.popitem(last=False)
            return self._cache[i]

    def scorri(self, da, a, testo):
        """Gli scatti in ordine, con il successivo già in lettura."""
        n = len(self)
        with ThreadPoolExecutor(1) as ex:
            prossimo = ex.submit(self.scatto, 0)
            for i in range(n):
                img = prossimo.result()
                if i + 1 < n:
                    prossimo = ex.submit(self.scatto, i + 1)
                self.avanza(da + (a - da) * i / n, t("{0} {1} di {2}", testo, i + 1, n))
                yield i, img


# ---------------------------------------------------------------- fusione

def _log_pesi(dettagli, fondo, op):
    """Il logaritmo del peso dello scatto a ogni scala, guidato anche dalle due scale più grandi.

    Alla scala fine una trama tenue vale quanto il rumore: da sola non dice quale
    scatto è a fuoco, e la media la cancellerebbe. Più su il rumore è già attenuato.
    """
    # ampiezza in centesimi, in logaritmo: la guida è una media geometrica
    amp = [cv2.log(100 * cv2.sqrt(cv2.GaussianBlur(d * d, (0, 0), op.raggio)) + 0.02)
           for d in dettagli]
    # Il fuoco su un'area larga. Un riflesso sfocato è un disco dal bordo netto, che
    # da vicino pare dettaglio; ma a fuoco la stessa luce, concentrata, ha più energia.
    k = min(2, len(dettagli) - 1)
    h, w = dettagli[k].shape
    fini = sum(cv2.resize(d * d, (w, h), interpolation=cv2.INTER_AREA)
               for d in dettagli[:k + 1])
    fini = cv2.GaussianBlur(fini, (0, 0), max(1.0, op.area * max(h, w)))
    intorno = cv2.log(100 * cv2.sqrt(fini) + 0.02)

    def certo(forma):
        """0 dove non c'è nulla da mettere a fuoco, 1 dove il dettaglio è sicuro.

        Su uno sfondo vuoto ogni scelta è casuale: per le tonalità larghe, dove si
        vedrebbero le chiazze, lì gli scatti si mescolano.
        """
        e = cv2.resize(cv2.exp(intorno), (forma[1], forma[0]), interpolation=cv2.INTER_AREA)
        return e * e / (e * e + op.soglia ** 2)

    pesi = []
    for liv, a in enumerate(amp):
        tot = a + op.coerenza * cv2.resize(intorno, (a.shape[1], a.shape[0]))
        forza = 1.0 + op.coerenza
        for su, f in ((1, op.guida), (2, op.guida)):
            if liv + su < len(amp):
                tot += f * cv2.resize(amp[liv + su], (a.shape[1], a.shape[0]))
                forza += f
        tot *= op.selettivita / forza
        pesi.append(tot)
    h, w = fondo.shape[:2]
    pesi.append(cv2.resize(pesi[-1], (w, h), interpolation=cv2.INTER_AREA) * certo((h, w)))
    return pesi


def _ricomponi(num, den, fino):
    """Somma le scale dalla più grande fino a quella indicata (0 = misura piena)."""
    out = num[-1] / den[-1][..., None]
    for liv in range(len(num) - 2, fino - 1, -1):
        n = num[liv]
        out = cv2.pyrUp(out, dstsize=(n.shape[1], n.shape[0])) + n / den[liv][..., None]
    return out


def fondi_piramide(serie, mostra=None):
    """Piramide laplaciana: a ogni scala pesa di più lo scatto più dettagliato."""
    op = serie.op
    x, y, w, h = serie.riquadro
    # Pochi livelli: più si scende, più le sfocature larghe dei piani vicini
    # si spandono sul fondo.
    livelli = max(1, int(np.log2(min(w, h))) - 6)
    num, den, vetta = ([None] * (livelli + 1) for _ in range(3))
    minimo = massimo = indice = None
    mappa = min(2, livelli - 1)     # scala della mappa dello scatto dominante
    for i, img in serie.scorri(0.35, 0.97, t("Fondo")):
        if minimo is None:
            minimo, massimo = img.copy(), img.copy()
        else:
            cv2.min(minimo, img, minimo)
            cv2.max(massimo, img, massimo)
        g, bande = img, []
        for _ in range(livelli):
            giu = cv2.pyrDown(g)
            bande.append(g - cv2.pyrUp(giu, dstsize=(g.shape[1], g.shape[0])))
            g = giu
        logpesi = _log_pesi([luma(b) for b in bande], g, op)
        # Anche il fondo segue lo scatto a fuoco: la media di tutti, sfocati
        # compresi, stenderebbe un velo chiaro e toglierebbe contrasto.
        bande.append(g)
        for liv, lp in enumerate(logpesi):
            if vetta[liv] is None:
                vetta[liv], num[liv], den[liv] = lp, bande[liv], np.ones_like(lp)
                if liv == mappa:
                    indice = np.zeros_like(lp)
                continue
            # Pesi relativi al massimo visto finora: i valori assoluti, elevati a
            # potenze così alte, uscirebbero dai limiti dei float32.
            nuova = cv2.max(vetta[liv], lp)
            if liv == mappa:
                indice[lp > vetta[liv]] = i
            # sotto 1e-9 vale zero: i numeri minuscoli rallentano molto il processore
            cala, p = (cv2.threshold(cv2.exp(e - nuova), 1e-9, 0, cv2.THRESH_TOZERO)[1]
                       for e in (vetta[liv], lp))
            num[liv] = num[liv] * cala[..., None] + bande[liv] * p[..., None]
            den[liv] = den[liv] * cala + p
            vetta[liv] = nuova
        if mostra:
            # le sole scale grandi: un quarto di misura, un sedicesimo del lavoro
            mostra(np.clip(_ricomponi(num, den, mappa), 0, 1), indice.copy())
    serie.avanza(0.97, t("Ricompongo"))
    out = _ricomponi(num, den, 0)
    # Nessun pixel esce dai valori visti negli scatti: toglie gli aloni da ricomposizione.
    out = cv2.min(cv2.max(out, minimo), massimo)
    return out, cv2.resize(cv2.medianBlur(indice, 5), (w, h))


def mappa_profondita(serie, da, a):
    """Per ogni punto, la posizione (anche frazionaria) dello scatto più nitido."""
    op, volume = serie.op, []
    for _, img in serie.scorri(da, a, t("Misuro la nitidezza")):
        g = cv2.pyrDown(luma(img))
        tot = 0
        for s in (1.0, 2.0):
            d = cv2.GaussianBlur(g, (0, 0), s) - cv2.GaussianBlur(g, (0, 0), 2 * s)
            tot = tot + s * d * d
        tot = cv2.GaussianBlur(tot, (0, 0), op.raggio)
        volume.append(cv2.resize(tot, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
    V = np.sqrt(np.stack(volume))
    n = len(V)
    k = V.argmax(0)
    picco = np.take_along_axis(V, k[None], 0)[0]
    kc = np.clip(k, 1, n - 2) if n > 2 else k
    if n > 2:  # vertice della parabola per tre punti: precisione sotto lo scatto
        l, c, r = (np.take_along_axis(V, (kc + j)[None], 0)[0] for j in (-1, 0, 1))
        curva = l - 2 * c + r
        delta = np.where(curva < -1e-9, 0.5 * (l - r) / np.minimum(curva, -1e-9), 0)
        prof = np.where(k == kc, k + np.clip(delta, -.5, .5), k)
    else:
        prof = k.astype(float)
    prof = prof.astype(np.float32)
    # Fiducia: quanto il picco emerge sulla mediana, e quanto dettaglio c'è.
    rumore = 3 * np.percentile(picco, 5) + 1e-6
    fid = (picco - np.median(V, 0)) * (picco / (picco + rumore)) ** 4
    fid = (fid * fid).astype(np.float32)
    # Convoluzione normalizzata: le zone lisce prendono la profondità dai vicini sicuri.
    num, den = prof * fid, fid
    s, tot_n, tot_d = op.levigatura / 4, 0, 0
    for passo in range(5):
        c = 0.02 ** passo
        tot_n = tot_n + c * cv2.GaussianBlur(num, (0, 0), s * 2 ** passo)
        tot_d = tot_d + c * cv2.GaussianBlur(den, (0, 0), s * 2 ** passo)
    prof = np.where(tot_d > 1e-12, tot_n / np.maximum(tot_d, 1e-12), prof)
    _, _, w, h = serie.riquadro
    return cv2.resize(prof.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)


def fondi_profondita(serie, mostra=None):
    """Prende ogni pixel dai due scatti vicini alla sua profondità: colori intatti."""
    prof = mappa_profondita(serie, 0.35, 0.65)
    out = 0
    for i, img in serie.scorri(0.65, 0.99, t("Fondo")):
        out = out + img * np.maximum(0, 1 - np.abs(prof - i))[..., None]
        if mostra:
            mostra(*(cv2.resize(x, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
                     for x in (out, prof)))
    return out, prof


METODI = {"piramide": fondi_piramide, "profondita": fondi_profondita}


def fondi(serie, mostra=None):
    """`mostra(immagine, mappa)`, se dato, riceve lo stato dopo ogni scatto, in piccolo."""
    img, prof = METODI[serie.op.metodo](serie, mostra)
    serie.avanza(1.0, t("Fatto"))
    return Risultato(img, prof, serie.avvisi)


def colora_profondita(prof, n):
    """Un colore per scatto, dal blu (primo) al rosso (ultimo)."""
    v = np.clip(20 + prof / max(n - 1, 1) * 215, 0, 255).astype(np.uint8)
    return cv2.applyColorMap(v, cv2.COLORMAP_TURBO)


def mappa_fuoco(img8, prof, n):
    """I colori degli scatti stesi sulla foto, che resta riconoscibile."""
    grigio = cv2.cvtColor(cv2.cvtColor(img8, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    return cv2.addWeighted(colora_profondita(prof, n), .6, grigio, .5, 0)


def zone_a_fuoco(img8, prof, i, n):
    """Lo scatto i con le sue zone a fuoco piene e contornate, il resto spento."""
    h, w = img8.shape[:2]
    k = max(1, max(h, w) // 1500)
    dentro = (np.abs(cv2.resize(prof, (w // k, h // k), interpolation=cv2.INTER_NEAREST) - i)
              <= .5).astype(np.uint8)
    contorni, _ = cv2.findContours(dentro, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    maschera = cv2.resize(dentro, (w, h), interpolation=cv2.INTER_NEAREST)
    out = np.where(maschera[..., None] > 0, img8, img8 // 4)
    colore = colora_profondita(np.full((1, 1), i, np.float32), n)[0, 0].tolist()
    cv2.drawContours(out, [c * k for c in contorni], -1, colore, 2 * k)
    return out, float(dentro.mean())
