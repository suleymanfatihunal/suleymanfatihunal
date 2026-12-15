"""suleymanfatihunal.com.tr sayfasının HTML'inden GitHub profil README'sini ve SVG kartlarını üretir.

Kullanım:  python scripts/build_profile.py site.html
Site yapısı değişip içerik okunamazsa hata verip çıkar; böylece bozuk bir profil yayınlanmaz.
"""
import html
import json
import os
import re
import sys
from urllib.parse import quote

from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

BG, BG2, CARD = "#0b1222", "#0f172a", "#131c30"
ACC, ACC2, BLUE = "#5eead4", "#2dd4bf", "#60a5fa"
TEXT, DIM, HEAD, WARN, ERR = "#94a3b8", "#64748b", "#e2e8f0", "#fbbf24", "#f87171"
MONO = "'Cascadia Code','JetBrains Mono','Fira Code',ui-monospace,SFMono-Regular,Consolas,'Liberation Mono',monospace"
SANS = "Inter,ui-sans-serif,system-ui,-apple-system,'Segoe UI',Roboto,Arial,sans-serif"
STYLE = f"""<style>
.m{{font-family:{MONO}}} .s{{font-family:{SANS}}}
.blink{{animation:b 1.1s steps(1) infinite}} @keyframes b{{50%{{opacity:0}}}}
.pulse{{animation:p 2s ease-in-out infinite}} @keyframes p{{50%{{opacity:.35}}}}
.fade{{animation:f .5s ease both}} @keyframes f{{from{{opacity:0}}}}
.grow{{transform-box:fill-box;transform-origin:left;animation:g 1.2s cubic-bezier(.2,.8,.2,1) both}} @keyframes g{{from{{transform:scaleX(0)}}}}
</style>"""

e = lambda s: html.escape(s, quote=True)


class SiteError(Exception):
    pass


# ---------------------------------------------------------------- okuma
def txt(el):
    if el is None:
        return ""
    for sr in el.select(".sr-only"):
        sr.decompose()
    return re.sub(r"\s+", " ", el.get_text(" ")).strip().replace(" ·", " ·").replace("( ", "(")


def need(value, what):
    if not value:
        raise SiteError(f"Sitede bulunamadı: {what}")
    return value


def parse(page):
    soup = BeautifulSoup(page, "html.parser")
    d = {}
    name_el = need(soup.select_one("h1.name"), "isim (h1.name)")
    accent = name_el.select_one(".accent")
    d["name_last"] = txt(accent) if accent else ""
    full = txt(name_el)
    d["name_first"] = full[: len(full) - len(d["name_last"])].strip() if d["name_last"] else full
    typed = soup.select_one(".role .typed")
    words = json.loads(typed["data-words"]) if typed and typed.get("data-words") else [txt(soup.select_one(".role"))]
    d["roles"] = need([w for w in words if w], "rol")
    d["available"] = txt(soup.select_one(".badge-available"))
    d["tagline"] = txt(soup.select_one(".tagline"))
    d["location"] = txt(soup.select_one(".meta-line"))
    d["eyebrow"] = re.sub(r"^>_\s*", "", txt(soup.select_one(".eyebrow"))) or "Merhaba, ben"
    d["socials"] = [a["href"] for a in soup.select(".socials a[href]")]
    cv = soup.select_one('a[href$=".pdf"]')
    d["cv"] = cv["href"] if cv else ""

    term = soup.select_one(".term-body[data-term]")
    lines = json.loads(term["data-term"]) if term else []
    # "uptime" satırı her gün değişir; profili her gün boşuna güncellememek için atlanır
    out, skip = [], False
    for kind, text in lines:
        if kind == "p":
            skip = text.startswith("uptime")
        if not skip:
            indent = kind != "p" and text[:1].isspace()
            out.append((kind, ("  " if indent else "") + text.strip()))
    d["term"] = out

    about = need(soup.select_one("#about"), "Hakkımda bölümü")
    d["about"] = [p.decode_contents().strip() for p in about.select(".prose p")]
    need(d["about"], "Hakkımda metni")
    d["services"] = []
    for li in about.select(".service"):
        h = li.select_one("h4")
        state = h.select_one(".svc-state")
        st = txt(state) if state else ""
        if state:
            state.extract()
        d["services"].append({"title": txt(h), "state": st, "desc": txt(li.select_one("p"))})

    d["experience"] = []
    for hop in soup.select("#experience .hop"):
        org = hop.select_one(".org")
        title_el = hop.select_one(".card-title")
        role = txt(title_el)
        if org:
            role = role.replace(txt(org), "").strip(" ·")
        d["experience"].append({
            "date": txt(hop.select_one(".card-meta")),
            "state": txt(hop.select_one(".hop-ms")),
            "role": role,
            "org": txt(org),
        })

    d["skills"] = []
    for sw in soup.select("#skills .skill-grid .switch"):
        head = sw.select_one(".switch-head")
        sid = head.select_one(".switch-id")
        sid_t = txt(sid) if sid else ""
        if sid:
            sid.extract()
        items = []
        for row in sw.select(".skill-row"):
            pct = re.sub(r"\D", "", txt(row.select_one(".pct")))
            if pct:
                items.append((txt(row.select_one(".port-name")), int(pct)))
        if items:
            d["skills"].append({"title": txt(head), "id": sid_t, "items": items})
    need(d["skills"], "Yetenekler")

    d["languages"], d["learning"] = [], []
    for sw in soup.select("#skills .extras .switch"):
        if sw.select(".chips li"):
            for li in sw.select(".chips li"):
                pfx = li.select_one(".chip-pfx")
                if pfx:
                    pfx.extract()
                d["learning"].append(txt(li))
        else:
            for row in sw.select(".skill-row"):
                d["languages"].append((txt(row.select_one(".port-name")), txt(row.select_one(".pct"))))

    d["creds"] = []
    for c in soup.select("#skills .cred"):
        a = c.select_one("h4 a")
        d["creds"].append({
            "date": txt(c.select_one(".card-meta")),
            "title": txt(c.select_one("h4")),
            "org": txt(c.select("p")[-1]) if c.select("p") else "",
            "url": a["href"] if a else "",
        })

    d["projects"] = []
    for p in soup.select("#projects .project-card"):
        bar = p.select(".project-bar > span:not(.dots):not(.oss)")
        path = txt(bar[0]) if bar else ""
        a = p.select_one(".card-title a[href]")
        title = txt(p.select_one(".card-title"))
        url = a["href"] if a else ""
        repo = re.match(r"https?://github\.com/[^/]+/([^/?#]+)", url)
        d["projects"].append({
            "path": repo.group(1) if repo else path.replace("/srv/", "") or slug(title),
            "meta": txt(p.select_one(".card-meta")),
            "title": title,
            "desc": txt(p.select_one(".card-desc")),
            "tags": [txt(t) for t in p.select(".tags li")],
            "url": url,
            "open_source": p.select_one(".project-bar .oss") is not None,  # paneldeki "Açık kaynak" anahtarı
        })

    contact = soup.select_one("#contact")
    d["contact_title"] = txt(contact.select_one(".contact-title")) if contact else ""
    d["contact_text"] = txt(contact.select_one("p.muted")) if contact else ""
    d["sections"] = {}
    for sec in soup.select("section[id]"):
        lab, no, cmd = sec.select_one(".st-label"), sec.select_one(".no"), sec.select_one(".pr-cmd")
        if lab:
            d["sections"][sec["id"]] = (txt(no), txt(lab), txt(cmd))
    return d


def slug(s):
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return re.sub(r"[^a-z0-9]+", "-", s.translate(tr).lower()).strip("-")[:40]


def tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def wrap(s, width, max_lines):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,;") + "…"
    return lines


# ---------------------------------------------------------------- çizim
def T(x, y, t, fill=TEXT, size=14, cls="m", extra=""):
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}" {extra}>{t}</text>'


def svg(w, h, body, label, pad=18):
    if pad:
        body = f'<rect width="{w + 2 * pad}" height="{h + 2 * pad}" rx="12" fill="{BG}"/><g transform="translate({pad},{pad})">{body}</g>'
        w, h = w + 2 * pad, h + 2 * pad
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{e(label)}">{STYLE}{body}</svg>\n')


def save(name, content):
    with open(os.path.join(ASSETS, name), "w", encoding="utf-8") as f:
        f.write(content)


def window(w, h, title):
    s = f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="12" fill="{CARD}" stroke="{TEXT}" stroke-opacity=".24"/>'
    s += f'<path d="M1 13a12 12 0 0 1 12-12h{w - 26}a12 12 0 0 1 12 12v23H1z" fill="{BG2}"/>'
    s += f'<line x1="1" y1="36" x2="{w - 1}" y2="36" stroke="{TEXT}" stroke-opacity=".12"/>'
    s += f'<circle cx="22" cy="18.5" r="5.5" fill="{ERR}"/><circle cx="40" cy="18.5" r="5.5" fill="{WARN}"/><circle cx="58" cy="18.5" r="5.5" fill="#34d399"/>'
    s += T(w / 2, 23, e(title), fill=DIM, size=12, extra='text-anchor="middle"')
    s += f'<circle class="pulse" cx="{w - 100}" cy="18.5" r="4" fill="{ACC}"/>' + T(w - 90, 23, "ÇEVRİMİÇİ", fill=ACC, size=11.5, extra='font-weight="700"')
    return s


def fit_term(term, keyw, cols):
    """Terminal penceresine sığmayan "Anahtar: değer" satırlarını alt satıra kaydırır."""
    out = []
    for kind, line in term:
        lead = len(line) - len(line.lstrip())
        if kind == "o" and ":" in line and lead + keyw + len(line.split(":", 1)[1]) + 1 > cols:
            k, v = line.split(":", 1)
            parts = wrap(v.strip(), cols - lead - keyw - 2, 3)
            out.append((kind, f"{line[:lead]}{k.strip()}: {parts[0]}"))
            out += [("o", " " * (lead + keyw + 2) + x) for x in parts[1:]]
        else:
            out.append((kind, line))
    return out


def banner(d):
    term = d["term"]
    keyw = max((len(l.split(":", 1)[0].strip()) for k, l in term if k == "o" and ":" in l), default=0)
    term = fit_term(term, keyw, int((404 - 36) // 7.6))
    th = max(332, 70 + sum(25 if k == "p" else 21 for k, _ in term) + 24)
    W, H = 1000, th + 68
    b = f'<rect width="{W}" height="{H}" rx="14" fill="{BG}"/>'
    b += (f'<defs><pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="{TEXT}" stroke-opacity=".05"/></pattern>'
          f'<radialGradient id="g1" cx="20%" cy="30%" r="60%"><stop offset="0" stop-color="{ACC2}" stop-opacity=".16"/><stop offset="1" stop-color="{ACC2}" stop-opacity="0"/></radialGradient>'
          f'<radialGradient id="g2" cx="85%" cy="90%" r="50%"><stop offset="0" stop-color="{BLUE}" stop-opacity=".12"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></radialGradient></defs>')
    for f in ("grid", "g1", "g2"):
        b += f'<rect width="{W}" height="{H}" rx="14" fill="url(#{f})"/>'
    b += f'<circle cx="52" cy="40" r="4" fill="{ACC}" class="pulse"/>' + T(64, 45, f'<tspan fill="{HEAD}" font-weight="700">root</tspan><tspan fill="{DIM}">@</tspan><tspan fill="{ACC}">srv-sfu-01</tspan><tspan fill="{DIM}">:~</tspan>', size=13)
    initials = "".join(w[0] for w in d["name_first"].split()[:2]).upper() or "SF"
    b += f'<circle cx="80" cy="108" r="32" fill="{BG2}" stroke="{ACC}" stroke-width="2"/>' + T(80, 116, e(initials), fill=HEAD, size=22, cls="s", extra='text-anchor="middle" font-weight="800"')
    if d["available"]:
        bw = len(d["available"]) * 7.6 + 46
        b += f'<rect x="128" y="94" width="{bw}" height="28" rx="14" fill="{ACC2}" fill-opacity=".1" stroke="{ACC}" stroke-opacity=".35"/><circle cx="145" cy="108" r="4" fill="{ACC}" class="pulse"/>'
        b += T(156, 113, e(d["available"]), fill=ACC, size=12.5)
    y0 = H / 2 - 20
    b += T(48, y0 - 20, f'<tspan fill="{ACC}">&gt;_</tspan> {e(d["eyebrow"])}', size=16)
    b += T(46, y0 + 26, f'{e(d["name_first"])} <tspan fill="{ACC}">{e(d["name_last"])}</tspan>', fill=HEAD, size=40, cls="s", extra='font-weight="800" letter-spacing="-1"')
    b += T(48, y0 + 62, f'<tspan fill="{BLUE}">~/</tspan> {e(" · ".join(d["roles"]))}', size=15)
    yy = y0 + 96
    for line in wrap(d["tagline"], 62, 3):
        b += T(48, yy, e(line), size=14.5, cls="s")
        yy += 22
    if d["location"]:
        yy += 14
        b += f'<path d="M52 {yy - 9}c0-5 4-8 8-8s8 3 8 8c0 6-8 13-8 13s-8-7-8-13z" fill="none" stroke="{ACC}" stroke-width="1.6"/><circle cx="60" cy="{yy - 9}" r="2.3" fill="{ACC}"/>'
        b += T(76, yy, e(d["location"]), size=13)
    tw = 404
    t = window(tw, th, "ssh suleyman@srv-sfu-01")
    y, delay = 62, 0.2
    for kind, line in term:
        line = line.rstrip()
        if kind == "p":
            body = f'<tspan fill="{ACC}">$</tspan> <tspan fill="{HEAD}">{e(line)}</tspan>'
            step = 0.45
        else:
            m = re.match(r"^(\s*)(●|└─)?(.*)$", line)
            sp, mark, rest = m.groups()
            col = ACC if mark == "●" else DIM
            rest = rest.replace(" running", "").replace("aktif (çalışıyor)", f'<tspan fill="{ACC}">aktif (çalışıyor)</tspan>') if mark else e(rest)
            if ":" in rest and not mark:
                k, v = rest.split(":", 1)
                rest = f'<tspan fill="{DIM}">{e(k.strip().rjust(keyw))}:</tspan> <tspan fill="{HEAD}">{v.strip()}</tspan>'
            body = sp + (f'<tspan fill="{col}">{mark}</tspan>' if mark else "") + rest
            step = 0.12
        t += f'<g class="fade" style="animation-delay:{delay:.2f}s">' + T(18, y, body, size=12.5, extra='xml:space="preserve"') + "</g>"
        delay += step
        y += 25 if kind == "p" else 21
    t += f'<g class="fade" style="animation-delay:{delay:.2f}s">' + T(18, y, f'<tspan fill="{ACC}">$</tspan>', size=12.5) + f'<rect class="blink" x="32" y="{y - 11}" width="8" height="14" fill="{ACC}"/></g>'
    b += f'<g transform="translate(560,34)">{t}</g>'
    full = f'{d["name_first"]} {d["name_last"]}'.strip()
    save("banner.svg", svg(W, H, b, f'{full} · {" / ".join(d["roles"])}', pad=0))


def header(name, num, title, cmd):
    s = T(0, 28, f'<tspan fill="{ACC}">{e(num)}</tspan>', size=14, extra='font-weight="700"')
    s += f'<line x1="30" y1="23" x2="70" y2="23" stroke="{ACC}" stroke-width="1.5"/>'
    s += T(82, 30, e(title), fill=HEAD, size=26, cls="s", extra='font-weight="800" letter-spacing="-.5"')
    s += T(0, 62, f'<tspan fill="{ACC}">root@srv-sfu-01</tspan><tspan fill="{DIM}">:</tspan><tspan fill="{BLUE}">~</tspan><tspan fill="{DIM}">$ </tspan><tspan fill="{HEAD}">{e(cmd)}</tspan>', size=13.5)
    s += f'<rect class="blink" x="{len("root@srv-sfu-01:~$ " + cmd) * 8.1 + 6}" y="51" width="8" height="14" fill="{ACC}"/>'
    save(name, svg(1000, 74, s, f"{num} {title}"))


def services(d):
    cw, ch, gap = 322, 150, 17
    rows = (len(d["services"]) + 2) // 3
    s = ""
    for i, sv in enumerate(d["services"]):
        x, y = (i % 3) * (cw + gap), (i // 3) * (ch + 18)
        s += f'<g transform="translate({x},{y})"><rect x=".5" y=".5" width="{cw - 1}" height="{ch - 1}" rx="12" fill="{CARD}" stroke="{TEXT}" stroke-opacity=".12"/>'
        s += f'<circle cx="22" cy="30" r="4.5" fill="{ACC}" class="pulse"/>' + T(36, 35, e(sv["title"]), fill=HEAD, size=16, cls="s", extra='font-weight="700"')
        s += T(20, 62, e(sv["state"] or "aktif (çalışıyor)"), fill=ACC, size=12)
        yy = 98
        for line in wrap(sv["desc"], 42, 3):
            s += T(20, yy, e(line), size=13, cls="s")
            yy += 20
        s += "</g>"
    save("servisler.svg", svg(1000, rows * (ch + 18) - 18, s, "Neler yapıyorum: " + ", ".join(x["title"] for x in d["services"])))


def project_card(name, p):
    w, h = 490, 230
    hl = p["open_source"]
    s = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{CARD}" stroke="{ACC if hl else TEXT}" stroke-opacity="{.5 if hl else .14}"/>'
    path = p["path"] if len(p["path"]) <= 42 else p["path"][:41] + "…"
    s += T(22, 34, f'<tspan fill="{BLUE}">/srv/</tspan>{e(path)}', fill=ACC, size=13)
    s += T(22, 62, e(tr_upper(p["meta"])), fill=DIM, size=11.5, extra='letter-spacing="1"')
    tl = wrap(p["title"], 40, 2)
    yy = 95
    for line in tl:
        s += T(22, yy, e(line), fill=HEAD, size=20, cls="s", extra='font-weight="800"')
        yy += 26
    yy += 5
    for line in wrap(p["desc"], 56, 4 - len(tl)):
        s += T(22, yy, e(line), size=13.5, cls="s")
        yy += 21
    x = 22
    for tg in p["tags"]:
        tw = len(tg) * 7.4 + 20
        if x + tw > w - 20:
            break
        s += f'<rect x="{x}" y="{h - 42}" width="{tw}" height="24" rx="12" fill="{ACC2}" fill-opacity=".1"/>' + T(x + 10, h - 25, e(tg), fill=ACC, size=11.5)
        x += tw + 8
    if hl:
        s += T(w - 22, 34, "★ açık kaynak", fill=WARN, size=12, extra='text-anchor="end"')
    save(name, svg(w, h, s, p["title"]))


def skills(d):
    colw, s, ys = 490, "", [0, 0]
    for gi, g in enumerate(d["skills"]):
        col = 0 if ys[0] <= ys[1] else 1
        x, y = col * (colw + 20), ys[col]
        gh = 56 + len(g["items"]) * 42 + 8
        s += f'<g transform="translate({x},{y})"><rect x=".5" y=".5" width="{colw - 1}" height="{gh - 1}" rx="12" fill="{CARD}" stroke="{TEXT}" stroke-opacity=".12"/>'
        s += T(20, 34, e(g["title"]), fill=HEAD, size=16, cls="s", extra='font-weight="700"') + T(colw - 20, 34, e(g["id"]), fill=DIM, size=12, extra='text-anchor="end"')
        yy = 66
        for k, (nm, pc) in enumerate(g["items"]):
            pc = max(0, min(100, pc))
            s += T(20, yy, e(nm), size=13) + T(colw - 20, yy, f"{pc}%", fill=ACC, size=12.5, extra='text-anchor="end"')
            s += f'<rect x="20" y="{yy + 9}" width="{colw - 40}" height="6" rx="3" fill="{TEXT}" fill-opacity=".12"/>'
            s += f'<rect class="grow" style="animation-delay:{0.15 * k + 0.2 * gi:.2f}s" x="20" y="{yy + 9}" width="{(colw - 40) * pc / 100:.1f}" height="6" rx="3" fill="{ACC2}"/>'
            yy += 42
        s += "</g>"
        ys[col] += gh + 18
    save("yetenekler.svg", svg(1000, max(ys) - 18, s, "Yetenekler"))


# ---------------------------------------------------------------- README
def readme(d, cfg):
    site = cfg["site_url"].rstrip("/")
    sec = d["sections"]
    full = f'{d["name_first"]} {d["name_last"]}'.strip()
    linkedin = next((u for u in d["socials"] if "linkedin" in u), "")
    cv = d["cv"] if d["cv"].startswith("http") else f'{site}/{d["cv"]}' if d["cv"] else ""

    def badge(label, msg, color, logo, url, alt):
        return (f'  <a href="{url}"><img src="https://img.shields.io/badge/{quote(label)}-{quote(msg.replace("-", "--"))}-{color[1:]}'
                f'?style=for-the-badge&labelColor=0b1222&logo={logo}&logoColor={color[1:]}" alt="{e(alt)}"></a>')

    out = [f'<!-- Bu dosya scripts/build_profile.py tarafından {site} adresinden otomatik üretilir. Elle düzenleme bir sonraki çalıştırmada silinir. -->',
           '<p align="center">', f'  <a href="{site}">',
           f'    <img src="assets/banner.svg" width="100%" alt="{e(full)} · {e(" / ".join(d["roles"]))} · {e(d["location"])}">',
           '  </a>', '</p>', '', '<p align="center">',
           badge("web", site.split("//")[-1], ACC, "googlechrome", site, "Web sitesi")]
    if linkedin:
        out.append(badge("LinkedIn", linkedin.rstrip("/").split("/")[-1], BLUE, "linkedin", linkedin, "LinkedIn"))
    if cv:
        out.append(badge("CV", "indir", ACC, "readdotcv", cv, "CV indir"))
    out += ["</p>", "", "<br>", ""]

    # Bölüm başlıkları: ad ve komut sitedeki bölümden alınır, numara profildeki sıraya göre verilir
    num = iter(range(1, 10))

    def h(key, file, label, cmd):
        _, label, cmd = sec.get(key, ("", label, cmd))
        no = f"{next(num):02d}"
        header(file, no, label, cmd)
        return [f'<img src="assets/{file}" width="100%" alt="{e(no)} {e(label)}">', ""]

    # Hakkımda + kariyer günlüğü
    out += h("about", "h-hakkimda.svg", "Hakkımda", "cat /etc/motd")
    for p in d["about"]:
        p = re.sub(r"<strong>(.*?)</strong>", r"**\1**", p)
        out += [re.sub(r"\s+", " ", BeautifulSoup(p, "html.parser").get_text()).strip(), ""]
    if d["experience"] or d["learning"]:
        _, _, cmd = sec.get("experience", ("", "", "journalctl -u kariyer --no-pager"))
        out += ["```console", f"root@srv-sfu-01:~$ {cmd}"]
        w = max((len(x["date"]) for x in d["experience"]), default=0)
        ws = max((len(x["state"]) for x in d["experience"]), default=0)
        for x in d["experience"]:
            out.append(f'[ OK ] {x["date"].upper().ljust(w)}  {x["state"].ljust(ws)}  {x["role"]} · {x["org"]}')
        if d["learning"]:
            out += ["root@srv-sfu-01:~$ apt list --installing", "   ".join("+ " + l for l in d["learning"])]
        out += ["```", "", "<br>", ""]

    # Neler yapıyorum
    if d["services"]:
        out += h("", "h-servisler.svg", "Neler yapıyorum", "systemctl status --all")
        services(d)
        out += [f'<img src="assets/servisler.svg" width="100%" alt="{e(", ".join(s["title"] for s in d["services"]))}">', "", "<br>", ""]

    # Projeler: sadece sitedeki projeler (panelde eklenen / silinen her şey profile aynen yansır)
    out += h("projects", "h-projeler.svg", "Proje ve Çalışmalar", "ls -la /srv/projeler")
    out += ['<p align="center">']
    for f in os.listdir(ASSETS):
        if f.startswith("p-") and f.endswith(".svg"):
            os.remove(os.path.join(ASSETS, f))
    for i, p in enumerate(d["projects"]):
        fn = f"p-{i + 1:02d}-{slug(p['path'] or p['title'])[:30]}.svg"
        project_card(fn, p)
        img = f'<img src="assets/{fn}" width="49%" alt="{e(p["title"])}">'
        out.append(f'  <a href="{p["url"]}">{img}</a>' if p.get("url") else f"  {img}")
    out += ["</p>", "", "<br>", ""]

    # Yetenekler
    out += h("skills", "h-yetenekler.svg", "Yetenekler", "systemctl list-units --type=service")
    skills(d)
    out += ['<img src="assets/yetenekler.svg" width="100%" alt="Yetenekler">', "", '<p align="center">']
    for label, logo in cfg.get("badges", []):
        out.append(f'  <img src="https://img.shields.io/badge/{quote(label.replace("-", "--").replace(" ", "_"))}-0b1222?style=flat-square&logo={logo}&logoColor=5eead4" alt="{e(label)}">')
    out += ["</p>", ""]
    if d["creds"] or d["languages"]:
        out += ["```console"]
        if d["creds"]:
            out.append("root@srv-sfu-01:~$ cat /etc/sertifikalar")
            wd = max(len(c["date"]) for c in d["creds"])
            wt = max(len(c["title"]) for c in d["creds"])
            for c in d["creds"]:
                out.append(f'{c["date"].ljust(wd)}  {c["title"].ljust(wt)}  · {c["org"]}')
        if d["languages"]:
            out.append("root@srv-sfu-01:~$ locale -a")
            out.append("   ".join(f"{n} ({l})" for n, l in d["languages"]))
        out += ["```", ""]
    out += ["<br>", ""]

    # İletişim
    out += h("contact", "h-iletisim.svg", "İletişim", "ssh iletisim@srv-sfu-01")
    if d["contact_title"]:
        out += [f'**{d["contact_title"]}.** ' + d["contact_text"], ""]
    links = [f"[web sitem]({site}/#contact)"] + ([f"[LinkedIn]({linkedin})"] if linkedin else [])
    out += ["Bana " + " veya ".join(links) + " üzerinden ulaşabilirsin.", "",
            "```console", "root@srv-sfu-01:~$ exit", "[Bağlantı kapatıldı. Okuduğun için teşekkürler.]", "```", ""]
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def main():
    if len(sys.argv) != 2:
        sys.exit("Kullanım: python scripts/build_profile.py site.html")
    with open(sys.argv[1], encoding="utf-8") as f:
        page = f.read()
    with open(os.path.join(ROOT, "scripts", "ayarlar.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    try:
        d = parse(page)
    except SiteError as err:
        sys.exit(f"HATA: {err}. Site yapısı değişmiş olabilir; profil güncellenmedi.")
    os.makedirs(ASSETS, exist_ok=True)
    banner(d)
    readme(d, cfg)
    print(f"Tamam: {len(d['services'])} servis, {len(d['projects'])} site projesi, {sum(len(g['items']) for g in d['skills'])} yetenek, {len(d['creds'])} sertifika")


if __name__ == "__main__":
    main()
