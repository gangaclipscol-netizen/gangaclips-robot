"""Campaña de Carlos Esparraga (Whop / Content Rewards): convierte las IDEAS que comparte el equipo de la campaña
(vídeo de Drive + minutos + gancho sugerido) en reels editados y los manda a Telegram listos para subir A MANO.

Reglas de la campaña (no tocar sin revisarlas): estilo HABLANDO, minimalista; Carlos en pantalla la mayor parte del
tiempo; público de ESPAÑA (gancho y descripción en español de España, #España 🇪🇸 + ciudad); en IG etiquetar
@Carlos_espaarraga4 y en TikTok/YouTube "👉 Sigueme en instagram: @Carlos_espaarraga4". Nada de bots: el robot
solo EDITA, Nicolás publica.

Uso:  python esparraga.py --ideas ideas.json --estado hechas.json [--n 1] [--id piso-07]
Fuentes: ESPARRAGA_FUENTES = carpeta con Poppins-Bold.ttf y Poppins-ExtraBold.ttf (de las que pide la campaña).
"""
import argparse, json, os, re, subprocess, sys, tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import clips as C  # ia(), TG, BOT, W, H

FUENTES = Path(os.environ.get("ESPARRAGA_FUENTES", AQUI / "fuentes"))
F_BOLD, F_XBOLD = str(FUENTES / "Poppins-Bold.ttf"), str(FUENTES / "Poppins-ExtraBold.ttf")
W, H = C.W, C.H
CUENTA = "@Carlos_espaarraga4"
VOCABULARIO = ("Carlos Esparraga, Ana, Darío, Dubái, Burj Khalifa, Dubai Marina, Downtown, Palm Jumeirah, Antequera, Málaga, "
               "Barcelona, Madrid, SMMA, IA, Lamborghini, Porsche, BMW M3, Ferrari, Rolex, Patek Philippe, Audemars Piguet, "
               "Mercedes G63, Rolls-Royce, real estate, cash, bitcoin, millonario, piso, apartamento, rusa, tío, tía.")


def bajar_drive(archivo, dst):
    """Descarga un archivo público de Google Drive (sin la página de 'no se pudo analizar si tiene virus')."""
    import requests
    url = f"https://drive.usercontent.google.com/download?id={archivo}&export=download&confirm=t"
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        if "text/html" in r.headers.get("Content-Type", ""): raise RuntimeError("Drive no dejó bajar el archivo (¿privado?)")
        with open(dst, "wb") as f:
            for b in r.iter_content(1 << 20): f.write(b)
    return dst


ALMACEN = os.environ.get("ESPARRAGA_REPO")  # repo privado: su release "esparraga" guarda una copia de todo lo del Drive


def _gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def en_almacen():
    """Nombres de los archivos que ya están guardados."""
    if not ALMACEN: return set()
    r = _gh("release", "view", "esparraga", "-R", ALMACEN, "--json", "assets", "-q", ".assets[].name")
    return set(r.stdout.split())


def obtener(archivo, dst, video=True):
    """El archivo de Drive, desde NUESTRA copia si ya está (sin límite de descargas). Si no, lo baja de Drive una vez,
    lo guarda (los vídeos en 1080p, que pesan ~10 veces menos que el bruto de cámara) y lo devuelve."""
    dst = Path(dst); nombre = archivo + dst.suffix
    if ALMACEN and _gh("release", "download", "esparraga", "-R", ALMACEN, "-p", nombre, "-D", str(dst.parent), "--clobber").returncode == 0:
        (dst.parent / nombre).rename(dst) if (dst.parent / nombre) != dst else None
        return dst
    crudo = dst.with_name("crudo-" + dst.name)
    bajar_drive(archivo, crudo)
    if video:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(crudo), "-vf", "scale='if(gt(ih,iw),min(iw,1080),-2)':'if(gt(ih,iw),-2,min(ih,1080))'",
                        "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(dst)], check=True)
        crudo.unlink()
    else:
        crudo.rename(dst)
    if ALMACEN:
        copia = dst.with_name(nombre)
        if copia != dst: import shutil; shutil.copy(dst, copia)
        r = _gh("release", "upload", "esparraga", str(copia), "-R", ALMACEN, "--clobber")
        print("  guardado en el almacén" if r.returncode == 0 else f"  x no se pudo guardar: {r.stderr[:120]}", flush=True)
        if copia != dst: copia.unlink()
    return dst


def espejo(ideas):
    """Copia al almacén TODO lo que usa el robot (vídeos de las ideas y la música). Lo que Drive no deje bajar hoy
    (cupo agotado) se reintenta en la próxima pasada."""
    ya = en_almacen(); nuevos = fallos = 0
    pendientes = [(i["archivo"], ".mp4", True) for i in {x["archivo"]: x for x in ideas}.values() if i["archivo"] + ".mp4" not in ya]
    for animo in ANIMOS:
        try:
            sub = next(i for n, i, c in drive_lista(MUSICA) if c and n.upper() == ANIMOS[animo].upper())
            pendientes += [(i, Path(n).suffix.lower(), False) for n, i, c in drive_lista(sub)
                           if not c and re.search(r"\.(mp3|m4a|mp4|wav)$", n, re.I) and i + Path(n).suffix.lower() not in ya]
        except Exception as e:
            print("  x carpeta de música", animo, e, flush=True)
    print(f"espejo: {len(ya)} ya guardados, {len(pendientes)} por guardar", flush=True)
    with tempfile.TemporaryDirectory() as d:
        for archivo, ext, video in pendientes:
            try:
                f = obtener(archivo, Path(d) / f"x{ext}", video); f.unlink(); nuevos += 1
            except Exception as e:
                fallos += 1; print("  x", archivo, str(e)[:100], flush=True)
    print(f"espejo: {nuevos} nuevos, {fallos} para reintentar", flush=True)


MUSICA = os.environ.get("ESPARRAGA_MUSICA", "1DL389BIrse_qBL_CAJiMIbh5Lb6QQm2V")  # Drive "MÚSICA VIRAL" de la campaña
ANIMOS = {"casual": "CASUAL", "top": "MÚSICA QUE EXPLOTA TOP", "suspense": "SUSPENSE/INMERSIÓN", "emocional": "TRISTE/EMOCIONAL",
          "epica": "ÉPICA"}  # "FUNK (MUY QUEMADA)" no se usa


def drive_lista(carpeta):
    """[(nombre, id, es_carpeta)] de una carpeta pública de Drive."""
    import html, urllib.request
    t = urllib.request.urlopen(f"https://drive.google.com/embeddedfolderview?id={carpeta}", timeout=60).read().decode()
    out = []
    for u, n in re.findall(r'<a href="([^"]+)"[^>]*>.*?flip-entry-title">(.*?)</div>', t, re.S):
        m = re.search(r"/(folders|d)/([\w-]+)", u)
        if m: out.append((html.unescape(n).strip(), m.group(2), m.group(1) == "folders"))
    return out


def cancion(animo, d):
    """Baja una canción al azar de la carpeta de ese ánimo (solo instrumentales: sin 'lyrics' ni 'sub.')."""
    import random
    try:
        sub = next(i for n, i, c in drive_lista(MUSICA) if c and n.upper() == ANIMOS.get(animo, "CASUAL").upper())
        temas = [(n, i) for n, i, c in drive_lista(sub) if not c and re.search(r"\.(mp3|m4a|mp4|wav)$", n, re.I)
                 and not re.search(r"lyric|letra|sub\.", n, re.I)]
        random.shuffle(temas)
        for n, i in temas[:10]:  # las más usadas a veces tienen el cupo de descargas de Drive agotado: probar otra
            try:
                f = obtener(i, Path(d) / ("musica" + Path(n).suffix.lower()), video=False)
                print(f"  música ({animo}): {n}", flush=True); return f
            except Exception as e:
                print(f"  ({n}: {e})", flush=True)
        raise RuntimeError("ninguna canción se pudo bajar")
    except Exception as e:
        print("  sin música:", e, flush=True); return None


def duracion(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                capture_output=True, text=True).stdout.strip() or 0)


def tamano(f):
    """(ancho, alto) como se VE (los vídeos de móvil vienen girados con metadatos)."""
    r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height:stream_side_data=rotation:stream_tags=rotate", "-of", "json", str(f)],
                                  capture_output=True, text=True).stdout)["streams"][0]
    rot = abs(int(float((r.get("tags") or {}).get("rotate") or next((s.get("rotation") for s in r.get("side_data_list", []) if "rotation" in s), 0) or 0)))
    return (r["height"], r["width"]) if rot in (90, 270) else (r["width"], r["height"])


def palabras(video, d, trozo=600):
    """Palabras con tiempos (Whisper large-v3 de Groq) de TODO el vídeo, en trozos de 10 min."""
    import requests
    k = os.environ.get("GROQ_API_KEY"); total = duracion(video); out = []
    for ini in range(0, int(total) + 1, trozo):
        mp3 = Path(d) / f"a{ini}.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(ini), "-t", str(trozo), "-i", str(video), "-vn", "-ac", "1",
                        "-ar", "16000", "-b:a", "32k", str(mp3)], check=True)
        if mp3.stat().st_size < 2000: continue
        for intento in range(3):
            try:
                with open(mp3, "rb") as a:
                    r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions", headers={"Authorization": "Bearer " + k},
                                      files={"file": ("a.mp3", a, "audio/mpeg")},
                                      data={"model": "whisper-large-v3", "language": "es", "response_format": "verbose_json",
                                            "prompt": VOCABULARIO, "timestamp_granularities[]": "word"}, timeout=300).json()
                out += [(w["word"].strip(), float(w["start"]) + ini, float(w["end"]) + ini) for w in r.get("words", []) if w.get("word", "").strip()]
                break
            except Exception as e:
                print("  Groq ocupado:", e, flush=True); import time; time.sleep(30)
    return out


def transcripcion(archivo, video, d):
    """Palabras con tiempos del vídeo, desde el almacén si ya se transcribió antes (más rápido y sin gastar Groq)."""
    j = Path(d) / f"{archivo}.pals.json"
    if ALMACEN and _gh("release", "download", "esparraga", "-R", ALMACEN, "-p", j.name, "-D", str(d), "--clobber").returncode == 0:
        print("  transcripción: del almacén", flush=True)
        return [tuple(x) for x in json.loads(j.read_text(encoding="utf-8"))]
    pals = palabras(video, d)
    if ALMACEN and pals:
        j.write_text(json.dumps(pals, ensure_ascii=False), encoding="utf-8")
        _gh("release", "upload", "esparraga", str(j), "-R", ALMACEN, "--clobber")
    return pals


def texto_con_tiempos(pals):
    """Transcripción en líneas '[m:ss] texto' (cada ~10 palabras o en cada pausa) para que la IA elija los cortes."""
    lineas, g = [], []
    for i, p in enumerate(pals):
        g.append(p)
        pausa = i + 1 < len(pals) and pals[i + 1][1] - p[2] > 0.7
        if len(g) >= 10 or pausa or re.search(r"[.?!]$", p[0]):
            lineas.append(f"[{int(g[0][1] // 60)}:{g[0][1] % 60:04.1f}] " + " ".join(w for w, _, _ in g)); g = []
    if g: lineas.append(f"[{int(g[0][1] // 60)}:{g[0][1] % 60:04.1f}] " + " ".join(w for w, _, _ in g))
    return "\n".join(lineas)


def plan(idea, pals, total):
    p = ("Eres editor de reels de la campaña de CARLOS ESPARRAGA (empresario español de 22 años que vive en Dubái, "
         "mentor de SMMA con IA). El equipo de la campaña dejó esta IDEA para un clip (los minutos son del vídeo):\n"
         f"«{idea}»\n\nDuración del vídeo: {total:.0f} s. Transcripción con tiempos:\n{texto_con_tiempos(pals) or '(sin voz: es lifestyle)'}\n\n"
         "Haz el MEJOR reel posible con esa idea:\n"
         "- Respeta los minutos de la idea (pueden ser aproximados). Si junta partes, usa varios tramos.\n"
         "- 15 a 60 s en total. Quita silencios, relleno y lo que no aporta. Que empiece con algo que enganche y "
         "termine justo en el remate (la risa, la frase fuerte). PROHIBIDO cortar cuando aún va a seguir hablando: "
         "el último tramo acaba cuando TERMINA la idea completa (la frase final y la reacción), nunca a mitad de una "
         "explicación; si la idea es larga, mejor 60 s completos que 30 s inconclusos.\n"
         "- 'gancho': el texto de arriba en pantalla, 4 a 12 palabras, en ESPAÑOL DE ESPAÑA (tío, flipar, pasta, "
         "mola, piso, coche…), estilo POV o frase curiosa, como sugiere la idea. Sin groserías, sin emojis, nada "
         "ofensivo ni polémica forzada; Carlos siempre queda como alguien exitoso y con buena imagen.\n"
         "- 'descripcion': 1 o 2 frases en español de España para el post, que inviten a comentar; menciona España o "
         "una ciudad española si encaja. Sin hashtags.\n"
         "- 'ciudad': una ciudad de España para el hashtag (Madrid, Barcelona, Valencia, Sevilla, Málaga).\n"
         "- 'puntaje': 1-10, qué tan viral queda.\n"
         "- 'musica': el ánimo de la música de fondo: casual, top (la que explota), suspense, emocional o epica.\n"
         "- 'impactante': true si el gancho es fuerte/impactante (dinero loco, algo que deja con la boca abierta, "
         "una frase brutal); entonces se le pone 💀 al final. false si es normal.\n"
         'Responde SOLO un JSON: {"tramos": [[inicio_s, fin_s], ...], "gancho": "...", "descripcion": "...", '
         '"ciudad": "...", "puntaje": n, "musica": "...", "impactante": true|false}')
    r = json.loads(re.search(r"\{.*\}", C.ia(p), re.S).group(0))
    tramos = []
    for a, b in r.get("tramos") or []:
        a, b = max(0.0, float(a)), min(total, float(b))
        dentro = [w for w in pals if w[1] >= a - 0.5 and w[2] <= b + 0.5]  # cortar en límites de palabras
        if dentro:
            a = max(0.0, dentro[0][1] - 0.15)
            # no dejarlo inconcluso: seguir hasta que acabe la frase (punto final o una pausa clara), máx. 15 s más
            k = pals.index(dentro[-1])
            while (k + 1 < len(pals) and not re.search(r"[.?!…]$", pals[k][0]) and pals[k + 1][1] - pals[k][2] < 1.0
                   and pals[k + 1][2] - dentro[-1][2] <= 15): k += 1
            b = min(total, pals[k][2] + 0.5)
        if b - a >= 1: tramos.append((a, b))
    if not tramos: raise RuntimeError("la IA no dio tramos")
    while pals and sum(b - a for a, b in tramos) < 15:
        a, b = tramos[-1]
        sig = [w for w in pals if w[1] > b]
        if not sig:
            ant = [w for w in pals if w[2] < tramos[0][0]]
            if not ant: break
            tramos[0] = (max(0.0, ant[-1][1] - 0.15), tramos[0][1]); continue
        k = pals.index(sig[0])  # la frase siguiente completa
        while k + 1 < len(pals) and not re.search(r"[.?!…]$", pals[k][0]) and pals[k + 1][1] - pals[k][2] < 1.0: k += 1
        tramos[-1] = (a, min(total, pals[k][2] + 0.5))
    print(f"  duración: {sum(b - a for a, b in tramos):.1f} s", flush=True)
    # el 💀 lo pone la placa (la fuente no trae emojis): si la IA lo escribió en el texto, se quita y se marca
    g = r.get("gancho") or ""
    if "💀" in g: r["impactante"] = True
    r["gancho"] = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", g).strip()
    r["tramos"] = tramos
    return r


def placa(gancho, dst, vertical, y_video, calavera=False):
    """Texto de arriba (Poppins ExtraBold, blanco): en vídeo horizontal va sobre el negro; en vertical, en una franja negra."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    tam = 64
    while True:
        f = ImageFont.truetype(F_XBOLD, tam); ls, l = [], ""
        for w in gancho.split():
            if d.textlength((l + " " + w).strip(), font=f) <= W - 140: l = (l + " " + w).strip()
            else: ls.append(l); l = w
        ls.append(l)
        if len(ls) <= 3 or tam <= 44: break
        tam -= 4
    alto = len(ls) * int(tam * 1.25)
    y = (y_video - alto) // 2 if not vertical else 230
    if vertical: d.rounded_rectangle((50, y - 28, W - 50, y + alto + 22), 26, fill=(0, 0, 0, 215))
    for i, l in enumerate(ls):
        x = (W - d.textlength(l, font=f) - (tam + 12 if calavera and i == len(ls) - 1 else 0)) / 2
        d.text((x, y), l, font=f, fill="white")
        if calavera and i == len(ls) - 1:  # 💀 al final del título (dibujo de Twemoji: la fuente no trae emojis)
            em = _calavera(tam)
            if em: im.alpha_composite(em, (int(x + d.textlength(l, font=f) + 12), int(y + tam * 0.18)))
        y += int(tam * 1.25)
    im.save(dst)


def _calavera(tam):
    try:
        import io, urllib.request
        from PIL import Image
        b = urllib.request.urlopen("https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/72x72/1f480.png", timeout=30).read()
        return Image.open(io.BytesIO(b)).convert("RGBA").resize((tam, tam))
    except Exception as e:
        print("  sin 💀:", e, flush=True); return None


def corregir(pals):
    """Subtítulos sin faltas: la IA corrige nombres propios, marcas, lugares y tildes ('burkhalifa' → 'Burj Khalifa').
    Solo cambia la escritura de cada palabra; los tiempos se quedan igual."""
    if not pals: return pals
    lista = "\n".join(f"{i}: {w}" for i, (w, _, _) in enumerate(pals))
    try:
        r = json.loads(re.search(r"\{.*\}", C.ia(
            "Estas son las palabras (numeradas) de los subtítulos de un vídeo de Carlos Esparraga, empresario español que "
            f"vive en Dubái. Vocabulario que suele salir: {VOCABULARIO}\n\n{lista}\n\n"
            "Corrige SOLO las palabras mal escritas: nombres propios, marcas, lugares (Burj Khalifa, Dubái…), palabras "
            "pegadas o partidas, tildes y mayúsculas de nombres. No cambies lo que dijo ni el orden, no quites groserías, "
            "no traduzcas. Si una palabra junta dos (ej. 'burkhalifa'), devuélvela como 'Burj Khalifa'. "
            'Responde SOLO un JSON {"número": "palabra corregida"} con las que cambian ({} si ninguna).'), re.S).group(0))
        out = list(pals)
        for k, v in r.items():
            i = int(k)
            if 0 <= i < len(out) and str(v).strip(): out[i] = (str(v).strip(), out[i][1], out[i][2])
        print(f"  ortografía: {len(r)} correcciones {dict(list(r.items())[:8])}", flush=True)
        return out
    except Exception as e:
        print("  x revisión de ortografía:", e, flush=True); return pals


def subtitulos(pals, dst, margen):
    """Subtítulos limpios: Poppins Bold blanco, 3 palabras, la que suena en amarillo."""
    cab = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
           "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
           f"Style: S,Poppins,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,7,3,2,50,50,{margen},1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    t = lambda s: f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"
    grupos, g = [], []
    for p in pals:
        g.append(p)
        # máx. 3 palabras y ~16 letras por pantalla: con letra grande cabe en UNA línea
        if len(g) == 3 or len(" ".join(x[0] for x in g)) >= 14 or re.search(r"[.,!?;:]$", p[0]): grupos.append(g); g = []
    if g: grupos.append(g)
    ev = []
    for gi, g in enumerate(grupos):
        fin_g = grupos[gi + 1][0][1] if gi + 1 < len(grupos) else g[-1][2] + 0.4
        for i, (w, a, b) in enumerate(g):
            fin = g[i + 1][1] if i + 1 < len(g) else min(fin_g, b + 0.6)
            txt = " ".join(("{\\c&H00D7FF&}" + x[0] + "{\\c&HFFFFFF&}") if j == i else x[0] for j, x in enumerate(g))
            ev.append(f"Dialogue: 0,{t(a)},{t(max(fin, a + 0.05))},S,,0,0,0,,{txt}")
    Path(dst).write_text(cab + "\n".join(ev) + "\n", encoding="utf-8")


def editar(video, plan_, pals, d, dst):
    d = Path(d); piezas, subs, t0 = [], [], 0.0
    for k, (a, b) in enumerate(plan_["tramos"]):
        p = d / f"t{k}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.2f}", "-i", str(video), "-t", f"{b - a:.2f}", "-r", "30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(p)], check=True)
        piezas.append(p)
        subs += [(w, x - a + t0, y - a + t0) for w, x, y in pals if x >= a and y <= b + 0.05]
        t0 += duracion(p)
    (d / "lista.txt").write_text("".join(f"file '{p.name}'\n" for p in piezas))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-c", "copy", "junto.mp4"], cwd=d, check=True)
    w, h = tamano(d / "junto.mp4")
    vertical = h > w
    if vertical:  # móvil: a pantalla completa
        fc = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[x]"; yv, margen = 0, 470
    else:  # cámara horizontal: recorte 4:3 al centro (Carlos más grande), sobre negro
        hv = round(W * 3 / 4); yv = (H - hv) // 2 - 60
        fc = (f"[0:v]crop='min(iw,ih*4/3)':ih,scale={W}:{hv},setsar=1[m];color=black:s={W}x{H}:r=30[bg];"
              f"[bg][m]overlay=0:{yv}:shortest=1[x]"); margen = H - (yv + hv) - 190
    placa(plan_["gancho"], d / "placa.png", vertical, yv, bool(plan_.get("impactante")))
    subtitulos(corregir(subs), d / "subs.ass", margen)
    fc += f";[x][1:v]overlay=0:0,subtitles=subs.ass:fontsdir={FUENTES.as_posix()},format=yuv420p[v]"
    # música de la campaña bajita debajo de la voz (si no hay voz, más alta), con entrada y salida suaves
    tiene_voz = bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0",
                                     "junto.mp4"], capture_output=True, text=True, cwd=d).stdout.strip())
    mus = cancion(plan_.get("musica") or "casual", d)
    entradas = ["-i", "junto.mp4", "-i", "placa.png"] + (["-stream_loop", "-1", "-i", mus.name] if mus else [])
    if mus:
        m = (f"[2:a]volume={0.11 if tiene_voz else 0.6},afade=t=in:d=0.8,afade=t=out:st={max(0, t0 - 1.5):.2f}:d=1.5,"
             f"atrim=0:{t0:.2f},aformat=sample_rates=48000:channel_layouts=stereo[mus]")
        fc += (f";{m};[0:a]aformat=sample_rates=48000:channel_layouts=stereo[voz];[voz][mus]amix=inputs=2:duration=first:normalize=0,"
               f"loudnorm=I=-14:TP=-1.5[a]" if tiene_voz else f";{m};[mus]loudnorm=I=-14:TP=-1.5[a]")
        audio = ["-map", "[a]"]
    else:
        audio = ["-map", "0:a?", "-af", "loudnorm=I=-14:TP=-1.5"]
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + entradas + ["-filter_complex", fc, "-map", "[v]"] + audio +
                   ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-c:a", "aac", "-b:a", "192k", "-t", f"{t0:.2f}",
                    "-movflags", "+faststart", str(dst)], cwd=d, check=True)
    return dst


def entregar(f, idea, r):
    ciudad = re.sub(r"\W", "", r.get("ciudad") or "Madrid") or "Madrid"
    tags = f"#España 🇪🇸 #{ciudad} #emprendimiento #dubai"
    # regla de la campaña: la PRIMERA línea de la descripción es la mención a Carlos (y en IG además se le etiqueta)
    ig = f"Cuenta principal: {CUENTA}\n\n{r['descripcion']}\n\n{tags}"
    otras = f"Sigueme en Instagram: {CUENTA}\n\n{r['descripcion']}\n\n{tags}"
    otras = f"{r['descripcion']}\n\n👉 Sigueme en instagram: {CUENTA}\n\n{tags}"
    C.TG.enviar(f, f"🥦 CARLOS ESPARRAGA · idea «{idea['id']}» · puntaje {r.get('puntaje', '?')}/10\n\n"
                   f"Súbelo A MANO en IG, TikTok y YouTube (cuentas de Carlos) a las 8:00 a.m. o 2:00 p.m. de Colombia "
                   f"(14:00 / 20:00 España).\n📍 Ubicación: {ciudad}, España · 🎵 si le pones música, que sea tendencia en España.\n"
                   "Abajo van los dos textos para copiar: 1️⃣ Instagram (además ETIQUETA a Carlos en el post)  2️⃣ TikTok y YouTube", bot=C.BOT)
    C.TG.copiable(ig, bot=C.BOT)
    C.TG.copiable(otras, bot=C.BOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ideas", required=True); ap.add_argument("--estado", required=True)
    ap.add_argument("--n", type=int, default=1); ap.add_argument("--id")
    ap.add_argument("--espejo", action="store_true", help="solo copiar al almacén lo del Drive")
    a = ap.parse_args()
    ideas = json.loads(Path(a.ideas).read_text(encoding="utf-8"))
    if a.espejo: return espejo(ideas)
    est = Path(a.estado); hechas = json.loads(est.read_text(encoding="utf-8")) if est.exists() else []
    cola = [i for i in ideas if i["id"] == a.id] if a.id else [i for i in ideas if i["id"] not in hechas]
    if not cola:
        C.TG.texto("🥦 Carlos Esparraga: ya se usaron TODAS las ideas. Pásame las nuevas que comparta el equipo.", bot=C.BOT); return
    listos, bajados, sin_drive = 0, {}, []
    with tempfile.TemporaryDirectory() as d:
        for idea in cola:
            if listos >= a.n: break
            print(f"idea {idea['id']}: {idea['idea'][:80]}", flush=True)
            try:
                v = bajados.get(idea["archivo"])
                if not v:
                    v = bajados[idea["archivo"]] = obtener(idea["archivo"], Path(d) / f"v-{idea['archivo']}.mp4")
                pals = bajados.get(idea["archivo"] + ":pals") or transcripcion(idea["archivo"], v, d)
                bajados[idea["archivo"] + ":pals"] = pals
                r = plan(idea["idea"], pals, duracion(v))
                print(f"  tramos {r['tramos']} · gancho «{r['gancho']}» · {r.get('puntaje')}/10", flush=True)
                t = Path(d) / idea["id"]; t.mkdir()
                f = editar(v, r, pals, t, t / f"carlos-{idea['id']}.mp4")
                entregar(f, idea, r); listos += 1
                print("  ✓ entregado", flush=True)
            except Exception as e:
                print("  x", idea["id"], e, flush=True)
                if "Drive no dejó" in str(e):  # cupo de descargas de Drive agotado: se reintenta otro día
                    sin_drive.append(idea["id"]); continue
                C.avisar("esparraga", f"🥦 Carlos Esparraga: no pude hacer la idea «{idea['id']}» ({str(e)[:150]}). Sigo con la siguiente.")
            if idea["id"] not in hechas: hechas.append(idea["id"])
    est.write_text(json.dumps(hechas, indent=1, ensure_ascii=False), encoding="utf-8")
    if listos < a.n and sin_drive:  # nunca quedarse callado: avisar por qué no llegó el clip
        C.TG.texto(f"🥦 Carlos Esparraga: hoy no pude hacer {a.n - listos} clip(s). Google Drive tiene agotado el límite de "
                   f"descargas de esos vídeos ({', '.join(sin_drive[:5])}) porque los bajan muchos clippers. Quedan en la "
                   "cola y el bot los reintenta solo cada madrugada.", bot=C.BOT)


if __name__ == "__main__":
    main()
