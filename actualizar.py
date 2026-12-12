"""Observatorio Nómade de Movilidad Humana.

Cada 15 minutos (desde GitHub Actions) busca en Google News noticias sobre
movilidad humana en español e inglés (Google News y, para las noticias con
foto, GDELT), las clasifica y guarda el resultado en
datos.json para que la página lo lea. Solo usa la biblioteca estándar de
Python: no hay que instalar nada.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

RSS = "https://news.google.com/rss/search"
EDICIONES = [  # (idioma, país, ceid)
    ("es-419", "US", "US:es-419"),
    ("es", "ES", "ES:es"),
    ("en-US", "US", "US:en"),
]
BASE_ES = "(migrantes OR migración OR refugiados OR inmigrantes OR asilo)"
BASE_EN = "(migrants OR migration OR refugees OR immigrants OR asylum)"
# Ediciones latinoamericanas extra (solo la búsqueda general), para el filtro Latinoamérica
EDICIONES_LATAM = [
    ("es-419", "CL", "CL:es-419"),
    ("es-419", "MX", "MX:es-419"),
    ("es-419", "AR", "AR:es-419"),
    ("es-419", "CO", "CO:es-419"),
]
LATAM = {"México", "Guatemala", "Honduras", "Panamá", "Colombia", "Venezuela", "Ecuador",
         "Perú", "Chile", "Argentina", "Brasil", "Cuba", "Haití", "Bolivia", "Paraguay",
         "Uruguay", "El Salvador", "Nicaragua", "Costa Rica", "Rep. Dominicana"}
BASE_LATAM = "(migrantes OR migración OR refugiados OR inmigrantes) (Latinoamérica OR \"América Latina\" OR Chile OR Venezuela OR Colombia OR Perú OR Argentina OR México)"

DIAS_HISTORIAL = 14

CATEGORIAS = [
    ("Leyes y políticas migratorias",
     '(ley OR reforma OR política OR law OR policy OR bill)',
     ["ley", "reforma", "política", "decreto", "law", "policy", "bill", "visa", "regulariz"]),
    ("Llegadas y cruces de frontera",
     '(frontera OR llegada OR cruce OR border OR arrivals OR crossing)',
     ["frontera", "llegad", "cruce", "cayuco", "patera", "border", "arriv", "crossing"]),
    ("Deportaciones y expulsiones",
     '(deportación OR deportados OR expulsión OR deportation OR deported)',
     ["deport", "expuls", "removal"]),
    ("Muertes y desapariciones en rutas",
     '(naufragio OR muertos OR desaparecidos OR shipwreck OR drowned OR dead)',
     ["naufrag", "muert", "desapareci", "fallec", "shipwreck", "drown", "dead", "died"]),
    ("Desplazamiento por guerra o violencia",
     '(guerra OR conflicto OR violencia OR war OR conflict OR violence)',
     ["guerra", "conflicto", "violencia", "war", "conflict", "violence", "displaced", "desplazad"]),
    ("Economía y migración",
     '(economía OR remesas OR empleo OR economy OR remittances OR jobs)',
     ["econom", "remesa", "empleo", "trabajo", "remittance", "jobs", "labor", "labour", "worker"]),
    ("Xenofobia y discriminación",
     '(xenofobia OR racismo OR discriminación OR xenophobia OR racism OR discrimination)',
     ["xenofob", "racis", "discrimina", "odio", "hate"]),
    ("Detención y centros de internamiento",
     '(detención OR detenidos OR "centro de internamiento" OR detention OR detained)',
     ["detenci", "detenid", "internamiento", "detention", "detained", "custody"]),
    ("Acogida, integración y solidaridad",
     '(acogida OR integración OR solidaridad OR welcome OR integration OR solidarity)',
     ["acogid", "integraci", "solidar", "welcome", "integration", "shelter", "albergue"]),
    ("Desplazamiento por clima y desastres",
     '(clima OR inundaciones OR sequía OR climate OR floods OR drought)',
     ["clima", "inundac", "sequía", "huracán", "climate", "flood", "drought", "hurricane"]),
    ("Salud mental y bienestar",
     '("salud mental" OR trauma OR duelo OR "mental health" OR wellbeing)',
     ["salud mental", "trauma", "duelo", "psicol", "mental health", "wellbeing", "grief"]),
]

# Países que se buscan en los titulares: nombres en español e inglés y su
# posición aproximada (latitud, longitud) para el mapa.
PAISES = {
    "Estados Unidos": (["estados unidos", "ee.uu", "eeuu", "united states", " u.s.", " usa "], 39, -98),
    "México": (["méxico", "mexico"], 23, -102),
    "Guatemala": (["guatemala"], 15.5, -90.3),
    "Honduras": (["honduras"], 15, -86.5),
    "Panamá": (["panamá", "panama", "darién", "darien"], 8.5, -80),
    "Colombia": (["colombia"], 4, -73),
    "Venezuela": (["venezuela"], 7, -66),
    "Ecuador": (["ecuador"], -1.5, -78),
    "Perú": (["perú", "peru"], -9, -75),
    "Chile": (["chile"], -33, -70.6),
    "Argentina": (["argentina"], -34, -64),
    "Brasil": (["brasil", "brazil"], -10, -52),
    "Cuba": (["cuba"], 21.5, -79),
    "Bolivia": (["bolivia"], -17, -65),
    "Paraguay": (["paraguay"], -23.4, -58.4),
    "Uruguay": (["uruguay"], -32.8, -56),
    "El Salvador": (["el salvador", "salvadoreñ", "salvadoran"], 13.8, -88.9),
    "Nicaragua": (["nicaragua"], 12.9, -85.2),
    "Costa Rica": (["costa rica"], 9.9, -84),
    "Rep. Dominicana": (["dominicana", "dominican republic"], 18.9, -70.2),
    "Haití": (["haití", "haiti"], 19, -72.5),
    "Canadá": (["canadá", "canada"], 56, -106),
    "España": (["españa", "spain", "canarias", "canary"], 40, -3.7),
    "Italia": (["italia", "italy", "lampedusa"], 42.8, 12.5),
    "Grecia": (["grecia", "greece"], 39, 22),
    "Francia": (["francia", "france"], 46.5, 2.5),
    "Alemania": (["alemania", "germany"], 51, 10),
    "Reino Unido": (["reino unido", "united kingdom", " uk ", "britain", "england"], 54, -2),
    "Polonia": (["polonia", "poland"], 52, 19),
    "Ucrania": (["ucrania", "ukraine"], 49, 32),
    "Rusia": (["rusia", "russia"], 56, 38),
    "Turquía": (["turquía", "turkey", "türkiye"], 39, 35),
    "Marruecos": (["marruecos", "morocco"], 32, -6),
    "Argelia": (["argelia", "algeria"], 28, 2.6),
    "Túnez": (["túnez", "tunisia"], 34, 9.5),
    "Libia": (["libia", "libya"], 27, 17),
    "Senegal": (["senegal"], 14.5, -14.5),
    "Mauritania": (["mauritania"], 20, -10.5),
    "Mali": ([" mali ", " malí "], 17, -4),
    "Nigeria": (["nigeria"], 9, 8),
    "Sudán": (["sudán", "sudan"], 15, 30),
    "Etiopía": (["etiopía", "ethiopia"], 9, 39),
    "Somalia": (["somalia"], 6, 46),
    "RD Congo": (["congo"], -2, 23),
    "Sudáfrica": (["sudáfrica", "south africa"], -29, 24),
    "Siria": (["siria", "syria"], 35, 38),
    "Líbano": (["líbano", "lebanon"], 33.9, 35.9),
    "Gaza / Palestina": (["gaza", "palestin"], 31.4, 34.4),
    "Israel": (["israel"], 31, 35),
    "Irán": (["irán", "iran"], 32, 53),
    "Afganistán": (["afganistán", "afghanistan"], 34, 66),
    "Pakistán": (["pakistán", "pakistan"], 30, 70),
    "India": (["india"], 21, 78),
    "Bangladesh": (["bangladesh"], 23.7, 90.4),
    "Myanmar": (["myanmar", "rohingya"], 21, 96),
    "China": (["china"], 35, 103),
    "Japón": (["japón", "japan"], 36, 138),
    "Australia": (["australia"], -25, 134),
}



# --- Noticias con foto (GDELT) -------------------------------------------
# GDELT trae la imagen de portada de cada artículo. Se usa solo para la lista
# "Lo más reciente"; las cifras, el mapa y las categorías siguen con Google News.
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_CONSULTAS = [
    ('(migrantes OR migración OR refugiados OR inmigrantes OR "solicitantes de asilo") sourcelang:spanish', "es"),
    ('(migrants OR migration OR refugees OR immigrants OR "asylum seekers") sourcelang:english', "en"),
]
CLAVES_MIGRACION = ["migra", "refugi", "asilo", "exiliad", "desplazad", "deport", "apátrida",
                    "migrant", "refugee", "asylum", "immigra", "displaced", "stateless"]
HORAS_FOTO = 48


def es_migracion(titulo):
    t = titulo.lower()
    return any(k in t for k in CLAVES_MIGRACION)


def leer_gdelt(consulta):
    url = GDELT + "?" + urllib.parse.urlencode({
        "query": consulta, "mode": "artlist", "maxrecords": "75",
        "format": "json", "timespan": "1d", "sort": "datedesc"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ObservatorioNomade/1.0"})
    for intento in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                texto = r.read().decode("utf-8", "replace")
            time.sleep(6)  # GDELT pide un máximo de una consulta cada 5 segundos
            if not texto.strip().startswith("{"):
                print("GDELT no respondió con datos:", texto[:80])
                time.sleep(10)
                continue
            return json.loads(texto).get("articles", [])
        except Exception as e:  # noqa: BLE001
            print("Error leyendo GDELT ->", e)
            time.sleep(10)
    return []


def noticias_con_foto(anterior, ahora):
    previas = anterior.get("historial_foto", {})
    nuevas = 0
    for consulta, idioma in GDELT_CONSULTAS:
        for a in leer_gdelt(consulta):
            titulo = " ".join((a.get("title") or "").split())
            img = a.get("socialimage") or ""
            url = a.get("url") or ""
            if not titulo or not url or not img.startswith("https://") or not es_migracion(titulo):
                continue
            clave = titulo.lower()[:90]
            if clave in previas:
                continue
            try:
                fecha = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            except ValueError:
                fecha = ahora
            previas[clave] = {"t": titulo, "u": url, "m": a.get("domain", ""), "f": fecha.isoformat(),
                              "c": clasificar(titulo), "p": paises_en(titulo), "i": idioma, "img": img}
            nuevas += 1
    print("Noticias nuevas con foto:", nuevas)
    limite = ahora - timedelta(hours=HORAS_FOTO)
    return {k: v for k, v in previas.items() if datetime.fromisoformat(v["f"]) >= limite}


def lista_foto(items):
    return [{"titulo": v["t"], "url": v["u"], "medio": v["m"], "idioma": v["i"], "fecha": v["f"],
             "categoria": v["c"], "imagen": v["img"]} for v in items[:30]]


def leer_feed(consulta, edicion):
    hl, gl, ceid = edicion
    url = RSS + "?" + urllib.parse.urlencode(
        {"q": consulta + " when:1d", "hl": hl, "gl": gl, "ceid": ceid})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ObservatorioNomade/1.0"})
    for intento in range(2):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                raiz = ET.fromstring(r.read())
            time.sleep(1)
            return raiz.findall("./channel/item")
        except Exception as e:  # noqa: BLE001
            print("Error leyendo", hl, consulta[:40], "->", e)
            time.sleep(5)
    return []


def clasificar(titulo):
    t = " " + titulo.lower() + " "
    for nombre, _, palabras in CATEGORIAS:
        if any(p in t for p in palabras):
            return nombre
    return "Movilidad humana"


def paises_en(titulo):
    t = " " + titulo.lower() + " "
    return [p for p, (nombres, _, _) in PAISES.items() if any(n in t for n in nombres)]


def main():
    sys.stdout.reconfigure(line_buffering=True)
    ahora = datetime.now(timezone.utc)

    try:
        with open("datos.json", encoding="utf-8") as f:
            anterior = json.load(f)
    except Exception:  # noqa: BLE001
        anterior = {}
    historial = anterior.get("historial", {})

    nuevos = 0
    trabajos = []
    for ed in EDICIONES:
        base = BASE_EN if ed[0].startswith("en") else BASE_ES
        trabajos += [(ed, c) for c in [base] + [f"{base} {terminos}" for _, terminos, _ in CATEGORIAS]]
    trabajos += [(ed, c) for ed in EDICIONES_LATAM for c in (BASE_ES, BASE_LATAM)]
    trabajos += [(EDICIONES[0], BASE_LATAM)]
    for ed, c in trabajos:
        if True:
            for it in leer_feed(c, ed):
                titulo = (it.findtext("title") or "").strip()
                fuente = it.find("source")
                medio = fuente.text.strip() if fuente is not None and fuente.text else ""
                if medio and titulo.endswith(" - " + medio):
                    titulo = titulo[: -len(" - " + medio)].strip()
                if not titulo:
                    continue
                clave = " ".join(titulo.lower().split())[:90]
                if clave in historial:
                    continue
                try:
                    fecha = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
                except Exception:  # noqa: BLE001
                    fecha = ahora
                historial[clave] = {
                    "t": titulo,
                    "u": it.findtext("link"),
                    "m": medio,
                    "f": fecha.isoformat(),
                    "c": clasificar(titulo),
                    "p": paises_en(titulo),
                    "i": "en" if ed[0].startswith("en") else "es",
                }
                nuevos += 1
    print("Titulares nuevos:", nuevos)

    limite = ahora - timedelta(days=DIAS_HISTORIAL)
    historial = {k: v for k, v in historial.items()
                 if datetime.fromisoformat(v["f"]) >= limite}
    if not historial:
        print("No llegaron noticias: se mantienen los datos anteriores.")
        return

    for v in historial.values():  # reclasifica países (por si se agregaron nuevos)
        v["p"] = paises_en(v["t"])
    todos = sorted(historial.values(), key=lambda v: v["f"], reverse=True)
    salida = resumen(todos, ahora)
    salida["latam"] = resumen([v for v in todos if LATAM & set(v["p"])], ahora)
    foto = noticias_con_foto(anterior, ahora)
    con_foto = sorted(foto.values(), key=lambda v: v["f"], reverse=True)
    salida["noticias_foto"] = lista_foto(con_foto)
    salida["latam"]["noticias_foto"] = lista_foto([v for v in con_foto if LATAM & set(v["p"])])
    salida.update({"actualizado": ahora.isoformat(), "fuente": "Google News y GDELT",
                   "historial": historial, "historial_foto": foto})
    with open("datos.json", "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    print("Listo:", salida["total_24h"], "noticias en 24 h;", salida["latam"]["total_24h"], "de Latinoamérica.")


def resumen(items, ahora):
    ult = [v for v in items if datetime.fromisoformat(v["f"]) >= ahora - timedelta(hours=24)]
    prev = [v for v in items
            if ahora - timedelta(hours=48) <= datetime.fromisoformat(v["f"]) < ahora - timedelta(hours=24)]

    por_dia = Counter(v["f"][:10] for v in items)
    dias = [{"fecha": d, "n": por_dia.get(d, 0)}
            for d in ((ahora - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1))]

    cats = Counter(v["c"] for v in ult)
    categorias = [{"nombre": n, "n": cats.get(n, 0)} for n, _, _ in CATEGORIAS]
    categorias.sort(key=lambda c: -c["n"])

    menciones = Counter(p for v in ult for p in v["p"])
    ranking = [{"pais": p, "n": n, "lat": PAISES[p][1], "lon": PAISES[p][2]}
               for p, n in menciones.most_common(12)]

    noticias = [{
        "titulo": v["t"], "url": v["u"], "medio": v["m"], "pais_medio": "",
        "idioma": v["i"], "fecha": v["f"], "categoria": v["c"],
    } for v in items[:30]]

    return {
        "total_24h": len(ult),
        "variacion": round((len(ult) - len(prev)) / len(prev) * 100) if len(prev) >= 20 else None,
        "paises_mencionados": len(menciones),
        "titulares_analizados": len(ult),
        "dias": dias,
        "categorias": categorias,
        "ranking": ranking,
        "noticias": noticias,
    }


if __name__ == "__main__":
    main()
