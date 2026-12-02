#!/usr/bin/env python3
"""Make ready-to-upload copies of a game media folder for the Xsolla Launcher (needs Pillow, never upscales, never touches the originals).

Usage: python3 media_adapt.py --dir <media-folder> [--out <dir>] [--install-pillow]
Reads  cover.png|jpg, icon.png, logo.png, screenshots/*   (see media_check.py)
Writes <out> (default <media>/ready):
  launcher_background_1920x1080.jpg   Game page customization > Background image
  game_logo.png                       Game page customization > Game logos (transparent PNG, at most 1280 px wide)
  content_tile_1120x630.jpg           Content > News / Image / Video / Link tile
  content_image_1920x1080.jpg         Content > highlighted image / popup image
  icon_256x256.png                    Settings > UI customization > Icons > App icons
  screenshots/shot_N_1920x1080.jpg    Steam, itch.io, Web Shop gallery, organizer ZIP (each at most 3 MB)
Prints "MADE|SKIP|NOTE ..." lines and "ADAPT_RESULT: OK|PARTIAL|NONE" (or NEED_PILLOW, exit 2). A picture smaller than the target is skipped, never stretched.
"""
import argparse, os, subprocess, sys

IMG = ('.png', '.jpg', '.jpeg')
made = []
skipped = []


def load_pillow(install):
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        if not install:
            return False
    for extra in ([], ['--break-system-packages']):
        r = subprocess.run([sys.executable, '-m', 'pip', 'install', '--user', '--quiet', 'pillow'] + extra,
                           capture_output=True, text=True)
        if r.returncode == 0:
            break
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def find(d, stem):
    for ext in IMG:
        p = os.path.join(d, stem + ext)
        if os.path.isfile(p):
            return p
    return None


def flat(im):
    from PIL import Image
    if im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (20, 29, 31))
        bg.paste(im, mask=im.split()[3])
        return bg
    return im.convert('RGB')


def crop_to(im, w, h):
    """Centre-crop to the ratio w:h, then downscale to w x h. Returns None if the source is too small."""
    from PIL import Image
    if im.width < w or im.height < h:
        return None
    r = w / h
    cw, ch = (im.width, round(im.width / r)) if im.width / im.height < r else (round(im.height * r), im.height)
    x, y = (im.width - cw) // 2, (im.height - ch) // 2
    return im.crop((x, y, x + cw, y + ch)).resize((w, h), Image.LANCZOS)


def save_jpg(im, path, limit_mb=None):
    q = 90
    while True:
        im.save(path, 'JPEG', quality=q, optimize=True)
        if limit_mb is None or os.path.getsize(path) <= limit_mb * 1048576 or q <= 60:
            return
        q -= 10


def report(path, im):
    made.append(path)
    print('MADE %s (%dx%d, %.2f MB)' % (os.path.relpath(path, OUT), im.width, im.height, os.path.getsize(path) / 1048576.0))


def skip(item, why):
    skipped.append(item)
    print('SKIP %s: %s' % (item, why))


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--out')
    ap.add_argument('--install-pillow', action='store_true', help='pip install --user pillow if it is missing (ask the user first)')
    a = ap.parse_args()
    if not load_pillow(a.install_pillow):
        print('NEED_PILLOW: Pillow is not installed. Ask the user, then rerun with --install-pillow (or: python3 -m pip install --user pillow).')
        sys.exit(2)
    from PIL import Image
    d = a.dir
    if not os.path.isdir(d):
        print('ADAPT_RESULT: NONE (folder not found: %s)' % d)
        return
    OUT = a.out or os.path.join(d, 'ready')
    os.makedirs(os.path.join(OUT, 'screenshots'), exist_ok=True)

    cover = find(d, 'cover')
    if cover:
        im = flat(Image.open(cover))
        for name, w, h in (('launcher_background_1920x1080.jpg', 1920, 1080), ('content_image_1920x1080.jpg', 1920, 1080), ('content_tile_1120x630.jpg', 1120, 630)):
            out = crop_to(im, w, h)
            if out is None:
                skip(name, 'cover is %dx%d, smaller than %dx%d; a larger source is needed' % (im.width, im.height, w, h))
            else:
                p = os.path.join(OUT, name)
                save_jpg(out, p)
                report(p, out)
    else:
        skip('cover-based files', 'cover.png or cover.jpg not found')

    logo = find(d, 'logo')
    if logo:
        im = Image.open(logo)
        im = im.convert('RGBA')
        if not logo.lower().endswith('.png') or im.getchannel('A').getextrema()[0] == 255:
            print('NOTE game_logo: the source has no transparent background; export the logo as a PNG with transparency for the best result')
        if im.width > 1280:
            im = im.resize((1280, round(im.height * 1280 / im.width)), Image.LANCZOS)
        p = os.path.join(OUT, 'game_logo.png')
        im.save(p, 'PNG', optimize=True)
        report(p, im)
    else:
        skip('game_logo.png', 'logo.png not found')

    icon = find(d, 'icon')
    src = None
    if icon:
        src = Image.open(icon).convert('RGBA')
        if src.width != src.height:
            side = min(src.width, src.height)
            x, y = (src.width - side) // 2, (src.height - side) // 2
            src = src.crop((x, y, x + side, y + side))
            print('NOTE icon_256x256: icon.png is not square, so the centre square was used')
    elif logo:
        lg = Image.open(logo).convert('RGBA')
        side = max(lg.size)
        src = Image.new('RGBA', (side, side), (0, 0, 0, 0))
        src.paste(lg, ((side - lg.width) // 2, (side - lg.height) // 2))
        print('NOTE icon_256x256: no icon.png, so the logo was centred on a transparent square')
    if src is not None:
        if src.width < 256:
            skip('icon_256x256.png', 'source is %d px, smaller than 256' % src.width)
        else:
            im = src.resize((256, 256), Image.LANCZOS)
            p = os.path.join(OUT, 'icon_256x256.png')
            im.save(p, 'PNG', optimize=True)
            report(p, im)
    else:
        skip('icon_256x256.png', 'icon.png and logo.png not found')

    sd = os.path.join(d, 'screenshots')
    shots = sorted(f for f in os.listdir(sd) if f.lower().endswith(IMG)) if os.path.isdir(sd) else []
    if not shots:
        skip('screenshots', 'screenshots/ is empty or missing')
    for n, f in enumerate(shots, 1):
        out = crop_to(flat(Image.open(os.path.join(sd, f))), 1920, 1080)
        if out is None:
            skip('screenshots/' + f, 'smaller than 1920x1080; take it again at a larger size')
            continue
        p = os.path.join(OUT, 'screenshots', 'shot_%d_1920x1080.jpg' % n)
        save_jpg(out, p, limit_mb=3)
        report(p, out)

    print('NOTE The Xsolla docs give no sizes for Launcher background and game logos; compare with the hint in the upload form (Game page customization).')
    print('ADAPT_RESULT: %s (made %d, skipped %d) -> %s' % ('NONE' if not made else 'PARTIAL' if skipped else 'OK', len(made), len(skipped), OUT))


OUT = ''
main()
