#!/usr/bin/env python3
"""Actualiza data/publicaciones.json a partir de los HTML de este repositorio.

Solo considera los HTML que traen sus datos en etiquetas <meta name="bm:...">
(los genera el Preparador de notas). Los HTML viejos sin esas etiquetas se
ignoran, y las entradas que ya están en el JSON se dejan como están salvo que
el HTML traiga sus propios datos.

  - Nota nueva (id o archivo que no está en el JSON): se agrega al final.
  - Nota que ya está en el JSON y trae etiquetas: se actualiza en su lugar.
  - Nota cuyo HTML se borró de este repositorio: se saca del JSON.
  - Cualquier otro campo del JSON (por ejemplo "featured") no se toca.

Protecciones para los borrados: solo se consideran las entradas cuyo enlace apunta
a este repositorio; si no se encuentra ningún HTML se frena sin tocar nada; y si en
una sola ejecución habría que borrar más de --max-borrados entradas (3 por defecto)
se frena con un error, porque probablemente algo salió mal.

Uso: python3 tools/build_publicaciones.py --src . --out ruta/a/publicaciones.json
"""
import argparse, json, sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

RAW = "https://raw.githubusercontent.com/bitacoramegaroad/Archivos-del-Megaroad/main/"


class BmMeta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        name = a.get("name") or ""
        if tag == "meta" and name.startswith("bm:"):
            self.meta[name[3:]] = (a.get("content") or "").strip()


def lista(valor):
    return [x.strip() for x in valor.split("|") if x.strip()]


def leer_entrada(archivo):
    p = BmMeta()
    p.feed(archivo.read_text(encoding="utf-8-sig", errors="replace"))
    m = p.meta
    if not m.get("date"):
        return None  # HTML viejo, sin datos propios: se ignora
    try:
        datetime.strptime(m["date"], "%d/%m/%Y")
    except ValueError:
        sys.exit(f"ERROR: {archivo.name}: fecha inválida '{m['date']}' (debe ser DD/MM/AAAA)")
    if not m.get("title"):
        sys.exit(f"ERROR: {archivo.name}: falta el título (bm:title)")
    return {
        "title": m["title"],
        "id": m.get("id") or archivo.stem,
        "githubUrl": RAW + archivo.name,
        "author": m.get("author", ""),
        "franchises": lista(m.get("franchises", "")),
        "category": m.get("category", ""),
        "date": m["date"],
        "tags": lista(m.get("tags", "")),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-borrados", type=int, default=3)
    args = ap.parse_args()

    out = Path(args.out)
    try:
        catalogo = json.loads(out.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        catalogo = {"publications": []}
    except json.JSONDecodeError as e:
        sys.exit(f"ERROR: {out} no es un JSON válido ({e}); no se toca nada.")
    if isinstance(catalogo, list):
        catalogo = {"publications": catalogo}
    publicaciones = catalogo.get("publications")
    if not isinstance(publicaciones, list):
        sys.exit("ERROR: el JSON no tiene la lista 'publications'; no se toca nada.")

    archivos = sorted(Path(args.src).glob("*.html"))
    if not archivos:
        sys.exit("ERROR: no se encontró ningún HTML en el repositorio; no se toca nada.")
    nuevas = {}
    for f in archivos:
        e = leer_entrada(f)
        if e:
            if e["id"] in nuevas:
                sys.exit(f"ERROR: el id '{e['id']}' está repetido en dos archivos de notas.")
            nuevas[e["id"]] = e

    original = json.dumps(publicaciones, sort_keys=True)
    agregadas, actualizadas = [], []
    for e in nuevas.values():
        pos = next((i for i, p in enumerate(publicaciones)
                    if p.get("id") == e["id"] or p.get("githubUrl") == e["githubUrl"]), None)
        if pos is None:
            publicaciones.append(e)
            agregadas.append(e["id"])
        elif publicaciones[pos] != e:
            publicaciones[pos] = e
            actualizadas.append(e["id"])

    # Borrados: entradas de este repositorio cuyo HTML ya no existe
    existentes = {f.name for f in archivos}
    huerfanas = [p for p in publicaciones
                 if str(p.get("githubUrl", "")).startswith(RAW)
                 and unquote(p["githubUrl"][len(RAW):]) not in existentes]
    if len(huerfanas) > args.max_borrados:
        sys.exit(f"ERROR: habría que borrar {len(huerfanas)} entradas "
                 f"({', '.join(str(p.get('id')) for p in huerfanas)}); el máximo permitido por "
                 f"ejecución es {args.max_borrados}. No se toca nada. Revisá que no falten archivos.")
    borradas = [p.get("id") for p in huerfanas]
    if huerfanas:
        publicaciones = [p for p in publicaciones if not any(p is h for h in huerfanas)]

    if json.dumps(publicaciones, sort_keys=True) == original:
        print("Sin cambios en publicaciones.json.")
        return
    catalogo["publications"] = publicaciones
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalogo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Agregadas: {agregadas or '-'} | Actualizadas: {actualizadas or '-'} | Borradas: {borradas or '-'}")


if __name__ == "__main__":
    main()
