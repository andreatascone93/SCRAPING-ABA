"""Girato finto per provare «Mani e voce»: una registrazione della voce e i video di un foglio che si riempie.

    python tests/mani_di_prova.py <cartella> [--voce] [--piccolo]

Scrive:
- `voce.wav` (+ `voce.parole.json`): le tre battute brevi, con una falsa partenza e una battuta detta due volte;
- `mani-1.mp4`, `mani-2.mp4`, `mani-3.mp4`: tre video senza audio, uno per scena, di un foglio ripreso dall'alto su
  cui compaiono dei tratti neri, con una «mano» (una macchia grigia) che li segue. Durano 6, 10 e 4 secondi: più
  della voce i primi due (vanno accelerati), meno il terzo (resta fermo sull'ultima immagine);
- `mani-con-voce.mp4` (+ `.parole.json`): un video solo in cui si parla mentre si scrive, con lunghe pause tra una
  battuta e l'altra in cui la mano continua a scrivere.

Di serie la «voce» è un tono per ogni parola; con `--voce` parla una voce sintetica vera (`say` o `espeak-ng`).
Non è una prova automatica (il nome non comincia per `test`).
"""
from __future__ import annotations

import array
import json
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_di_prova as cp  # noqa: E402

B = cp.BATTUTE_BREVI
VOCE = [("p", .5), ("d", B[0]), ("p", 1.1), ("d", "Rinforzo vuol dire che il comp"), ("p", .9), ("d", B[1]), ("p", .8),
        ("d", B[1]), ("p", 1.0), ("d", B[2]), ("p", .6)]
CON_VOCE = [("p", 1.5), ("d", B[0]), ("p", 4.0), ("d", B[1]), ("p", 9.0), ("d", B[2]), ("p", 1.0)]
MANI = {"mani-1": 6.0, "mani-2": 10.0, "mani-3": 4.0}


def _audio(copione, tmp: Path, nome: str, voce: bool) -> tuple[Path, list[dict], float]:
    audio, parole, t = array.array("h"), [], 0.0
    for k, (tipo, cosa) in enumerate(copione):
        if tipo == "p":
            audio.extend([0] * int(cosa * 48000))
            t += cosa
            continue
        pp = cosa.split()
        if voce:
            w = tmp / f"{nome}-{k}.wav"
            d = cp._voce(cosa, w)
            with wave.open(str(w)) as letto:
                audio.frombytes(letto.readframes(letto.getnframes()))
            tot, c = sum(len(x) + 1 for x in pp), 0
            for x in pp:
                parole.append({"w": x, "t0": round(t + d * c / tot, 3), "t1": round(t + d * (c + len(x)) / tot, 3)})
                c += len(x) + 1
        else:
            campioni, tempi = cp._toni(pp)
            audio.extend(campioni)
            d = len(campioni) / 48000
            parole += [{"w": x, "t0": round(t + a, 3), "t1": round(t + b, 3)} for x, (a, b) in zip(pp, tempi)]
        t += d
    wav = tmp / f"{nome}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes(audio.tobytes())
    return wav, parole, t


def _foglio(durata: float, larg: int, alt: int, seme: int) -> str:
    """Il filtro che disegna il foglio: righe nere che compaiono una dopo l'altra per tutta la durata (l'ultima a nove
    decimi), e una macchia grigia che scende con loro. In fondo a destra un quadrato che c'è solo a disegno finito."""
    u, righe = alt / 1920, 6
    pezzi = [f"color=c=0xf6f1e7:s={larg}x{alt}:r=30:d={durata:.3f}", "noise=alls=2:allf=t"]
    for k in range(righe):
        t = durata * .9 * (k + 1) / righe
        y = round((420 + 150 * k + 40 * seme) * u)
        pezzi.append(f"drawbox=x={round(160 * u)}:y={y}:w={round((420 + 60 * ((k + seme) % 4)) * u)}:h={max(2, round(14 * u))}:"
                     f"color=0x17151c:t=fill:enable='gte(t,{t:.3f})'")
    pezzi.append(f"drawbox=x={round(820 * u)}:y={round(1500 * u)}:w={round(120 * u)}:h={round(120 * u)}:color=0x17151c:t=fill:"
                 f"enable='gte(t,{durata * .9:.3f})'")
    # la mano: scende lungo il foglio e alla fine esce
    pezzi.append(f"drawbox=x={round(620 * u)}:y='{round(380 * u)}+{round(900 * u)}*t/{durata:.3f}':w={round(360 * u)}:h={round(420 * u)}:"
                 f"color=0x958e82:t=fill:enable='lt(t,{durata * .93:.3f})'")
    return ",".join(pezzi) + ",format=yuv420p"


def crea(cartella, voce: bool = False, piccolo: bool = False) -> dict:
    """Scrive i file nella cartella e rende {voce, mani: [...], con_voce}."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    tmp = cartella / "_pezzi"
    tmp.mkdir(exist_ok=True)
    f = cp.ffmpeg()
    larg, alt = (270, 480) if piccolo else (1080, 1920)
    wav, parole, _ = _audio(VOCE, tmp, "voce", voce)
    registrazione = cartella / "voce.wav"
    registrazione.write_bytes(wav.read_bytes())
    registrazione.with_suffix(".parole.json").write_text(json.dumps(parole, ensure_ascii=False), encoding="utf-8")
    mani = []
    for k, (nome, durata) in enumerate(MANI.items()):
        uscita = cartella / f"{nome}.mp4"
        subprocess.run([f, "-y", "-loglevel", "error", "-f", "lavfi", "-i", _foglio(durata, larg, alt, k), "-t", f"{durata:.3f}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-an", str(uscita)], check=True)
        mani.append(uscita)
    wav, parole, t = _audio(CON_VOCE, tmp, "con-voce", voce)
    con_voce = cartella / "mani-con-voce.mp4"
    subprocess.run([f, "-y", "-loglevel", "error", "-f", "lavfi", "-i", _foglio(t, larg, alt, 1), "-i", str(wav), "-t", f"{t:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-b:a", "128k", str(con_voce)], check=True)
    con_voce.with_suffix(".parole.json").write_text(json.dumps(parole, ensure_ascii=False), encoding="utf-8")
    return {"voce": registrazione, "mani": mani, "con_voce": con_voce}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    fatto = crea(args[0], voce="--voce" in sys.argv, piccolo="--piccolo" in sys.argv)
    print(json.dumps({k: (str(v) if isinstance(v, Path) else [str(x) for x in v]) for k, v in fatto.items()}, indent=1))
