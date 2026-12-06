"""Opt-in local Sparky Launcher pack for Minecraft Java 1.21.11."""
from io import BytesIO
import json
import hashlib
import math
import os
from pathlib import Path
import tempfile
import zipfile

from PIL import Image, ImageDraw, ImageOps, ImageFont
from recovery_manager import _is_reparse

GAME_VERSION = "1.21.11"
PACK_NAME = "Sparky Visual.zip"
LEGACY_PACK_NAME = "Sparky resurspack.zip"
LEGACY_OFFICIAL_DIGESTS = frozenset({
    "46891c6c51aeca38d38e30f5ae56ed72252a40e627a9093c3d7812dacabbba26",
    "0629ac860965ebc13581c0bb375ae8f2098fc06f3e7acc4e0da0e6f9c1a1075c",
})
MAX_PACK_BYTES = 32 * 1024 * 1024
PACK_FORMAT = (75, 0)
PANORAMA_ROOT = "assets/minecraft/textures/gui/title/background/"
PANORAMA_SIZE = 512
WIDGET_ROOT = "assets/minecraft/textures/gui/sprites/widget/"
TITLE_ROOT = "assets/minecraft/textures/gui/title/"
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



def panorama_direction(face, u, v):
    """Cube faces 0–3 left to right, 4 above face 0, 5 below face 0."""
    return ((u,v,1),(1,v,-u),(-u,v,-1),(-1,v,u),(u,1,-v),(u,-1,v))[face]


def landscape_color(x, y, z):
    """Original icy mountain panorama with calm, seam-safe polar caps."""
    length = math.sqrt(x*x+y*y+z*z)
    el = y / length
    az = math.atan2(x, z)
    def mix(a,b,t):
        t=max(0.0,min(1.0,t))
        return tuple(round(i+(j-i)*t) for i,j in zip(a,b))
    # Avoid azimuth-driven radial streaks at the cube-map poles.
    if el > 0.88:
        return mix((213,238,251),(155,204,232),(el-0.88)/0.12)
    if el < -0.88:
        return mix((52,108,151),(154,205,232),(-el-0.88)/0.12)
    # Sky gradient, pale snowy atmosphere, three angular mountain ridges.
    far = 0.13 + 0.055*math.sin(az*5+0.6) + 0.065*abs(math.sin(az*7-0.8))
    mid = 0.025 + 0.085*abs(math.sin(az*4+1.5)) + 0.065*abs(math.sin(az*9))
    near = -0.07 + 0.06*abs(math.sin(az*6-1.1))
    if el > far:
        sky=mix((213,238,251),(93,164,215),(el-far)/(1-far))
        cloud=math.sin(az*9+el*21)+0.4*math.cos(az*17-el*8)
        if 0.38<el<0.7 and cloud>0.95:
            sky=mix(sky,(246,252,255),0.38)
        return sky
    if el > mid:
        snow=el > far-0.045
        return mix((126,172,209),(236,248,255),0.9 if snow else 0.35+0.18*math.sin(az*25))
    if el > near:
        snow=el > mid-0.035
        return mix((67,115,157),(224,243,251),0.92 if snow else 0.30+0.20*math.cos(az*21))
    # Ice lake at the foreground, with continuous faceted blue highlights.
    facet=math.sin(az*18+el*19)*math.cos(az*11-el*12)
    return mix((52,108,151),(194,233,249),0.40+0.22*facet+0.16*(-el))


def panorama_faces():
    # Pixel-art resolution, upsampled to uniform cube faces.
    resolution=128
    for face in range(6):
        im=Image.new("RGB",(resolution,resolution))
        im.putdata([landscape_color(*panorama_direction(
            face,2*x/(resolution-1)-1,1-2*y/(resolution-1)))
            for y in range(resolution) for x in range(resolution)])
        yield PANORAMA_ROOT+f"panorama_{face}.png",png(im.resize((PANORAMA_SIZE,PANORAMA_SIZE),Image.Resampling.NEAREST))



def mascot_art(size):
    """Use the existing project-owned launcher artwork, not a new character."""
    from config import resource_path
    with Image.open(resource_path("default_bg.png")) as source:
        image=source.convert("RGB")
        w,h=image.size
        # The approved mascot occupies the left-center of the original artwork.
        crop=image.crop((round(w*.15),round(h*.15),round(w*.65),round(h*.82)))
        return ImageOps.fit(crop,size,Image.Resampling.LANCZOS)


def mascot_badge(side):
    mask=Image.new("L",(side,side),0)
    ImageDraw.Draw(mask).rounded_rectangle((1,1,side-2,side-2),radius=side//5,fill=255)
    art=mascot_art((side,side)).convert("RGBA")
    art.putalpha(mask)
    return art


def branded_title():
    image=Image.new("RGBA",(1024,256))
    image.alpha_composite(mascot_badge(116),(48,4))
    d=ImageDraw.Draw(image)
    for label, y, size in (("SPARKY",0,91),("LAUNCHER",84,34)):
        font=ImageFont.load_default(size=size)
        d.text((188,y+4),label,font=font,fill="#24577D",stroke_width=5,stroke_fill="#143C60")
        d.text((188,y),label,font=font,fill="#E4F6FF",stroke_width=3,stroke_fill="#2D70A5")
    return png(image)


def loading_logo():
    # Minecraft's loading texture stores the two 512x256 horizontal halves
    # of the logo one above the other in a 512x512 atlas.
    wide=Image.new("RGBA",(1024,256))
    wide.alpha_composite(mascot_badge(196),(18,26))
    d=ImageDraw.Draw(wide)
    for label, y, size in (("SPARKY",10,116),("LAUNCHER",132,83)):
        font=ImageFont.load_default(size=size)
        d.text((246,y),label,font=font,fill="#FFFFFF",stroke_width=3,stroke_fill="#24577D")
    atlas=Image.new("RGBA",(512,512))
    atlas.paste(wide.crop((0,0,512,256)),(0,0))
    atlas.paste(wide.crop((512,0,1024,256)),(0,256))
    return png(atlas)


def panel_sprite(size, fill, border, mark=False):
    im=Image.new("RGBA",size)
    d=ImageDraw.Draw(im)
    w,h=size
    d.rectangle((0,0,w-1,h-1),fill=fill,outline="#183E5A")
    d.rectangle((1,1,w-2,h-2),outline=border)
    if mark:
        d.line([(4,h//2),(w//2-1,h-5),(w-4,4)],fill="#F4FBFF",width=3)
    return png(im)


def settings_sprites():
    base=(36,76,108,255)
    edge=(140,200,232,255)
    focus=(220,247,255,255)
    out={}
    out["slider.png"]=panel_sprite((200,20),base,edge)
    out["slider_handle.png"]=panel_sprite((8,20),(76,151,203,255),edge)
    out["slider_handle_highlighted.png"]=panel_sprite((8,20),(111,178,223,255),focus)
    out["text_field.png"]=panel_sprite((200,20),base,edge)
    out["text_field_highlighted.png"]=panel_sprite((200,20),base,focus)
    for selected in (False,True):
        for hovered in (False,True):
            name="checkbox"+("_selected" if selected else "")+("_highlighted" if hovered else "")+".png"
            out[name]=panel_sprite((20,20),(41,113,160,255) if selected else base,
                                   focus if hovered else edge,selected)
    return {WIDGET_ROOT+k:v for k,v in out.items()}


HUD_ROOT = "assets/minecraft/textures/gui/sprites/hud/"

def hud_sprites():
    """Original hotbar frame and selection; preserve item slot geometry."""
    bar=Image.new("RGBA",(182,22))
    d=ImageDraw.Draw(bar)
    d.rectangle((0,0,181,21),fill="#193C58",outline="#A4D9F1")
    for i in range(9):
        x=2+i*20
        d.rectangle((x,2,x+17,19),fill="#345F80",outline="#739FBD")
    selected=Image.new("RGBA",(24,23))
    d=ImageDraw.Draw(selected)
    d.rectangle((0,0,23,22),outline="#E4F6FF",width=2)
    d.rectangle((2,2,21,20),outline="#57A9DA")
    return {HUD_ROOT+"hotbar.png":png(bar),HUD_ROOT+"hotbar_selection.png":png(selected)}


CONTAINER_ROOT = "assets/minecraft/textures/gui/container/"

def container_sprites():
    """Preserve vanilla coordinates and transparent unused atlas area."""
    def panel(height, slots, extra=None):
        im=Image.new("RGBA",(256,256))
        d=ImageDraw.Draw(im)
        d.rounded_rectangle((0,0,175,height-1),radius=4,fill="#D9EDF8",outline="#315E80",width=2)
        d.line((5,2,170,2),fill="#F5FCFF")
        for x,y in slots:
            d.rectangle((x-1,y-1,x+16,y+16),fill="#96BCD3",outline="#416D8E")
            d.line((x,y+16,x+16,y+16),fill="#F1FAFF")
        if extra: extra(im,d)
        return png(im)
    def grid(x,y,cols,rows):
        return [(x+18*i,y+18*j) for j in range(rows) for i in range(cols)]
    def player(y):
        return grid(8,y,9,3)+grid(8,y+58,9,1)
    def inventory_extra(im,d):
        d.rectangle((25,7,74,76),fill="#294C66",outline="#789FB8")
        d.polygon([(135,33),(141,33),(141,29),(150,37),(141,45),(141,41),(135,41)],fill="#527D9A")
    def crafting_extra(im,d):
        d.polygon([(90,32),(99,32),(99,27),(111,35),(99,43),(99,38),(90,38)],fill="#527D9A")
    def chest_atlas():
        # Vanilla draws the top rows and the player section separately.
        im=Image.new("RGBA",(256,256))
        d=ImageDraw.Draw(im)
        d.rectangle((0,0,175,125),fill="#D9EDF8",outline="#315E80",width=2)
        d.rectangle((0,126,175,221),fill="#D9EDF8",outline="#315E80",width=2)
        for x,y in grid(8,18,9,6)+grid(8,140,9,3)+grid(8,198,9,1):
            d.rectangle((x-1,y-1,x+16,y+16),fill="#96BCD3",outline="#416D8E")
            d.line((x,y+16,x+16,y+16),fill="#F1FAFF")
        return png(im)
    # Keep complex layouts vanilla until their atlas geometry is verified.
    # Furnace family uses the standard 176x166 screen and 36 player slots.
    # Progress and flame overlays are separate vanilla sprites.
    furnace = panel(166, player(84)+[(56,17),(56,53),(116,35)])
    # The result slot has a larger frame; the item itself remains 16x16.
    with Image.open(BytesIO(furnace)) as source:
        im=source.convert("RGBA")
    d=ImageDraw.Draw(im)
    d.rectangle((111,30,136,55),fill="#96BCD3",outline="#416D8E")
    d.line((112,55,135,55),fill="#F1FAFF")
    furnace=png(im)
    return {
        CONTAINER_ROOT+"inventory.png":panel(166,player(84)+grid(8,8,1,4)+grid(98,18,2,2)+[(154,28),(77,62)],inventory_extra),
        CONTAINER_ROOT+"crafting_table.png":panel(166,player(84)+grid(30,17,3,3)+[(124,35)],crafting_extra),
        CONTAINER_ROOT+"generic_54.png":chest_atlas(),
        CONTAINER_ROOT+"furnace.png":furnace,
        CONTAINER_ROOT+"blast_furnace.png":furnace,
        CONTAINER_ROOT+"smoker.png":furnace,
    }

COMPLEX_GUI_NAMES = ("beacon.png", "anvil.png", "brewing_stand.png",
                     "smithing.png", "cartography_table.png", "grindstone.png",
                     "loom.png", "stonecutter.png", "hopper.png", "dispenser.png",
                     "enchanting_table.png", "horse.png", "villager.png")

def recolor_container(data):
    """Tint neutral pixels while retaining exact alpha, geometry and colored icons."""
    with Image.open(BytesIO(data)) as source:
        if not (1 <= source.width <= 1024 and 1 <= source.height <= 1024):
            raise ValueError("Unexpected container atlas dimensions")
        image = source.convert("RGBA")
    pixels = []
    read_pixels = getattr(image, "get_flattened_data", None)
    for r,g,b,a in (read_pixels() if read_pixels is not None else image.getdata()):
        if a and max(r,g,b)-min(r,g,b) <= 8:
            v = (r+g+b)//3
            # Preserve dark outlines and light highlights, with a cool blue tint.
            pixels.append((round(v*.88), min(255,round(v*.96+4)), min(255,round(v*1.04+12)), a))
        else:
            pixels.append((r,g,b,a))
    image.putdata(pixels)
    return png(image)

def local_container_sprites(game_dir):
    """Use only the selected instance's local vanilla client; no network or JAR writes."""
    selected=Path(game_dir)
    try:
        if _is_reparse(selected):
            return {}
        root=selected.resolve()
        jar=root
        for part in ("versions", GAME_VERSION, GAME_VERSION+".jar"):
            jar=jar/part
            if _is_reparse(jar):
                return {}
        if not jar.is_file() or not jar.resolve().is_relative_to(root):
            return {}
    except (OSError, RuntimeError):
        return {}
    entries={}
    try:
        archive = zipfile.ZipFile(jar)
    except (OSError, zipfile.BadZipFile):
        return {}
    with archive:
        from collections import Counter
        counts = Counter(archive.namelist())
        for name in COMPLEX_GUI_NAMES:
            path=CONTAINER_ROOT+name
            if counts[path] != 1:
                continue
            try:
                info=archive.getinfo(path)
            except KeyError:
                continue
            if info.file_size > 1024*1024:
                continue
            try:
                entries[path]=recolor_container(archive.read(info))
            except (ValueError, OSError, zipfile.BadZipFile, RuntimeError, Image.DecompressionBombError):
                continue
    return entries

def pack_entries(game_dir=None):
    metadata={"pack":{"description":"Sparky Visual",
                      "min_format":list(PACK_FORMAT),"max_format":list(PACK_FORMAT)}}
    entries={"pack.mcmeta":json.dumps(metadata,ensure_ascii=False).encode("utf-8"),
             "pack.png":png(mascot_badge(64)),
             TITLE_ROOT+"minecraft.png":branded_title(),
             TITLE_ROOT+"mojangstudios.png":loading_logo(),
             "assets/minecraft/texts/splashes.txt":(
                 "Sparky Launcher!\nStay frosty!\nA little spark of adventure!\n"
             ).encode("utf-8")}
    for name,palette in BUTTON_STATES.items():
        entries[WIDGET_ROOT+name]=button_texture(*palette)
    entries.update(settings_sprites())
    entries.update(hud_sprites())
    entries.update(container_sprites())
    if game_dir is not None:
        entries.update(local_container_sprites(game_dir))
    entries.update(panorama_faces())
    return entries


def preview_entries(game_dir=None):
    """Return branded artwork and generated GUI textures for a read-only launcher preview."""
    entries = {
        "pack.png": png(mascot_badge(64)),
        TITLE_ROOT+"minecraft.png": branded_title(),
        TITLE_ROOT+"mojangstudios.png": loading_logo(),
    }
    for name,palette in BUTTON_STATES.items():
        entries[WIDGET_ROOT+name]=button_texture(*palette)
    entries.update(settings_sprites())
    entries.update(hud_sprites())
    entries.update(container_sprites())
    if game_dir is not None:
        entries.update(local_container_sprites(game_dir))
    entries.update(panorama_faces())
    return dict(sorted(entries.items()))


def build_pack(game_dir=None):
    stream=BytesIO()
    with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(pack_entries(game_dir).items()):
            info=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,data)
    return stream.getvalue()


def read_existing_pack(path):
    """Bound memory use and refuse linked pack files."""
    path = Path(path)
    if _is_reparse(path.parent) or _is_reparse(path):
        raise ValueError("Небезопасный путь к файлу ресурспака.")
    with path.open("rb") as stream:
        data = stream.read(MAX_PACK_BYTES + 1)
    if len(data) > MAX_PACK_BYTES:
        raise ValueError("Существующий ресурспак слишком большой для безопасного обновления.")
    return data


def install_pack(game_dir, minecraft_version, *, expected_previous_sha256=None):
    """Install only into selected instance, never edit options or vanilla JAR."""
    target, _digest = install_pack_verified(
        game_dir, minecraft_version, expected_previous_sha256=expected_previous_sha256)
    return target


def install_pack_verified(game_dir, minecraft_version, *, expected_previous_sha256=None):
    """Return the installed path and digest of the bytes generated by Sparky."""

    if minecraft_version != GAME_VERSION:
        raise ValueError("Sparky Visual пока предназначен для Minecraft Java 1.21.11.")
    selected=Path(game_dir)
    if _is_reparse(selected):
        raise ValueError("Небезопасный путь к выбранной сборке.")
    root=selected.resolve()
    root.mkdir(parents=True,exist_ok=True)
    folder=root/"resourcepacks"
    if _is_reparse(folder):
        raise ValueError("Небезопасный путь к папке ресурспаков.")
    folder.mkdir(exist_ok=True)
    target=folder/PACK_NAME
    data=build_pack(root)
    generated_digest = hashlib.sha256(data).hexdigest()
    if _is_reparse(folder) or _is_reparse(target):
        raise ValueError("Небезопасный путь к файлу ресурспака.")
    previous = None
    if target.exists():
        if not target.is_file():
            raise FileExistsError("Путь ресурспака не является файлом.")
        previous = read_existing_pack(target)
        if previous == data:
            return target, generated_digest
        digest = hashlib.sha256(previous).hexdigest()
        if not expected_previous_sha256 or digest != expected_previous_sha256:
            raise FileExistsError("Файл Sparky Visual уже существует и отличается. Сначала сохраните его отдельно.")
        # Caller must supply a trusted previously recorded official digest.
        backup = folder / (PACK_NAME + "." + digest + ".bak")
        if _is_reparse(backup):
            raise ValueError("Небезопасный путь резервной копии.")
        try:
            with backup.open("xb") as f:
                f.write(previous); f.flush(); os.fsync(f.fileno())
        except FileExistsError:
            if _is_reparse(backup) or not backup.is_file() or read_existing_pack(backup) != previous:
                raise

    if _is_reparse(folder):
        raise ValueError("Папка ресурспаков изменилась во время обновления.")
    fd,temp=tempfile.mkstemp(prefix=".ice-pack-",suffix=".tmp",dir=folder)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        # Publish atomically without overwriting an existing user's file.
        if _is_reparse(folder) or _is_reparse(target):
            raise ValueError("Путь ресурспака изменился во время обновления.")
        if previous is None:
            os.link(temp,target)
        else:
            if read_existing_pack(target) != previous:
                raise FileExistsError("Ресурспак изменился во время обновления.")
            os.replace(temp,target)
    finally:
        Path(temp).unlink(missing_ok=True)
    return target, generated_digest
