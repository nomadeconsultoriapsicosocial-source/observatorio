"""Observatorio Nómade de Movilidad Humana.

Cada 15 minutos (desde GitHub Actions) consulta GDELT, una base abierta de
prensa mundial, y guarda el resultado en datos.json para que la página lo lea.
Solo usa la biblioteca estándar de Python: no hay que instalar nada.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

API = "https://api.gdeltproject.org/api/v2/doc/doc"
ESPERA = 6  # GDELT pide no más de una consulta cada 5 segundos

BASE = (
    '(migrantes OR migración OR inmigrantes OR refugiados OR "solicitantes de asilo" '
    'OR migrants OR migration OR immigrants OR refugees OR "asylum seekers")'
)
IDIOMAS = "(sourcelang:spanish OR sourcelang:english)"

# Cada categoría: términos para GDELT y palabras para clasificar titulares.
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
    "Estados Unidos": (["estados unidos", "ee.uu", "eeuu", "united states", " u.s.", " us "], 39, -98),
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
    "Mali": (["mali", "malí"], 17, -4),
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


def consultar(params):
    """Hace una consulta a GDELT y devuelve el JSON, o None si falla."""
    params = dict(params, format="json")
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "ObservatorioNomade/1.0"})
    print("Consultando:", params.get("mode"), params.get("timespan"))
    for intento in range(2):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                texto = r.read().decode("utf-8", errors="replace").strip()
            time.sleep(ESPERA)
            if not texto.startswith("{"):
                print("Respuesta no JSON:", texto[:120])
                time.sleep(ESPERA * 2)
                continue
            return json.loads(texto)
        except Exception as e:  # noqa: BLE001
            print("Error consultando GDELT:", e)
            time.sleep(ESPERA * 2)
    return None


def serie(datos):
    """Saca [(fecha, valor)] de una respuesta timelinevolraw."""
    if not datos or not datos.get("timeline"):
        return []
    puntos = datos["timeline"][0].get("data", [])
    return [(p["date"], int(p.get("value", 0))) for p in puntos]


def fecha(s):
    return datetime.strptime(s[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)


def clasificar(titulo):
    t = " " + titulo.lower() + " "
    for nombre, _, palabras in CATEGORIAS:
        if any(p in t for p in palabras):
            return nombre
    return "Movilidad humana"


def main():
    sys.stdout.reconfigure(line_buffering=True)
    ahora = datetime.now(timezone.utc)
    q = f"{BASE} {IDIOMAS}"

    # 1. Volumen diario de los últimos 14 días (y comparación con ayer).
    primera = consultar({"query": q, "mode": "timelinevolraw", "timespan": "14d"})
    if primera is None:
        print("GDELT no responde ahora: se mantienen los datos anteriores.")
        return
    linea = serie(primera)
    por_dia = Counter()
    ult24 = prev24 = 0
    for f, v in linea:
        d = fecha(f)
        por_dia[d.strftime("%Y-%m-%d")] += v
        if d >= ahora - timedelta(hours=24):
            ult24 += v
        elif d >= ahora - timedelta(hours=48):
            prev24 += v
    dias = [
        {"fecha": (ahora - timedelta(days=i)).strftime("%Y-%m-%d"),
         "n": por_dia.get((ahora - timedelta(days=i)).strftime("%Y-%m-%d"), 0)}
        for i in range(13, -1, -1)
    ]

    # 2. Cuántas noticias hubo en las últimas 24 h por categoría.
    cats = []
    for nombre, terminos, _ in CATEGORIAS:
        s = serie(consultar({"query": f"{BASE} {terminos} {IDIOMAS}",
                             "mode": "timelinevolraw", "timespan": "24h"}))
        cats.append({"nombre": nombre, "n": sum(v for _, v in s)})

    # 3. Las últimas noticias (titular, medio, enlace).
    arts = (consultar({"query": q, "mode": "artlist", "maxrecords": "250",
                       "timespan": "24h", "sort": "datedesc"}) or {}).get("articles", [])

    noticias, vistos = [], set()
    menciones = Counter()
    for a in arts:
        titulo = (a.get("title") or "").strip()
        clave = titulo.lower()[:80]
        if not titulo or clave in vistos:
            continue
        vistos.add(clave)
        t = " " + titulo.lower() + " "
        for pais, (nombres, _, _) in PAISES.items():
            if any(n in t for n in nombres):
                menciones[pais] += 1
        if len(noticias) < 30:
            noticias.append({
                "titulo": titulo,
                "url": a.get("url"),
                "medio": a.get("domain"),
                "pais_medio": a.get("sourcecountry"),
                "idioma": a.get("language"),
                "fecha": fecha(a["seendate"]).isoformat() if a.get("seendate") else None,
                "categoria": clasificar(titulo),
            })

    ranking = [{"pais": p, "n": n, "lat": PAISES[p][1], "lon": PAISES[p][2]}
               for p, n in menciones.most_common(12)]

    if not noticias and ult24 == 0:
        print("GDELT no respondió: se mantienen los datos anteriores.")
        return

    salida = {
        "actualizado": ahora.isoformat(),
        "total_24h": ult24,
        "variacion": round((ult24 - prev24) / prev24 * 100) if prev24 else None,
        "paises_mencionados": len(menciones),
        "titulares_analizados": len(vistos),
        "dias": dias,
        "categorias": sorted(cats, key=lambda c: -c["n"]),
        "ranking": ranking,
        "noticias": noticias,
    }
    with open("datos.json", "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=1)
    print("Listo:", ult24, "noticias en 24 h,", len(noticias), "titulares.")


if __name__ == "__main__":
    main()
