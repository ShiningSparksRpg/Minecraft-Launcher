"""Opt-in local Sparky Ice Edition pack for Minecraft Java 1.21.11."""
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import zipfile

from PIL import Image, ImageDraw

GAME_VERSION = "1.21.11"
PACK_NAME = "Sparky-Ice-Edition-1.21.11.zip"
PACK_FORMAT = (75, 0)
WIDGET_ROOT = "assets/minecraft/textures/gui/sprites/widget/"
BUTTON_STATES = {
    "button.png": ((37, 85, 123), (52, 104, 143), (152, 211, 240)),
    "button_highlighted.png": ((35, 91, 135), (55, 116, 164), (210, 241, 255)),
    "button_disabled.png": ((48, 65, 81), (60, 77, 93), (104, 132, 150)),
}


def png(image):
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def button_texture(top, bottom, edge):
    # Draw original, crisp pixel-art textures; no vanilla asset redistribution.
    image = Image.new("RGBA", (200, 20))
    draw = ImageDraw.Draw(image)
    for y in range(2, 18):
        t = (y - 2) / 15
        rgb = tuple(round(a + (b-a)*t) for a,b in zip(top,bottom))
        draw.line((2, y, 197, y), fill=rgb+(255,))
    draw.rectangle((1, 1, 198, 18), outline=(22, 53, 78, 255))
    draw.line((2, 1, 197, 1), fill=edge+(255,))
    draw.line((1, 2, 1, 17), fill=edge+(255,))
    draw.line((2, 18, 197, 18), fill=(19, 48, 72, 255))
    draw.line((198, 2, 198, 17), fill=(19, 48, 72, 255))
    return png(image)


def pack_icon():
    image = Image.new("RGBA",(64,64),(25,65,101,255))
    d=ImageDraw.Draw(image)
    d.rectangle((3,3,60,60),outline=(147,207,238,255),width=2)
    d.polygon([(32,8),(53,32),(32,56),(11,32)],fill=(152,219,249,255))
    d.polygon([(32,13),(32,51),(16,32)],fill=(218,244,255,255))
    d.polygon([(32,13),(48,32),(32,51)],fill=(76,155,205,255))
    return png(image)


def pack_entries():
    metadata={"pack":{"description":"Sparky Ice Edition | icy blue menu",
                      "min_format":list(PACK_FORMAT),"max_format":list(PACK_FORMAT)}}
    entries={"pack.mcmeta":json.dumps(metadata,ensure_ascii=False).encode("utf-8"),
             "pack.png":pack_icon(),
             "assets/minecraft/texts/splashes.txt":(
                 "Sparky Ice Edition!\nStay frosty!\nA little spark of adventure!\n"
             ).encode("utf-8")}
    for name,palette in BUTTON_STATES.items():
        entries[WIDGET_ROOT+name]=button_texture(*palette)
    return entries


def build_pack():
    stream=BytesIO()
    with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(pack_entries().items()):
            info=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,data)
    return stream.getvalue()


def install_pack(game_dir, minecraft_version):
    """Install only into selected instance, never edit options or vanilla JAR."""
    if minecraft_version != GAME_VERSION:
        raise ValueError("Sparky Ice Edition пока предназначен для Minecraft Java 1.21.11.")
    root=Path(game_dir).resolve()
    root.mkdir(parents=True,exist_ok=True)
    folder=root/"resourcepacks"
    if folder.is_symlink():
        raise ValueError("Небезопасный путь к папке ресурспаков.")
    folder.mkdir(exist_ok=True)
    target=folder/PACK_NAME
    data=build_pack()
    if target.is_symlink():
        raise ValueError("Небезопасный путь к файлу ресурспака.")
    if target.exists():
        if target.is_file() and target.read_bytes()==data:
            return target
        raise FileExistsError("Файл Sparky Ice Edition уже существует и отличается. Сначала сохраните его отдельно.")
    fd,temp=tempfile.mkstemp(prefix=".ice-pack-",suffix=".tmp",dir=folder)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        # Publish atomically without overwriting an existing user's file.
        os.link(temp,target)
    finally:
        Path(temp).unlink(missing_ok=True)
    return target
