#!/usr/bin/env python3
"""Check a game media folder against the Xsolla Launcher / platform requirements (stdlib only, advisory).

Usage: python3 media_check.py --dir <media-folder>
Expected layout (same as the organizer ZIP):
  cover.png|jpg   landscape key art, 16:9, 1920x1080 or larger
  icon.png        square, 256x256 or larger
  logo.png        game logo on a transparent background, 1280 px wide recommended
  screenshots/    5+ gameplay screenshots, 16:9, 1920x1080 or larger
  README.txt      description, genre, trailer link, system requirements
Prints "OK|WARN|MISSING <item>: <message>" lines and a final "MEDIA_RESULT: OK|WARNINGS|MISSING". Always exits 0.
"""
import argparse, os, struct, sys

IMG = ('.png', '.jpg', '.jpeg')


def size_png(b):
    if b[:8] != b'\x89PNG\r\n\x1a\n' or b[12:16] != b'IHDR':
        return None
    w, h = struct.unpack('>II', b[16:24])
    ctype = b[25]
    alpha = ctype in (4, 6) or b'tRNS' in b[:4096]
    return w, h, alpha


def size_jpg(b):
    if b[:2] != b'\xff\xd8':
        return None
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        ln = struct.unpack('>H', b[i + 2:i + 4])[0]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack('>HH', b[i + 5:i + 9])
            return w, h, False
        i += 2 + ln
    return None


def info(path):
    try:
        with open(path, 'rb') as f:
            head = f.read(1 << 20)
        return size_png(head) or size_jpg(head)
    except OSError:
        return None


def find(d, stem):
    for ext in IMG:
        p = os.path.join(d, stem + ext)
        if os.path.isfile(p):
            return p
    return None


res = {'bad': 0, 'warn': 0}


def out(level, item, msg):
    print('%s %s: %s' % (level, item, msg))
    if level == 'MISSING':
        res['bad'] += 1
    elif level == 'WARN':
        res['warn'] += 1


def ratio_ok(w, h, rw, rh, tol=0.03):
    return abs(w / h - rw / rh) <= tol * rw / rh


def mb(p):
    return os.path.getsize(p) / 1048576.0


def check_wide(item, p, minw, minh):
    i = info(p)
    if not i:
        return out('WARN', item, '%s is not a readable PNG or JPG' % os.path.basename(p))
    w, h, _ = i
    msgs = []
    if w < minw or h < minh:
        msgs.append('%dx%d is smaller than %dx%d' % (w, h, minw, minh))
    if not ratio_ok(w, h, 16, 9):
        msgs.append('ratio %.2f:1 is not 16:9' % (w / h))
    if mb(p) > 10:
        msgs.append('%.1f MB is over 10 MB (Site Builder limit)' % mb(p))
    if msgs:
        out('WARN', item, '%s: %s' % (os.path.basename(p), '; '.join(msgs)))
    else:
        out('OK', item, '%s %dx%d' % (os.path.basename(p), w, h))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    d = ap.parse_args().dir
    if not os.path.isdir(d):
        print('MISSING media-folder: %s not found' % d)
        print('MEDIA_RESULT: MISSING')
        return
    p = find(d, 'cover')
    if p:
        check_wide('cover', p, 1920, 1080)
    else:
        out('MISSING', 'cover', 'cover.png or cover.jpg not found (landscape 16:9, 1920x1080 or larger)')
    p = find(d, 'icon')
    if p:
        i = info(p)
        if not i:
            out('WARN', 'icon', 'not a readable PNG or JPG')
        else:
            w, h, _ = i
            m = []
            if w != h:
                m.append('%dx%d is not square' % (w, h))
            if min(w, h) < 256:
                m.append('smaller than 256x256')
            out('WARN' if m else 'OK', 'icon', '%s %dx%d%s' % (os.path.basename(p), w, h, ' (' + '; '.join(m) + ')' if m else ''))
    else:
        out('WARN', 'icon', 'icon.png not found (square, 256x256 or larger); optional')
    p = find(d, 'logo')
    if p:
        i = info(p)
        if not i:
            out('WARN', 'logo', 'not a readable PNG or JPG')
        else:
            w, h, alpha = i
            m = []
            if not p.lower().endswith('.png') or not alpha:
                m.append('use a PNG with a transparent background')
            if w < 1280:
                m.append('%d px wide, 1280 recommended' % w)
            out('WARN' if m else 'OK', 'logo', '%s %dx%d%s' % (os.path.basename(p), w, h, ' (' + '; '.join(m) + ')' if m else ''))
    else:
        out('WARN', 'logo', 'logo.png not found (transparent PNG, 1280 px wide); optional')
    sd = os.path.join(d, 'screenshots')
    shots = sorted(os.path.join(sd, f) for f in os.listdir(sd) if f.lower().endswith(IMG)) if os.path.isdir(sd) else []
    if not shots:
        out('MISSING', 'screenshots', 'screenshots/ is empty or missing (5 gameplay screenshots, 16:9, 1920x1080 or larger)')
    else:
        if len(shots) < 5:
            out('WARN', 'screenshots', '%d found, 5 recommended (Steam requires 5)' % len(shots))
        for s in shots:
            check_wide('screenshot', s, 1920, 1080)
            if mb(s) > 3:
                out('WARN', 'screenshot', '%s is %.1f MB, itch.io accepts up to 3 MB each' % (os.path.basename(s), mb(s)))
    if os.path.isfile(os.path.join(d, 'README.txt')):
        out('OK', 'README.txt', 'found')
    else:
        out('WARN', 'README.txt', 'not found (description, genre, trailer link, system requirements)')
    print('MEDIA_RESULT: %s' % ('MISSING' if res['bad'] else 'WARNINGS' if res['warn'] else 'OK'))


main()
