"""Gera os episódios em MP3 (flashcards e lei seca) com a voz Cadu (Piper).

uso: python3 build_audio.py <pasta_app_com_json> <modelo.onnx> <pasta_saida> [fc|ls|all] [--only ID]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from normtext import examples, lines, speak, strip_html  # noqa: E402

SR = 22050
PART_CHARS = 34000  # ~35 min por parte


def slug(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ---------- montagem dos roteiros ----------
def flashcard_episodes(cards):
    subs = []
    for c in cards:
        if c[0] not in subs:
            subs.append(c[0])
    eps = []
    for n, sub in enumerate(subs, 1):
        cs = [c for c in cards if c[0] == sub]
        seg = [("t", f"Flashcards. {sub}. {len(cs)} cartões. Depois de cada pergunta há uma pausa para você pensar na resposta."), ("p", 1.5)]
        chapters = []
        for i, c in enumerate(cs, 1):
            chapters.append((len(seg), f"Cartão {i}: {c[1]}"))
            seg += [("t", f"Cartão {i}."), ("p", 0.4), ("t", speak(c[1])), ("p", 4.0), ("t", "Resposta."), ("p", 0.3)]
            for ln in lines(c[2]):
                seg += [("t", ln), ("p", 0.35)]
            if c[3]:
                seg += [("t", "Fundamento: " + speak(c[3])), ("p", 0.3)]
            seg.append(("p", 1.6))
        seg.append(("t", f"Fim dos flashcards de {sub}."))
        eps.append({"id": f"fc-{n:02d}-{slug(sub)}", "kind": "fc", "title": f"Flashcards · {sub}", "album": "Estudo OJ TJSP · Flashcards",
                    "track": n, "seg": seg, "chapters": chapters})
    return eps


def article_script(a, law_changed, law):
    seg = []
    if law_changed:
        seg += [("t", speak(law)), ("p", 0.8)]
    paras = strip_html(a[3])
    rub = a[2]
    first = True
    for cls, t in paras:
        if cls == "rub":
            if first and rub and t == rub:
                continue  # a rubrica inicial é lida antes do artigo
            seg += [("t", speak(t)), ("p", 0.3)]
            continue
        if first and rub:
            seg += [("t", speak(rub)), ("p", 0.3)]
        first = False
        seg += [("t", speak(t, cls)), ("p", 0.35)]
    for e in examples(a[3]):
        seg += [("p", 0.4), ("t", "Exemplo prático."), ("p", 0.3), ("t", speak(e)), ("p", 0.3)]
    seg.append(("p", 1.0))
    return seg


def leiseca_episodes(ls):
    eps = []
    track = 0
    for sec in ls:
        arts = [(law["t"], a) for law in sec["l"] for a in law["a"]]
        # divide em partes por tamanho de texto
        parts, cur, size = [], [], 0
        for law, a in arts:
            ln = len(re.sub(r"<[^>]+>", "", a[3]))
            if cur and size + ln > PART_CHARS:
                parts.append(cur)
                cur, size = [], 0
            cur.append((law, a))
            size += ln
        if cur:
            parts.append(cur)
        # junta uma última parte muito pequena com a anterior
        if len(parts) > 1 and sum(len(re.sub(r"<[^>]+>", "", a[3])) for _, a in parts[-1]) < PART_CHARS * 0.25:
            tail = parts.pop()
            parts[-1] = parts[-1] + tail
        for k, part in enumerate(parts, 1):
            track += 1
            first, last = part[0][1][1], part[-1][1][1]
            label = f"{sec['n']}" + (f" · Parte {k} de {len(parts)}" if len(parts) > 1 else "")
            laws = []
            for law, _ in part:
                short = law.split("(")[0].strip()
                if short not in laws:
                    laws.append(short)
            if len(laws) == 1:
                span = laws[0] + ", " + (f"{first} a {last.replace('Art. ', '')}" if first != last else first)
            else:
                span = "; ".join(laws)
            seg = [("t", f"Lei seca. {sec['n']}." + (f" Parte {k} de {len(parts)}." if len(parts) > 1 else "")), ("p", 1.0)]
            chapters = []
            prev_law = None
            for law, a in part:
                chapters.append((len(seg), f"{a[1]}" + (f" · {a[2]}" if a[2] else "") + f" ({law.split('(')[0].strip()})"))
                seg += article_script(a, law != prev_law, law)
                prev_law = law
            seg.append(("t", f"Fim da {'parte ' + str(k) + ' de ' if len(parts) > 1 else ''}lei seca de {sec['n']}."))
            eps.append({"id": f"ls-{track:02d}-{slug(sec['n'])}" + (f"-p{k}" if len(parts) > 1 else ""), "kind": "ls",
                        "title": f"Lei Seca · {label}", "sub": span,
                        "album": "Estudo OJ TJSP · Lei Seca", "track": track, "seg": seg, "chapters": chapters})
    return eps


# ---------- síntese ----------
VOICE = None


def init(model):
    global VOICE
    from piper import PiperVoice
    VOICE = PiperVoice.load(model)


def synth(ep_and_out):
    ep, outdir = ep_and_out
    import numpy as np
    t0 = time.time()
    chunks, starts, pos = [], {}, 0
    for i, (kind, val) in enumerate(ep["seg"]):
        starts[i] = pos
        if kind == "p":
            n = int(SR * val)
            chunks.append(np.zeros(n, dtype=np.int16))
            pos += n
        elif val.strip():
            for ch in VOICE.synthesize(val):
                arr = np.frombuffer(ch.audio_int16_bytes, dtype=np.int16)
                chunks.append(arr)
                pos += len(arr)
    audio = np.concatenate(chunks)
    dur = len(audio) / SR
    os.makedirs(outdir, exist_ok=True)
    mp3 = os.path.join(outdir, ep["id"] + ".mp3")
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(audio.tobytes())
        meta = os.path.join(td, "meta.txt")
        with open(meta, "w", encoding="utf-8") as f:
            esc = lambda s: re.sub(r"([=;#\\\n])", r"\\\1", s)
            f.write(";FFMETADATA1\n")
            f.write(f"title={esc(ep['title'])}\nalbum={esc(ep['album'])}\nartist=Estudo OJ TJSP\ntrack={ep['track']}\ngenre=Podcast\n")
            ch = ep["chapters"]
            for j, (si, name) in enumerate(ch):
                st = int(starts[si] / SR * 1000)
                en = int((starts[ch[j + 1][0]] / SR * 1000)) if j + 1 < len(ch) else int(dur * 1000)
                f.write(f"\n[CHAPTER]\nTIMEBASE=1/1000\nSTART={st}\nEND={en}\ntitle={esc(name[:120])}\n")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-i", meta, "-map_metadata", "1", "-map_chapters", "1",
                        "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "48k", "-id3v2_version", "3", mp3], check=True)
    return {"id": ep["id"], "kind": ep["kind"], "title": ep["title"], "sub": ep.get("sub", ""), "file": os.path.basename(mp3),
            "dur": round(dur), "size": os.path.getsize(mp3), "secs": round(time.time() - t0)}


def main():
    app, model, out = sys.argv[1:4]
    which = sys.argv[4] if len(sys.argv) > 4 else "all"
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    procs = int(os.environ.get("PROCS", "2"))
    cards = json.load(open(os.path.join(app, "cards.json"), encoding="utf-8"))
    ls = json.load(open(os.path.join(app, "leiseca.json"), encoding="utf-8"))
    eps = []
    if which in ("fc", "all"):
        eps += flashcard_episodes(cards)
    if which in ("ls", "all"):
        eps += leiseca_episodes(ls)
    if only:
        eps = [e for e in eps if e["id"] == only]
    if "--plan" in sys.argv:
        for e in eps:
            chars = sum(len(v) for k, v in e["seg"] if k == "t")
            print(e["id"], e["title"], e.get("sub", ""), chars, f"~{chars / 16.9 / 60:.0f}min")
        return
    idx_path = os.path.join(out, "episodes.json")
    done = json.load(open(idx_path)) if os.path.exists(idx_path) else []
    have = {d["id"] for d in done}
    todo = [(e, out) for e in eps if e["id"] not in have]
    with Pool(procs, initializer=init, initargs=(model,)) as pool:
        for r in pool.imap_unordered(synth, todo):
            done.append(r)
            done.sort(key=lambda d: d["id"])
            json.dump(done, open(idx_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("OK", r["id"], f"{r['dur'] / 60:.1f}min", f"{r['size'] / 1e6:.1f}MB", f"gen {r['secs']}s", flush=True)
    print("FIM", flush=True)


if __name__ == "__main__":
    main()
