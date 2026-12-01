#!/usr/bin/env python3
"""Actualiza los bloques dinamicos del README del perfil.

Bloques (entre marcadores HTML):
  RANDOM -> mensaje aleatorio
  REPOS  -> tarjetas de repos destacados
  WAIFU  -> imagenes aleatorias (solo categorias SFW de waifu.pics)

Los fallos de red NO rompen el workflow, pero se muestran como avisos
(::warning::) en la pestana Actions y se conserva el contenido anterior.
"""
import html
import json
import os
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

README = "README.md"
EMOJI = "https://fonts.gstatic.com/s/e/notoemoji/latest/{}/512.gif"
ICONS = ["1f338", "1f525", "2728", "1f409", "1f496", "26a1", "1f365", "1f680"]
MESSAGES = [
    "El poder de la amistad también compila a la primera.",
    "Plot twist: el bug estaba en el kernel.",
    "No es un bug, es un arco de desarrollo de personaje.",
    "Nakama primero, commits después.",
    "Hoy toca entrenar: un commit más y subo de nivel.",
    "Los mejores kernels se compilan con determinación.",
    "Si el build falla, es solo el episodio de relleno.",
    "Material You: porque hasta las apps merecen un glow up.",
    "Senpai, mira mi pull request.",
    "Un dev otaku nunca se rinde: ejecuta git push de nuevo.",
    "El código limpio es el verdadero final feliz.",
    "Reencarné como dev de Android y ahora tengo Compose.",
    "Dattebayo: Gradle sync terminado.",
    "Mi IDE tiene más temas que un opening de shonen.",
    "Refactorizar es mi técnica secreta.",
    "Power level: over 9000 commits.",
    "Cada línea de código es un paso hacia el siguiente arco.",
    "Debuggear de madrugada: arco de entrenamiento activado.",
]
WAIFU_CATEGORIES = ["waifu", "neko", "shinobu", "megumin", "smile", "happy", "wave", "dance"]
WAIFU_HOST = "i.waifu.pics"


def warn(msg):
    print(f"::warning::{msg}")


def replace_block(text, name, content):
    pattern = re.compile(rf"<!--{name}_START-->.*?<!--{name}_END-->", re.S)
    if not pattern.search(text):
        warn(f"Faltan los marcadores <!--{name}_START--> / <!--{name}_END--> en {README}")
        return text
    block = f"<!--{name}_START-->\n{content}\n<!--{name}_END-->"
    return pattern.sub(lambda _m: block, text, count=1)


def http_json(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def random_message(text):
    img = f'<img src="{EMOJI.format(random.choice(ICONS))}" width="24" align="center" alt=""/>'
    content = f"{img} **{random.choice(MESSAGES)}** {img}"
    return replace_block(text, "RANDOM", content)


def featured_repos(text):
    owner = os.environ.get("OWNER", "")
    if not owner:
        warn("Falta la variable OWNER; no se actualizan los repos destacados")
        return text
    count = int(os.environ.get("REPO_COUNT", "4"))
    mode = os.environ.get("REPO_MODE", "recent")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-readme-updater",
    }
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    try:
        repos = http_json(
            f"https://api.github.com/users/{owner}/repos?per_page=100&type=owner&sort=pushed",
            headers,
        )
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        warn(f"No se pudieron leer los repos de {owner}: {e}")
        return text

    repos = [
        r for r in repos
        if not r.get("fork") and not r.get("archived") and r["name"].lower() != owner.lower()
    ]
    if mode == "stars":
        repos.sort(key=lambda r: (r["stargazers_count"], r["pushed_at"] or ""), reverse=True)
    else:
        repos.sort(key=lambda r: r["pushed_at"] or "", reverse=True)
    repos = repos[:count]
    if not repos:
        warn("No hay repos que mostrar; se conserva el bloque anterior")
        return text

    style = (
        "theme=react&hide_border=true&border_radius=22&bg_color=1a1110"
        "&title_color=ffb4a9&icon_color=dc0000&text_color=e7bdb7"
    )
    cards = "\n".join(
        f'<a href="https://github.com/{owner}/{r["name"]}">'
        f'<img src="https://github-readme-stats.vercel.app/api/pin/?username={owner}&repo={r["name"]}&{style}" '
        f'alt="{html.escape(r["name"])}"/></a>'
        for r in repos
    )
    return replace_block(text, "REPOS", cards)


def waifus(text):
    count = int(os.environ.get("WAIFU_COUNT", "3"))
    urls = []
    for cat in random.sample(WAIFU_CATEGORIES, count):
        try:
            data = http_json(
                f"https://api.waifu.pics/sfw/{cat}",
                {"User-Agent": "Mozilla/5.0"},
                timeout=15,
            )
            url = data["url"]
            # Solo aceptamos https y el host esperado (se inyecta en HTML).
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme != "https" or parsed.hostname != WAIFU_HOST:
                raise ValueError(f"URL inesperada: {url}")
            urls.append(url)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as e:
            warn(f"waifu.pics ({cat}) falló: {e}")
    if len(urls) != count:
        warn(f"Solo se obtuvieron {len(urls)}/{count} imágenes; se conservan las anteriores")
        return text
    imgs = "\n".join(
        f'<img src="{html.escape(u, quote=True)}" height="240" alt="Imagen aleatoria"/>' for u in urls
    )
    return replace_block(text, "WAIFU", imgs)


def main():
    with open(README, encoding="utf-8") as f:
        original = f.read()
    text = original
    for step in (random_message, featured_repos, waifus):
        text = step(text)
    if text != original:
        with open(README, "w", encoding="utf-8") as f:
            f.write(text)
        print("README actualizado")
    else:
        print("Sin cambios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
