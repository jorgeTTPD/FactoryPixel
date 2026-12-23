# FactoryPixel

Inventario de componentes pixel art + motor determinista para ensamblar animaciones en bucle (fondo de pantalla, hero web, ambientación) y renderizarlas a MP4 multi-resolución. Cada escena se declara en un `scene.json`: capas, componentes, parámetros, frames y salidas. El render es por código (NumPy + Pillow) y la codificación con FFmpeg.

Escena incluida: **`noche-luna`** — bucle perfecto de 4.8 s (48 frames a 10 fps), 540×648 nativo con salidas ×2, ×4 y ×7 (3780×4536, ~4K en 5:6).

```
components/   inventario reutilizable (cada uno con manifest.json + preview.png)
engine/       motor: core, renderers, scene, encode, mods (beard)
scenes/       escenas ensambladas (scene.json)
tools/        render_scene.py, make_previews.py
```

## Uso local

Requisitos: Python 3.9+, `numpy`, `pillow`, `ffmpeg` en el `PATH`.

```bash
pip install -r requirements.txt

# Render completo: frames + MP4 + hojas de control + informe de costura
python tools/render_scene.py noche-luna --out out

# Solo ciertos tamaños
python tools/render_scene.py noche-luna --sizes 540x648,2160x2592

# Solo frames PNG / solo verificar frames existentes
python tools/render_scene.py noche-luna --frames
python tools/render_scene.py noche-luna --check-only

# Regenerar preview.png de componentes y escenas
python tools/make_previews.py

# Convertir una imagen cualquiera a pixel art (opcional: paleta, quitar fondo, upscale de vista)
python tools/pixelize.py foto.jpg -o out/pixel.png --height 160 --colors 16
python tools/pixelize.py sprite.png -o out/sprite_px.png --remove-bg --palette "#05070f,#1b2c5e,#507db8,#e9effc"

# Importar pixel art externo como componente (sprite, hoja de sprites, máscara o fondo)
python tools/import_sprite.py hero.png --component characters/hero --pos 210,520 --key hero
python tools/import_sprite.py sheet.png --component characters/hero --grid 4x3 --pos 180,500
python tools/import_sprite.py frames/ --component flora/grass-2 --type mask --canvas 540,960
python tools/import_sprite.py bg.png --component skies/sky-2 --type image
```

Salida en `out/<escena>/`:

| Archivo | Contenido |
|---|---|
| `frames/f_000.png …` | frames nativos a 10 fps |
| `<escena>_<WxH>.mp4` | H.264 yuv420p, `+faststart`, escalado vecino más cercano |
| `sheet_loop.png` | hoja de control con 6 frames repartidos |
| `sheet_seam.png` | tira de la costura (últimos 4 frames + primeros 4) |
| `report.txt` / `report.json` | diff de costura 47→0 frente a los saltos consecutivos, `ok` |

## Escena `noche-luna`

`scenes/noche-luna/scene.json`: lienzo 540×960, `crop_top` 312 → 540×648, 48 frames, T=4.8 s, 10 fps. Salidas: `540x648@10`, `1080x1296@30`, `2160x2592@30`, `3780x4536@30` (×7).

Orden de capas:

1. `skies/night-gradient` — cielo en 15 bandas
2. `fx/moon-halo` — halo en 7 anillos + 4 franjas de bruma
3. `celestial/stars-night` — estrellas con parpadeo de ciclos enteros
4. `clouds/night-clouds` — 7 nubes en bloques de 3 px con vaivén
5. `celestial/moon-night` — luna con bandas y 9 cráteres
6. `clouds/moon-wisps` — 2 nubes finas cruzan la luna
7. `characters/person-cap` — sprite de 48 frames, modificador `beard`
8. `flora/grass-wind` — máscara de hierba de 48 frames

## Inventario (`components/`)

| Componente | Tipo | Notas |
|---|---|---|
| `skies/night-gradient` | `sky.bands` | bandas con interpolación vertical |
| `fx/moon-halo` | `fx.rings` | anillos y franjas rectangulares aditivas |
| `celestial/stars-night` | `celestial.stars` | semilla fija, tamaños 1/2/3 px, 4 niveles de color |
| `celestial/moon-night` | `celestial.moon` | disco rasterizado con bandas y cráteres |
| `clouds/night-clouds` | `cloud.bank` | elipses sobre rejilla de bloques `blk` px, brillo/sombra por fila |
| `clouds/moon-wisps` | `cloud.bank` | igual, pensado para ir delante de la luna |
| `characters/person-cap` | `sprite.strip` | `sprites.npz` (48×262×102 RGBA) + `box`; mods: `beard` |
| `flora/grass-wind` | `mask.strip` | `sprites.npz`, máscara booleana por frame |

Además, `tools/import_sprite.py` crea componentes de tipo `sprite.strip`, `mask.strip` o `image.file` directamente desde PNG/hojas de sprites, y `tools/pixelize.py` convierte fotos o ilustraciones a pixel art (reducción + paleta + alfa binario).

Cada componente tiene `manifest.json` (`id`, `type`, `title`, `license`, `author`, `params`, `preview`) y `preview.png`. Los `params` del manifest se pueden sobrescribir en la capa de la escena.

### Renderers

- `sky.bands` / `fx.rings` / `image.file` → fase **static** por defecto: se pintan una vez sobre base float y se redondean (`image.file` acepta `phase`: `static`/`dynamic`/`overlay`).
- `celestial.moon` / `celestial.stars` / `cloud.bank` → fase **dynamic**: se pintan por frame sobre float y se redondea antes de los overlays.
- `sprite.strip` / `mask.strip` → fase **overlay**: se aplican sobre el frame uint8 final.

### Bucle perfecto

Las animaciones usan ciclos enteros por bucle (`k` entero en senos) o periódicos por frame (`i % 48` en sprites/máscaras), así que el frame 47 empalma con el 0.

## Añadir un componente o escena

1. Crea `components/<grupo>/<id>/` con `manifest.json` (y `sprites.npz`/PNG si aplica).
2. Si hace falta un renderer nuevo, añádelo a `RENDERERS` en `engine/renderers.py`.
3. Crea `scenes/<nombre>/scene.json` con `canvas`, `crop_top`, `frames`, `T`, `fps`, `outputs` y `layers`.
4. Renderiza y sube `preview.png` con `tools/make_previews.py`.

## GitHub Actions

`.github/workflows/render.yml` se lanza a mano (**Actions → render-scene → Run workflow**) con:

- `scene`: carpeta bajo `scenes/` (por defecto `noche-luna`)
- `sizes`: lista `WxH` separada por comas
- `frames_only`: solo PNG

También se ejecuta en `push` a `main` que toque escenas, componentes, motor o tools. Sube como artefacto los MP4, hojas de control, informe y frames. En un repo público los minutos de Actions son gratis e ilimitados.

## Licencias

- Código (`engine/`, `tools/`): MIT (ver `LICENSE`).
- Assets de `components/`: CC0 1.0 salvo indicación en el manifest.
