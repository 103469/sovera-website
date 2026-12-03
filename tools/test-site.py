#!/usr/bin/env python3
"""Test alle pagina's van de Sovera-site op veel schermformaten.

Gebruik (vanuit de repo-map):
    python3 tools/test-site.py                 # alle pagina's
    python3 tools/test-site.py demos/barbershop.html index.html

Controleert per pagina en per schermformaat:
  - breder dan het scherm (horizontaal scrollen)
  - tekst/knoppen die buiten beeld lopen
  - tekst die over andere tekst heen valt (ook onder logo/menu)
  - knoppen en links die te klein zijn om aan te tikken (< 40px)
  - kapotte afbeeldingen, JavaScript-fouten, interne links die nergens heen gaan
En maakt screenshots: eerste scherm op elk formaat + hele pagina op telefoon en desktop.
Uitvoer: tools/test-uitvoer/ (staat in .gitignore)
"""
import sys, os, re, json, glob, subprocess, socket, time, datetime
from urllib.parse import urlparse, unquote
from playwright.sync_api import sync_playwright
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'tools', 'test-uitvoer')
PORT = 8799

# (naam, breedte, hoogte, telefoon?)
SIZES = [
    ('320x568 klein', 320, 568, True),
    ('360x640 Android', 360, 640, True),
    ('375x667 iPhone SE', 375, 667, True),
    ('390x844 iPhone', 390, 844, True),
    ('412x700 app-browser', 412, 700, True),   # Instagram/WhatsApp/Google-app: laag scherm
    ('412x915 Samsung', 412, 915, True),
    ('768x1024 tablet', 768, 1024, True),
    ('1024x768 laptop', 1024, 768, False),
    ('1440x900 desktop', 1440, 900, False),
]

SKIP = {'demos/snackbar.html', 'googlea7ac4c6ec2645795.html'}


def pages_from_args():
    if len(sys.argv) > 1:
        return sys.argv[1:]
    files = ['index.html', 'privacy.html', 'voorwaarden.html', '404.html']
    files += sorted(glob.glob('branches/*.html', root_dir=ROOT))
    files += sorted(glob.glob('demos/*.html', root_dir=ROOT))
    files += sorted(glob.glob('voorbeeld/**/*.html', root_dir=ROOT, recursive=True))
    return [f for f in files if f not in SKIP and os.path.exists(os.path.join(ROOT, f))]


CHECK_JS = r"""
() => {
  const W = innerWidth, res = {wide: document.documentElement.scrollWidth - W, out: [], overlap: [], small: [], imgs: [], links: []};
  const vis = e => {
    if (e.closest('details:not([open])') && !e.closest('summary')) return false;
    if (e.closest('[hidden],[aria-hidden=true] svg,.skip,.skip-link,.sr-only,.visually-hidden')) return false;
    for (let n = e; n && n !== document.body; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return false;
      if (n !== e && (cs.overflow === 'hidden' || cs.overflowX === 'hidden' || cs.overflowX === 'auto')) {
        // inhoud die bewust wordt afgesneden of scrollt (carrousel, foto-uitsnede) telt niet als buiten beeld
        n.__clip = true;
      }
    }
    return true;
  };
  const fixedOf = e => { for (let n = e; n && n !== document.body; n = n.parentElement) { if (getComputedStyle(n).position === 'fixed') return n; } return null; };
  const label = e => (e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/)[0] : '') + ' "' + (e.textContent || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 40) + '"');
  // tekstblokjes: elementen met eigen tekst
  const texts = [];
  document.querySelectorAll('body *').forEach(e => {
    if (['SCRIPT', 'STYLE', 'svg', 'NOSCRIPT', 'OPTION', 'TEMPLATE'].includes(e.tagName)) return;
    const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) return;
    if (!vis(e)) return;
    const rects = [...e.getClientRects()].filter(r => r.width > 1 && r.height > 1);
    if (!rects.length) return;
    // buiten beeld?
    let clipped = false; for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) { if (n.__clip) { clipped = true; break; } }
    const fx = fixedOf(e);
    if (!clipped && !fx && rects.some(r => r.right > W + 1 || r.left < -1)) res.out.push(label(e));
    // per tekstregel, zodat woorden op twee regels geen valse overlap geven
    const range = document.createRange();
    [...e.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim()).forEach(n => {
      range.selectNodeContents(n);
      [...range.getClientRects()].filter(r => r.width > 2 && r.height > 2).forEach(r => texts.push({e, r, fx}));
    });
  });
  // overlap van tekst met andere tekst (zelfde laag: allebei vast of allebei niet vast)
  const seen = new Set();
  for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
    const a = texts[i], b = texts[j];
    if (a.e === b.e || a.e.contains(b.e) || b.e.contains(a.e)) continue;
    if (!!a.fx !== !!b.fx) continue;
    const ox = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
    const oy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
    if (ox > 3 && oy > Math.min(a.r.height, b.r.height) * 0.3) {
      const k = label(a.e) + ' <> ' + label(b.e);
      if (!seen.has(k)) { seen.add(k); res.overlap.push(k); }
    }
  }
  // te kleine tikdoelen (niet in lopende tekst)
  document.querySelectorAll('a[href],button,input:not([type=hidden]),select,summary,[role=button]').forEach(e => {
    if (!vis(e)) return;
    const r = e.getBoundingClientRect(); if (!r.width) return;
    const inText = e.tagName === 'A' && e.closest('p,li,dd,small') && !e.matches('.btn,.b,.pill,[class*=btn]');
    if (e.type === 'checkbox' || e.type === 'radio') return;
    if (!inText && r.height < 40) res.small.push(label(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  });
  document.querySelectorAll('img').forEach(i => { if (i.complete && i.naturalWidth === 0 && vis(i)) res.imgs.push(i.getAttribute('src')); });
  document.querySelectorAll('a[href]').forEach(a => res.links.push(a.getAttribute('href')));
  return res;
}
"""


def server():
    s = socket.socket()
    if s.connect_ex(('127.0.0.1', PORT)) == 0:
        s.close(); return None
    s.close()
    p = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1); return p


def link_ok(page, href):
    if not href or href.startswith(('#', 'tel:', 'mailto:', 'http', 'javascript:', 'blob:', 'data:', 'sms:', 'whatsapp:')):
        return True
    path = unquote(urlparse(href).path)
    base = os.path.dirname(os.path.join(ROOT, page))
    target = os.path.normpath(os.path.join(ROOT, path.lstrip('/')) if path.startswith('/') else os.path.join(base, path))
    if os.path.isdir(target):
        target = os.path.join(target, 'index.html')
    return os.path.exists(target) or os.path.exists(target + '.html')


def main():
    pages = pages_from_args()
    os.makedirs(OUT, exist_ok=True)
    for f in glob.glob(os.path.join(OUT, '*')):
        os.remove(f)
    srv = server()
    report, fails = [], 0
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
            for page in pages:
                slug = page.replace('/', '_').replace('.html', '')
                problems = {}
                firsts = []
                for name, w, h, mobile in SIZES:
                    ctx = b.new_context(viewport={'width': w, 'height': h}, is_mobile=mobile, has_touch=mobile,
                                        device_scale_factor=1)
                    pg = ctx.new_page()
                    pg.clock.install(time=datetime.datetime(2026, 12, 3, 14, 0))  # vaste tijd: zaken 'open'
                    errs = []
                    pg.on('pageerror', lambda e: errs.append(str(e)[:120]))
                    pg.on('console', lambda m: errs.append(m.text[:120]) if m.type == 'error' else None)
                    pg.goto(f'http://127.0.0.1:{PORT}/{page}', wait_until='load')
                    pg.wait_for_timeout(900)
                    # door de pagina scrollen zodat lazy-afbeeldingen en animaties laden
                    H = pg.evaluate('document.documentElement.scrollHeight')
                    for y in range(0, H, max(300, h // 2)):
                        pg.evaluate(f'scrollTo(0,{y})'); pg.wait_for_timeout(60)
                    pg.evaluate('scrollTo(0,0)')
                    pg.add_style_tag(content='*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;transition:none!important}')
                    pg.wait_for_timeout(500)
                    # eerste scherm: dit ziet een bezoeker meteen
                    shot = os.path.join(OUT, f'{slug}__{w}x{h}.png')
                    pg.screenshot(path=shot)
                    firsts.append(shot)
                    if (w, h) in [(390, 844), (1440, 900)]:
                        pg.screenshot(path=os.path.join(OUT, f'{slug}__{w}_hele-pagina.png'), full_page=True)
                    # alles controleren op de eerste schermpositie (vaste balken staan dan zoals de bezoeker ze ziet)
                    r = pg.evaluate(CHECK_JS)
                    tag = name
                    if r['wide'] > 1: problems.setdefault('Breder dan het scherm', []).append(f'{tag}: {r["wide"]}px te breed')
                    for x in r['out']: problems.setdefault('Buiten beeld', []).append(f'{tag}: {x}')
                    for x in r['overlap']: problems.setdefault('Tekst over elkaar', []).append(f'{tag}: {x}')
                    if mobile:
                        for x in r['small']: problems.setdefault('Te klein om te tikken', []).append(f'{tag}: {x}')
                    for x in r['imgs']: problems.setdefault('Kapotte afbeelding', []).append(x)
                    for x in errs: problems.setdefault('JavaScript-fout', []).append(f'{tag}: {x}')
                    for href in set(r['links']):
                        if not link_ok(page, href): problems.setdefault('Link gaat nergens heen', []).append(href)
                    ctx.close()
                # contactsheet van alle eerste schermen
                ims = [Image.open(s) for s in firsts]
                scale = 0.5
                ims = [i.resize((int(i.width * scale), int(i.height * scale))) for i in ims]
                sheet = Image.new('RGB', (sum(i.width + 10 for i in ims), max(i.height for i in ims)), (230, 230, 230))
                x = 0
                for i in ims:
                    sheet.paste(i, (x, 0)); x += i.width + 10
                sheet.save(os.path.join(OUT, f'{slug}__alle-formaten.jpg'), quality=72)
                # dubbele meldingen samenvatten
                n = 0
                lines = [f'\n== {page}']
                for k, v in problems.items():
                    uniq = list(dict.fromkeys(v))
                    n += len(uniq)
                    lines.append(f'  {k} ({len(uniq)}):')
                    lines += [f'    - {x}' for x in uniq[:12]]
                    if len(uniq) > 12: lines.append(f'    ... en {len(uniq) - 12} meer')
                    full = os.path.join(OUT, f'{slug}__alles.txt')
                    with open(full, 'a') as fh: fh.write(k + '\n' + '\n'.join('  ' + x for x in uniq) + '\n')
                if not problems: lines.append('  OK')
                fails += n
                print('\n'.join(lines), flush=True)
                report += lines
    finally:
        if srv: srv.terminate()
    with open(os.path.join(OUT, 'rapport.txt'), 'w') as fh:
        fh.write('\n'.join(report))
    print(f'\nTotaal {len(pages)} pagina\'s x {len(SIZES)} formaten, {fails} meldingen. Screenshots en rapport in tools/test-uitvoer/')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
