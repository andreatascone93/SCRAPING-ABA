"""Girato finto per provare «Con te presente»: clip con la voce, le ripetizioni e gli errori che fa chi si riprende.

Fa due clip, una in verticale come dal telefono (fotogrammi coricati e l'indicazione di girarli) e una in orizzontale
a 25 fotogrammi al secondo, con una falsa partenza, un'esitazione, una battuta detta due volte e una detta con altre
parole. Accanto a ogni clip scrive `<nome>.parole.json`: le parole con i loro tempi, cioè quello che il
riconoscimento della voce dovrebbe ritrovare (ed è quello che legge l'ascolto simulato delle prove automatiche).

    python tests/clip_di_prova.py <cartella> [--voce] [--breve] [--volto immagine]

Di serie la «voce» è un tono per ogni parola: basta ffmpeg, e le prove automatiche ci mettono poco. Con `--voce`
parla una voce sintetica vera (`say` sul Mac, `espeak-ng` altrove): serve per provare il riconoscimento vero.
Non è una prova automatica (il nome non comincia per `test`).
"""
from __future__ import annotations

import array
import json
import math
import shutil
import struct
import subprocess
import sys
import wave
import zlib
from pathlib import Path

BATTUTE = [
    "Il rinforzo negativo non è una punizione.",
    "È uno degli equivoci più diffusi quando si parla di comportamento.",
    "Rinforzo vuol dire che il comportamento aumenta.",
    "Punizione vuol dire che il comportamento diminuisce.",
    "Positivo e negativo indicano soltanto se uno stimolo viene aggiunto oppure tolto.",
    "Nel rinforzo negativo uno stimolo viene tolto, e il comportamento aumenta.",
    "Un esempio: in auto suona il segnale acustico, si allaccia la cintura e il segnale smette.",
    "La prossima volta la cintura si allaccia prima: il comportamento è stato rinforzato.",
    "Negativo, quindi, non significa cattivo: significa tolto.",
]
B = BATTUTE
BOCCA = .487                 # a che altezza del fotogramma sta la bocca della figura (0 = in cima, 1 = in fondo)
PARAFRASI = "Un esempio: in macchina parte il segnale acustico, si mette la cintura e il segnale smette."
# ("d", testo) = detto, ("p", secondi) = pausa
GIRATO = {
    "clip-A": {"verticale": True, "fps": 30,
               "copione": [("p", .8), ("d", B[0]), ("p", .5), ("d", B[1]), ("p", 1.4),
                           ("d", "Rinforzo vuol dire che il comp"), ("p", 1.0), ("d", "ehm"), ("p", .6),
                           ("d", B[2]), ("p", .4), ("d", B[3]), ("p", 2.0), ("d", B[4]), ("p", 1.0)]},
    "clip-B": {"verticale": False, "fps": 25,
               "copione": [("p", .6), ("d", B[5]), ("p", 1.2), ("d", B[5]), ("p", .7), ("d", PARAFRASI),
                           ("p", .5), ("d", B[7]), ("p", 1.5), ("d", B[8]), ("p", .8)]},
}
# Per le prove automatiche: tre battute, pochi secondi (le stesse trappole, in piccolo)
BATTUTE_BREVI = [B[0], B[2], B[8]]
GIRATO_BREVE = {
    "clip-A": {"verticale": True, "fps": 30,
               "copione": [("p", .5), ("d", B[0]), ("p", 1.1), ("d", "Rinforzo vuol dire che il comp"), ("p", .9),
                           ("d", B[2]), ("p", .8), ("d", B[2]), ("p", .6)]},
    "clip-B": {"verticale": False, "fps": 25,
               "copione": [("p", .4), ("d", "Negativo, quindi, non vuol dire cattivo: significa tolto."), ("p", .5)]},
}


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def _png(larg: int, alt: int, punto) -> bytes:
    """Un PNG a colori pieni, senza librerie: `punto(x, y)` dà (r, g, b)."""
    righe = bytearray()
    for y in range(alt):
        righe.append(0)
        for x in range(larg):
            righe.extend(punto(x, y))

    def pezzo(tipo: bytes, dati: bytes) -> bytes:
        return struct.pack(">I", len(dati)) + tipo + dati + struct.pack(">I", zlib.crc32(tipo + dati) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + pezzo(b"IHDR", struct.pack(">IIBBBBB", larg, alt, 8, 2, 0, 0, 0))
            + pezzo(b"IDAT", zlib.compress(bytes(righe), 6)) + pezzo(b"IEND", b""))


def sagoma(dove: Path, larg: int, alt: int) -> Path:
    """Una figura a mezzo busto su un muro chiaro, al posto di una persona vera, alta quanto il fotogramma. È inquadrata
    come consiglia la guida: il viso a metà dello schermo e l'aria sopra la testa, dove poi vanno titolo e parola chiave."""
    a = 240
    l = max(2, round(a * larg / alt / 2) * 2)

    def punto(x, y):
        u, v = (x - l / 2) / a + .5, y / a
        testa = (u - .5) ** 2 / .085 ** 2 + (v - .44) ** 2 / .105 ** 2 <= 1
        spalle = v > .60 and (u - .5) ** 2 / .30 ** 2 + (v - 1.02) ** 2 / .42 ** 2 <= 1
        collo = abs(u - .5) < .035 and .52 < v < .63
        if testa and ((abs(u - .467) < .009 or abs(u - .533) < .009) and abs(v - .43) < .009):
            return (40, 34, 30)                                    # gli occhi
        if testa and abs(u - .5) < .026 and abs(v - BOCCA) < .005:
            return (120, 60, 55)                                   # la bocca
        if testa or collo:
            return (214, 176, 150)
        if spalle:
            return (96, 110, 150)
        return (206 - int(18 * v), 198 - int(18 * v), 186 - int(18 * v))
    dove.write_bytes(_png(l, a, punto))
    return dove


def _toni(parole: list[str]) -> tuple[array.array, list[tuple[float, float]]]:
    """Una frase come sequenza di toni, uno per parola: i campioni (48 kHz, mono) e i tempi di ogni parola."""
    campioni, tempi, t = array.array("h"), [], 0.0
    for k, p in enumerate(parole):
        d = min(.6, max(.18, .075 * (len(p) + 1)))
        f0 = 150 + 18 * (k % 4)
        n = int(d * 48000)
        for i in range(n):
            x = i / 48000
            inv = min(1.0, i / 600, (n - i) / 900)                 # attacco e rilascio morbidi
            campioni.append(int(9000 * inv * (math.sin(2 * math.pi * f0 * x) + .5 * math.sin(4 * math.pi * f0 * x)
                                              + .25 * math.sin(6 * math.pi * f0 * x))))
        tempi.append((t, t + d))
        campioni.extend([0] * int(.05 * 48000))
        t += d + .05
    return campioni, tempi


def _voce(testo: str, dove: Path) -> float:
    """Una frase detta da una voce sintetica vera, in un WAV; rende quanto dura."""
    f = ffmpeg()
    if sys.platform == "darwin" and shutil.which("say"):
        aiff = dove.with_suffix(".aiff")
        subprocess.run(["say", "-v", "Alice", "-o", str(aiff), testo], check=True)
        subprocess.run([f, "-y", "-loglevel", "error", "-i", str(aiff), "-ar", "48000", "-ac", "1", str(dove)], check=True)
        aiff.unlink()
    elif shutil.which("espeak-ng"):
        grezzo = dove.with_suffix(".grezzo.wav")
        subprocess.run(["espeak-ng", "-v", "it", "-s", "150", "-w", str(grezzo), testo], check=True)
        subprocess.run([f, "-y", "-loglevel", "error", "-i", str(grezzo), "-ar", "48000", "-ac", "1", str(dove)], check=True)
        grezzo.unlink()
    else:
        raise SystemExit("Per la voce vera serve `say` (Mac) oppure `espeak-ng`.")
    with wave.open(str(dove)) as w:
        return w.getnframes() / w.getframerate()


def crea(cartella, voce: bool = False, breve: bool = False, volto=None, piccolo: bool = False) -> list[dict]:
    """Scrive le clip nella cartella e rende [{file, durata, parole}]. `piccolo` = fotogrammi a un quarto (prove rapide)."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    tmp = cartella / "_pezzi"
    tmp.mkdir(exist_ok=True)
    f = ffmpeg()
    fatte = []
    for nome, g in (GIRATO_BREVE if breve else GIRATO).items():
        audio, parole, t = array.array("h"), [], 0.0
        for k, (tipo, cosa) in enumerate(g["copione"]):
            if tipo == "p":
                audio.extend([0] * int(cosa * 48000))
                t += cosa
                continue
            pp = cosa.split()
            if voce:
                w = tmp / f"{nome}-{k}.wav"
                d = _voce(cosa, w)
                with wave.open(str(w)) as letto:
                    audio.frombytes(letto.readframes(letto.getnframes()))
                tot, c = sum(len(x) + 1 for x in pp), 0
                for x in pp:                                       # i tempi delle parole: in proporzione alle lettere
                    parole.append({"w": x, "t0": round(t + d * c / tot, 3), "t1": round(t + d * (c + len(x)) / tot, 3)})
                    c += len(x) + 1
            else:
                campioni, tempi = _toni(pp)
                audio.extend(campioni)
                d = len(campioni) / 48000
                parole += [{"w": x, "t0": round(t + a, 3), "t1": round(t + b, 3)} for x, (a, b) in zip(pp, tempi)]
            t += d
        wav = tmp / f"{nome}.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
            w.writeframes(audio.tobytes())
        # il video: la figura, un po' di rumore perché ogni fotogramma sia diverso, e la bocca che si apre con la voce
        # (una barra scura alta quanto il volume, messa dove la figura ha la bocca)
        larg, alt = (1080, 1920) if g["verticale"] else (1920, 1080)
        if piccolo:
            larg, alt = larg // 4, alt // 4
        figura = Path(volto) if volto else sagoma(tmp / f"sagoma-{nome}.png", larg, alt)
        bocca_l, bocca_a = max(6, round(alt * .052)), max(4, round(alt * .026))
        grafo = (f"[0:v]scale={larg}:{alt}:force_original_aspect_ratio=increase:flags=bicubic,crop={larg}:{alt},noise=alls=3:allf=t[v0];"
                 f"[1:a]showvolume=w=160:h=160:o=v:f=0:t=0:v=0:r={g['fps']}:c=0xFF30245A:b=0:p=0,format=rgba,"
                 f"scale={bocca_l}:{bocca_a}:flags=neighbor[w];"
                 f"[v0][w]overlay=(W-w)/2:H*{BOCCA:.3f}-h:format=auto:shortest=1,format=yuv420p[v]")
        uscita = cartella / f"{nome}.mp4"
        cmd = [f, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(g["fps"]), "-i", str(figura), "-i", str(wav),
               "-filter_complex", grafo, "-map", "[v]", "-map", "1:a", "-t", f"{t:.3f}", "-r", str(g["fps"]),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-b:a", "128k"]
        if g["verticale"]:
            # come il telefono: fotogrammi coricati, e nel file l'indicazione di girarli
            cmd[cmd.index("-filter_complex") + 1] = grafo.replace("format=yuv420p[v]", "transpose=2,format=yuv420p[v]")
            grezzo = tmp / f"{nome}-grezzo.mp4"
            subprocess.run(cmd + [str(grezzo)], check=True)
            subprocess.run([f, "-y", "-loglevel", "error", "-display_rotation:v", "-90", "-i", str(grezzo), "-c", "copy", str(uscita)], check=True)
        else:
            subprocess.run(cmd + [str(uscita)], check=True)
        uscita.with_suffix(".parole.json").write_text(json.dumps(parole, ensure_ascii=False, indent=1), encoding="utf-8")
        fatte.append({"file": str(uscita), "durata": round(t, 3), "parole": len(parole)})
    shutil.rmtree(tmp, ignore_errors=True)
    return fatte


if __name__ == "__main__":
    argomenti = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not argomenti:
        raise SystemExit(__doc__)
    immagine = sys.argv[sys.argv.index("--volto") + 1] if "--volto" in sys.argv else None
    if immagine in argomenti:
        argomenti.remove(immagine)
    print(json.dumps(crea(argomenti[0], voce="--voce" in sys.argv, breve="--breve" in sys.argv, volto=immagine), indent=1))
