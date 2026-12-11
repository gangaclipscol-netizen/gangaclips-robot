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
        largo = duracion(crudo) > 1500
        alto, crf = (720, "26") if largo else (1080, "20")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(crudo), "-vf", f"scale='if(gt(ih,iw),min(iw,{alto}),-2)':'if(gt(ih,iw),-2,min(ih,{alto}))'",
                        "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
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
    pendientes += [(i, ".mp4", True) for i in brolls() if i + ".mp4" not in ya]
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
          "epica": "ÉPICA", "funk": "FUNK (MUY QUEMADA)"}  # funk: solo en los edits con momentos 💀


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
            lineas.append(f"[{g[0][1]:.1f}s] " + " ".join(w for w, _, _ in g)); g = []  # en SEGUNDOS: con m:ss la IA confundía los cortes
    if g: lineas.append(f"[{g[0][1]:.1f}s] " + " ".join(w for w, _, _ in g))
    return "\n".join(lineas)


def plan(idea, pals, total):
    p = ("Eres editor de reels de la campaña de CARLOS ESPARRAGA (empresario español de 22 años que vive en Dubái, "
         "mentor de SMMA con IA). El equipo de la campaña dejó esta IDEA para un clip (los minutos son del vídeo):\n"
         f"«{idea}»\n\nDuración del vídeo: {total:.0f} s. Transcripción (tiempos en SEGUNDOS desde el inicio; los minutos de la idea van en m:ss, conviértelos: 2:22 = 142 s):\n{texto_con_tiempos(pals) or '(sin voz: es lifestyle)'}\n\n"
         "Haz el MEJOR reel posible con esa idea:\n"
         "- Respeta los minutos de la idea (pueden ser aproximados). Si junta partes, usa varios tramos.\n"
         "- 25 a 60 s en total (NUNCA menos de 20 s: un clip de pocos segundos no sirve). Quita silencios, relleno y lo que no aporta. Que empiece con algo que enganche y "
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
         "- 'momentos': 0 a 3 segundos (del vídeo original, según la transcripción) justo DESPUÉS de una frase brutal o "
         "un remate (cifra loca, respuesta que deja callado al otro, revelación) donde queda perfecta una pausa "
         "dramática de 1 s (blanco y negro, zoom y golpe de bajo), como en los edits virales de Carlos. Solo si de verdad impacta; "
         "[] si el clip no lo pide. Nunca a mitad de frase.\n"
         "- 'impactante': true si el gancho es fuerte/impactante (dinero loco, algo que deja con la boca abierta, "
         "una frase brutal); entonces se le pone 💀 al final. false si es normal.\n"
         'Responde SOLO un JSON: {"tramos": [[inicio_s, fin_s], ...], "gancho": "...", "descripcion": "...", '
         '"ciudad": "...", "puntaje": n, "musica": "...", "momentos": [s, ...], "impactante": true|false}')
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
    while pals and sum(b - a for a, b in tramos) < 22:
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
    # momentos 💀: al final de la palabra más cercana, dentro del clip y separados al menos 4 s
    ms = []
    for m in r.get("momentos") or []:
        try: m = float(m)
        except (TypeError, ValueError): continue
        cerca = [w for w in pals if abs(w[2] - m) <= 1.5]
        if cerca: m = min(cerca, key=lambda w: (not re.search(r"[.?!…,]$", w[0]), abs(w[2] - m)))[2] + 0.05
        if any(a + 1 < m <= b for a, b in tramos) and all(abs(m - x) >= 4 for x in ms): ms.append(m)
    r["momentos"] = []  # sin pausas en B/N: a Nicolás no le gustaron, el clip va sencillo
    return r


def jurado(r, pals):
    """Revisión de calidad ANTES de editar: la IA lee exactamente lo que se va a escuchar y decide si es un clip que
    engancha y se entiende solo. Devuelve (nota 1-10, qué falla)."""
    texto = " … ".join(" ".join(w for w, s0, e in pals if s0 >= a - 0.05 and e <= b + 0.05) for a, b in r["tramos"])
    try:
        j = json.loads(re.search(r"\{.*\}", C.ia(
            "Eres el jurado de una campaña de clips de Carlos Esparraga (empresario español en Dubái). Juzga como un clipper "
            "profesional, NO como un crítico literario. "
            f"Gancho en pantalla: «{r.get('gancho')}». Lo que se oye en el reel (transcripción automática, puede tener errores "
            f"y frases en inglés):\n«{texto}»\n\n"
            "El gancho es un marco creativo tipo POV: NO tiene que repetir lo que se dice, basta con que encaje con la situación. "
            "Las charlas entre amigos, el humor y el lifestyle están bien. "
            "Califica 1-10 si es un clip publicable e interesante: 8-10 = engancha y tiene un buen momento; 6-7 = correcto; "
            "por debajo de 5 SOLO si tiene un fallo real: termina cortado a mitad de frase, no se entiende nada, o no pasa nada. "
            'Responde SOLO un JSON {"nota": n, "falla": "qué mejorar en una frase"}'), re.S).group(0))
        return int(j.get("nota") or 0), j.get("falla", "")
    except Exception as e:
        print("  x jurado:", e, flush=True); return 10, ""


def placa(gancho, dst, modo, y, calavera=False):
    """Gancho (Poppins ExtraBold, blanco). modo 'negro': centrado en el negro de arriba (y = donde empieza el vídeo);
    'caja': caja negra redondeada arriba; 'franja': banda negra de lado a lado centrada en y (la división de la pantalla partida)."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    tam = 64 if modo != "franja" else 56
    while True:
        f = ImageFont.truetype(F_XBOLD, tam); ls, l = [], ""
        for w in gancho.split():
            if d.textlength((l + " " + w).strip(), font=f) <= W - 140: l = (l + " " + w).strip()
            else: ls.append(l); l = w
        ls.append(l)
        if len(ls) <= 3 or tam <= 40: break
        tam -= 4
    alto = len(ls) * int(tam * 1.25)
    if modo == "negro": y0 = (y - alto) // 2
    elif modo == "caja": y0 = 230; d.rounded_rectangle((50, y0 - 28, W - 50, y0 + alto + 22), 26, fill=(0, 0, 0, 215))
    else: y0 = y - alto // 2; d.rectangle((0, y0 - 30, W, y0 + alto + 24), fill=(0, 0, 0, 235))
    for i, l in enumerate(ls):
        x = (W - d.textlength(l, font=f) - (tam + 12 if calavera and i == len(ls) - 1 else 0)) / 2
        d.text((x, y0), l, font=f, fill="white")
        if calavera and i == len(ls) - 1:  # 💀 al final del título (imagen: la fuente no trae emojis)
            em = _calavera(tam)
            if em: im.alpha_composite(em, (int(x + d.textlength(l, font=f) + 12), int(y0 + tam * 0.18)))
        y0 += int(tam * 1.25)
    im.save(dst)


_CALAVERA = []


def _calavera(tam):
    """💀 en PNG (Noto Emoji 512 px; si no, Twemoji 72 px)."""
    try:
        import io, urllib.request
        from PIL import Image
        if not _CALAVERA:
            for u in ("https://fonts.gstatic.com/s/e/notoemoji/latest/1f480/512.png",
                      "https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/72x72/1f480.png"):
                try: _CALAVERA.append(Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=30).read())).convert("RGBA")); break
                except Exception: pass
        return _CALAVERA[0].resize((tam, tam)) if _CALAVERA else None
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


def subtitulos(pals, dst, margen, pausas=()):
    """Subtítulos grandes: Poppins Bold blanco, máx. 3 palabras, la que suena en amarillo y cada grupo entra con 'pop'."""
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
            fin = min([fin] + [p0 for p0, _ in pausas if p0 > a])  # durante la pausa 💀 no hay subtítulos
            pop = "{\\fscx72\\fscy72\\t(0,110,\\fscx100\\fscy100)}" if i == 0 else ""
            txt = " ".join(("{\\c&H00D7FF&}" + x[0] + "{\\c&HFFFFFF&}") if j == i else x[0] for j, x in enumerate(g))
            ev.append(f"Dialogue: 0,{t(a)},{t(max(fin, a + 0.05))},S,,0,0,0,,{pop}{txt}")
    Path(dst).write_text(cab + "\n".join(ev) + "\n", encoding="utf-8")


# ---------- nivel 2: pantalla partida, jump cuts, momentos 💀 ----------
BROLL = os.environ.get("ESPARRAGA_BROLL", "1cQ1x2nGWnE2Snz8YzZcAiCe_hY9FWGtG")  # Drive LIFESTYLE: Carlos en coches, Dubái…
BROLL_TOP = ["1icr6XXgVH34Qv2aasiF_G4E3mJ6GzfC4", "1TnshM7Y3LB5Hib0iVLon_YtLYybakqQz"]  # los "B-roll top" del equipo
PAUSA = 1.2  # segundos del momento 💀 (imagen congelada en blanco y negro, zoom, sacudida y golpe de bajo)
X264 = ["-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-ac", "2"]


def brolls():
    try: ids = [i for n, i, c in drive_lista(BROLL) if not c and re.search(r"\.(mov|mp4)$", n, re.I)]
    except Exception: ids = []
    return list(dict.fromkeys(ids + BROLL_TOP))


def broll(d):
    """Un vídeo de lifestyle de Carlos para la mitad de abajo; primero los que ya están en el almacén."""
    import random
    ya = en_almacen(); ids = brolls(); random.shuffle(ids)
    ids.sort(key=lambda i: i + ".mp4" not in ya)
    for i in ids[:5]:
        try:
            f = obtener(i, Path(d) / f"broll-{i}.mp4")
            print(f"  B-roll: {i}", flush=True); return f
        except Exception as e:
            print(f"  (B-roll {i}: {str(e)[:60]})", flush=True)
    return None


def caras(img_o_video, n=5):
    """Centros (x, y, alto) de la cara más grande en n cuadros (YuNet). [] si no hay OpenCV o no se ve ninguna."""
    try:
        import cv2
    except ImportError:
        return []
    modelo = str(AQUI / "modelos" / "yunet.onnx"); out = []
    cuadros = [cv2.imread(str(img_o_video))] if str(img_o_video).endswith(".png") else []
    if not cuadros:
        cap = cv2.VideoCapture(str(img_o_video)); total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1
        for k in range(n):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (k + 0.5) / n)); ok, fr = cap.read()
            if ok: cuadros.append(fr)
    for fr in cuadros:
        if fr is None: continue
        det = cv2.FaceDetectorYN.create(modelo, "", (fr.shape[1], fr.shape[0]), 0.7)
        _, cs = det.detect(fr)
        if cs is not None and len(cs):
            x, y, w, h = max(cs, key=lambda c: c[2] * c[3])[:4]
            out.append((x + w / 2, y + h / 2, h))
    return out


def subtramos(a, b, pals, corte=0.45):
    """Jump cuts: parte el tramo donde hay silencios de más de `corte` s (deja 0,15 s de aire a cada lado)."""
    ws = [w for w in pals if w[1] >= a - 0.05 and w[2] <= b + 0.05]
    if len(ws) < 2: return [(a, b)]
    out, ini = [], a
    for w1, w2 in zip(ws, ws[1:]):
        if w2[1] - w1[2] > corte:
            out.append((ini, w1[2] + 0.15)); ini = w2[1] - 0.12
    out.append((ini, b))
    return [(x, y) for x, y in out if y - x > 0.25]


def tiene_audio(f):
    return bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(f)],
                               capture_output=True, text=True).stdout.strip())


def pieza(video, a, b, dst, con_audio):
    entrada = ["-ss", f"{a:.3f}", "-i", str(video), "-t", f"{b - a:.3f}"]
    if con_audio:
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + entrada + X264 + [str(dst)], check=True)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + entrada + ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v",
                       "-map", "1:a", "-shortest"] + X264 + [str(dst)], check=True)


def pausa(video, t, dst, d):
    """La pausa dramática: la imagen se congela en blanco y negro, con zoom de golpe y sacudida (sin calavera encima)."""
    from PIL import Image
    png = Path(d) / (dst.stem + ".png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, t - 0.06):.3f}", "-i", str(video), "-frames:v", "1", str(png)], check=True)
    w, h = Image.open(png).size; w, h = w - w % 2, h - h % 2
    z = 1.25; ox, oy = (w - w / z) / 2, (h - h / z) / 2
    # sin calavera encima: a Nicolás no le gustó (se veía cortada, como un error)
    fc = (f"[0:v]scale={w}:{h},format=yuv420p,hue=s=0,eq=contrast=1.3:brightness=-0.03,"
          f"crop={w / z:.0f}:{h / z:.0f}:x='{ox:.0f}+14*sin(t*63)':y='{oy:.0f}+14*cos(t*51)',scale={w}:{h},setsar=1[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", str(PAUSA), "-i", str(png), "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-filter_complex", fc, "-map", "[v]", "-map", "1:a", "-t", str(PAUSA)]
                   + X264 + [str(dst)], check=True)


def boom(dst):
    """Golpe de bajo tipo 'vine boom' (sintetizado: no hace falta bajar efectos con derechos)."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc='0.9*sin(2*PI*(42+110*exp(-10*t))*t)*exp(-2.4*t)':s=48000:d=1.4",
                    "-f", "lavfi", "-i", "anoisesrc=d=0.06:c=pink:a=0.5:r=48000", "-filter_complex",
                    "[1:a]afade=t=out:d=0.06[n];[0:a][n]amix=inputs=2:duration=longest:normalize=0,volume=2.2,alimiter=limit=0.95",
                    "-ac", "2", str(dst)], check=True)


def editar(video, plan_, pals, d, dst):
    import random
    d = Path(d); piezas, subs, t0, pausas = [], [], 0.0, []
    con_audio = tiene_audio(video)
    momentos = sorted(plan_.get("momentos") or [])
    for a, b in plan_["tramos"]:
        cortes = [(x, y) for x, y in subtramos(a, b, pals)]
        for x, y in cortes:
            # partir donde hay un momento 💀 para meter la pausa justo después de la frase
            trozos, ini = [], x
            for m in momentos:
                if ini + 0.4 < m <= y + 0.05: trozos.append((ini, min(m, y), True)); ini = m
            if y - ini > 0.25: trozos.append((ini, y, False))
            for p0, p1, con_pausa in trozos:
                p = d / f"p{len(piezas):03d}.mp4"; pieza(video, p0, p1, p, con_audio); piezas.append(p)
                subs += [(w, s - p0 + t0, e - p0 + t0) for w, s, e in pals if s >= p0 - 0.02 and e <= p1 + 0.05]
                t0 += duracion(p)
                if con_pausa:
                    q = d / f"p{len(piezas):03d}.mp4"; pausa(video, p1, q, d); piezas.append(q)
                    pausas.append((t0, t0 + duracion(q))); t0 += duracion(q)
    # unir RE-CODIFICANDO con tiempos limpios (copiar tal cual desfasaba la pausa congelada y dejaba segundos en negro)
    w0, h0 = tamano(piezas[0])
    entradas, fcc = [], ""
    for k, p in enumerate(piezas):
        entradas += ["-i", p.name]
        fcc += (f"[{k}:v]scale={w0}:{h0},setsar=1,fps=30,format=yuv420p,setpts=PTS-STARTPTS[v{k}];"
                f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{k}];")
    fcc += "".join(f"[v{k}][a{k}]" for k in range(len(piezas))) + f"concat=n={len(piezas)}:v=1:a=1[v][a]"
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + entradas + ["-filter_complex", fcc, "-map", "[v]", "-map", "[a]"] + X264 + ["junto.mp4"],
                   cwd=d, check=True)
    t0 = duracion(d / "junto.mp4")
    w, h = tamano(d / "junto.mp4")
    vertical = h > w
    # VARIEDAD: cada clip sale con un formato distinto
    estilo = plan_.get("estilo") or random.choices(["partida", "clasico", "completo"], [5, 2, 3])[0]
    if vertical and estilo == "clasico": estilo = "completo"
    if not vertical and estilo == "completo": estilo = "clasico"  # SIN zoom: un vídeo horizontal nunca se recorta a pantalla completa
    extra = []  # entradas extra de vídeo (el B-roll)
    if estilo == "partida":
        br = broll(d)
        if not br: estilo = "completo" if vertical else "clasico"
    cs = caras(d / "junto.mp4") if estilo != "clasico" else []
    cx = sorted(c[0] for c in cs)[len(cs) // 2] if cs else w / 2  # dónde está Carlos (para no cortarle la cara)
    print(f"  formato: {estilo} · pausas 💀: {len(pausas)}", flush=True)
    if estilo == "partida":  # arriba el clip, abajo lifestyle de Carlos, el POV en la franja del medio
        if vertical:
            ht = 1000; arriba = f"[0:v]scale={W}:-2,crop={W}:'min(ih,{ht})':0:'(ih-oh)/4',scale={W}:{ht},setsar=1[top]"
        else:  # el plano entero, sin recortar (el zoom dejaba las caras cortadas)
            ht = round(W * h / w / 2) * 2; arriba = f"[0:v]scale={W}:{ht},setsar=1[top]"
        fc = (f"{arriba};[2:v]scale={W}:{H - ht}:force_original_aspect_ratio=increase,crop={W}:{H - ht},fps=30,setsar=1[bot];"
              f"[top][bot]vstack=inputs=2:shortest=1[x]")
        extra = ["-stream_loop", "-1", "-i", br.name]
        placa(plan_["gancho"], d / "placa.png", "franja", ht, bool(plan_.get("impactante"))); margen = H - ht + 210
    elif estilo == "completo":  # pantalla completa, recortada siguiendo a Carlos
        if vertical: fc = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[x]"
        else:
            cw = min(w, round(h * W / H)); x0 = int(min(max(cx - cw / 2, 0), w - cw))
            fc = f"[0:v]crop={cw}:{h}:{x0}:0,scale={W}:{H},setsar=1[x]"
        placa(plan_["gancho"], d / "placa.png", "caja", 0, bool(plan_.get("impactante"))); margen = 470
    else:  # clásico: el plano entero (sin recortar ni zoom) sobre negro
        hv = round(W * h / w / 2) * 2; yv = (H - hv) // 2 - 60
        fc = (f"[0:v]scale={W}:{hv},setsar=1[m];color=black:s={W}x{H}:r=30[bg];"
              f"[bg][m]overlay=0:{yv}:shortest=1[x]"); margen = H - (yv + hv) - 190
        placa(plan_["gancho"], d / "placa.png", "negro", yv, bool(plan_.get("impactante")))
    subtitulos(corregir(subs), d / "subs.ass", margen, pausas)
    fc += f";[x][1:v]overlay=0:0,subtitles=subs.ass:fontsdir={FUENTES.as_posix()},format=yuv420p[v]"
    # audio: voz + música (bajita; en cada pausa 💀 sube de golpe) + golpe de bajo al empezar cada pausa
    entradas = ["-i", "junto.mp4", "-i", "placa.png"] + extra
    k = 2 + (1 if extra else 0)
    animo = plan_.get("musica") or "casual"
    if pausas and animo not in ("top", "funk"): animo = random.choice(["top", "funk"])
    mus = cancion(animo, d)
    # la voz se normaliza ANTES de mezclar (los móviles graban bajito): así la música nunca la tapa
    mezcla, n = ["[0:a]aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-16:TP=-1.5[voz]"], ["[voz]"]
    if mus:
        sube = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in pausas) or "0"
        base = 0.11 if con_audio else 0.6
        mezcla.append(f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume='{base}+{0.9 - base:.2f}*({sube})':eval=frame,"
                      f"afade=t=in:d=0.8,afade=t=out:st={max(0, t0 - 1.5):.2f}:d=1.5,atrim=0:{t0:.2f}[mus]")
        entradas += ["-stream_loop", "-1", "-i", mus.name]; n.append("[mus]"); k += 1
    if pausas:
        boom(d / "boom.wav"); entradas += ["-i", "boom.wav"]
        mezcla.append(f"[{k}:a]asplit={len(pausas)}" + "".join(f"[b{i}]" for i in range(len(pausas))))
        for i, (a, _) in enumerate(pausas):
            ms = int(a * 1000); mezcla.append(f"[b{i}]adelay={ms}|{ms}[d{i}]"); n.append(f"[d{i}]")
    mezcla.append(f"{''.join(n)}amix=inputs={len(n)}:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5[a]")
    fc += ";" + ";".join(mezcla)
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + entradas + ["-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                   "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-c:a", "aac", "-b:a", "192k", "-t", f"{t0:.2f}",
                   "-movflags", "+faststart", str(dst)], cwd=d, check=True)
    plan_["estilo"] = estilo
    control_final(dst)
    return dst


def control_final(f):
    """Antes de mandarlo: nada de pantallas en negro, que se oiga y que dure al menos 20 s. Si falla, NO se entrega."""
    dur = duracion(f)
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(f), "-vf", "blackdetect=d=0.5:pix_th=0.05", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    negro = sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", r))
    vol = float((re.findall(r"mean_volume: (-?[\d.]+) dB", r) or ["-99"])[0])
    print(f"  control final: {dur:.1f} s · negro {negro:.1f} s · volumen {vol:.1f} dB", flush=True)
    if dur < 20: raise RuntimeError(f"control final: dura solo {dur:.0f} s")
    if negro > 0.6: raise RuntimeError(f"control final: {negro:.1f} s en negro")
    if vol < -30: raise RuntimeError(f"control final: casi no se oye ({vol:.0f} dB)")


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
    if ALMACEN:  # copia en el release privado "muestras" para poder revisar cada clip entregado
        _gh("release", "view", "muestras", "-R", ALMACEN).returncode == 0 or _gh("release", "create", "muestras", "-R", ALMACEN,
                                                                                  "--title", "Clips entregados", "--notes", "Copias para revisar")
        _gh("release", "upload", "muestras", str(f), "-R", ALMACEN, "--clobber")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ideas", required=True); ap.add_argument("--estado", required=True)
    ap.add_argument("--n", type=int, default=1); ap.add_argument("--id")
    ap.add_argument("--espejo", action="store_true", help="solo copiar al almacén lo del Drive")
    ap.add_argument("--minimo", type=int, help="rescate: completar hasta este número de clips HOY (0 si ya llegaron)")
    a = ap.parse_args()
    ideas = json.loads(Path(a.ideas).read_text(encoding="utf-8"))
    # fuentes fijas (vídeos largos de Carlos hablando): material para cuando no hay ideas nuevas o Drive las bloquea
    ff = Path(a.ideas).with_name("fuentes.json")
    fuentes = json.loads(ff.read_text(encoding="utf-8")) if ff.exists() else []
    if a.espejo: return espejo(ideas + fuentes)
    est = Path(a.estado); hechas = json.loads(est.read_text(encoding="utf-8")) if est.exists() else []
    import datetime
    hoy = (datetime.datetime.utcnow() - datetime.timedelta(hours=5)).date().isoformat()  # día de Colombia
    if a.minimo is not None:
        a.n = max(0, a.minimo - sum(1 for h in hechas if h == f"dia:{hoy}"))
        print(f"rescate: hoy van {a.minimo - a.n} clips; faltan {a.n}", flush=True)
        if not a.n: return
    cola = [i for i in ideas if i["id"] == a.id] if a.id else [i for i in ideas if i["id"] not in hechas]
    listos, bajados, sin_drive = 0, {}, []

    reserva = []  # clips que no llegaron a la nota: si al final faltan clips, se entregan los mejores de estos

    def hacer(idea, d, minimo=5):
        """Una idea → clip entregado. Anota en `hechas` los tramos usados de cada vídeo (para no repetirlos)."""
        v = bajados.get(idea["archivo"])
        if not v:
            v = bajados[idea["archivo"]] = obtener(idea["archivo"], Path(d) / f"v-{idea['archivo']}.mp4")
        pals = bajados.get(idea["archivo"] + ":pals") or transcripcion(idea["archivo"], v, d)
        bajados[idea["archivo"] + ":pals"] = pals
        if duracion(v) < 60 or len(pals) < 80:  # tomas sueltas de pocos segundos o sin voz: no dan para un clip hablando
            raise RuntimeError(f"vídeo muy corto o sin voz ({duracion(v):.0f} s, {len(pals)} palabras)")
        r = plan(idea["idea"], pals, duracion(v))
        if sum(b - a for a, b in r["tramos"]) < 20: raise RuntimeError("el clip quedaba de menos de 20 s")
        nota, falla = jurado(r, pals)
        print(f"  jurado: {nota}/10 · {falla}", flush=True)
        if nota < 7:  # mejorable: otra versión con la crítica del jurado, y se queda la mejor
            r2 = plan(idea["idea"] + f"\n\nOJO, una primera versión sacó {nota}/10 porque: {falla}. Hazlo mejor.", pals, duracion(v))
            nota2, falla2 = jurado(r2, pals)
            print(f"  jurado (2.º intento): {nota2}/10 · {falla2}", flush=True)
            if nota2 > nota: r, nota, falla = r2, nota2, falla2
            if nota < minimo:
                reserva.append((nota, idea, r))
                raise RuntimeError(f"queda en reserva ({nota}/10): {falla}")
        entregar_plan(idea, r, d)

    def entregar_plan(idea, r, d):
        v, pals = bajados[idea["archivo"]], bajados[idea["archivo"] + ":pals"]
        print(f"  tramos {r['tramos']} · momentos 💀 {r['momentos']} · gancho «{r['gancho']}» · {r.get('puntaje')}/10", flush=True)
        t = Path(d) / idea["id"]; t.mkdir()
        f = editar(v, r, pals, t, t / f"carlos-{idea['id']}.mp4")
        entregar(f, idea, r)
        hechas.extend(f"uso:{idea['archivo']}:{x:.0f}-{y:.0f}" for x, y in r["tramos"])
        hechas.append(f"dia:{hoy}")
        print("  ✓ entregado", flush=True)

    with tempfile.TemporaryDirectory() as d:
        # PRIMERO los vídeos largos de Carlos hablando (YouTube, debate): dan los mejores clips; luego las ideas del equipo
        # NUNCA quedarse sin clip: si no hay ideas nuevas (o Drive no deja bajarlas), la IA busca OTRO momento viral en
        # los vídeos que ya están en el almacén, sin repetir tramos ya usados (la campaña no paga el mismo clip dos veces)
        import random
        ya = en_almacen()
        # primero las fuentes fijas (Carlos hablando en español: YouTube, debate); los vlogs mezclan inglés y ruso
        guardados = [x for x in dict.fromkeys(i["archivo"] for i in ideas + fuentes) if x + ".mp4" in ya]
        random.shuffle(guardados); fijas = {f["archivo"] for f in fuentes}; guardados.sort(key=lambda x: x not in fijas)
        for k, arch in enumerate(guardados[:12]):  # TODO el material guardado (máx. 12 vídeos por vuelta)
            if listos >= a.n or a.id: break
            usados = [h.split(":")[2] for h in hechas if h.startswith(f"uso:{arch}:")]
            libre = {"id": f"libre-{arch[:6]}-{len(usados)}", "archivo": arch,
                     "idea": ("Elige TÚ el momento MÁS VIRAL de este vídeo para un reel de Carlos (anécdota, frase brutal, cifra loca, "
                              "momento de lifestyle o consejo de emprendimiento con remate). "
                              + (f"PROHIBIDO repetir estos tramos ya usados (segundos): {', '.join(usados)}; escoge otra parte distinta." if usados else ""))}
            print(f"idea libre {libre['id']} (tramos ya usados: {usados})", flush=True)
            try:
                hacer(libre, d); listos += 1
            except Exception as e:
                print("  x", libre["id"], e, flush=True)
        for idea in cola:
            if listos >= a.n: break
            print(f"idea {idea['id']}: {idea['idea'][:80]}", flush=True)
            try:
                hacer(idea, d); listos += 1
            except Exception as e:
                print("  x", idea["id"], e, flush=True)
                if "Drive no dejó" in str(e):  # cupo de descargas de Drive agotado: se reintenta otro día
                    sin_drive.append(idea["id"]); continue
                if "queda en reserva" not in str(e): C.avisar("esparraga", f"🥦 Carlos Esparraga: no pude hacer la idea «{idea['id']}» ({str(e)[:150]}). Sigo con la siguiente.")
            if idea["id"] not in hechas: hechas.append(idea["id"])
        # mínimo garantizado: si faltan clips, se entregan los mejores de la reserva
        for nota, idea, r in sorted(reserva, key=lambda x: -x[0]):
            if listos >= a.n: break
            print(f"de la reserva: {idea['id']} ({nota}/10)", flush=True)
            try:
                entregar_plan(idea, r, d); listos += 1
            except Exception as e:
                print("  x", idea["id"], e, flush=True)
    est.write_text(json.dumps(hechas, indent=1, ensure_ascii=False), encoding="utf-8")
    if listos < a.n:  # nunca quedarse callado: avisar por qué no llegó el clip
        C.TG.texto(f"🥦 Carlos Esparraga: esta vez no pude hacer {a.n - listos} clip(s). "
                   + (f"Google Drive tiene agotado el límite de descargas de esos vídeos ({', '.join(sin_drive[:5])}); "
                      "el bot los reintenta solo cada madrugada." if sin_drive else "Pásame ideas o vídeos nuevos de la campaña."), bot=C.BOT)


if __name__ == "__main__":
    main()
