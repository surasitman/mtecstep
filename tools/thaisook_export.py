"""Export the step-challenge CSV from ThaiSook Web Admin and publish it to the dashboard.

Usage
  python tools/thaisook_export.py --login   # once: opens a browser window, you log in with LINE yourself
  python tools/thaisook_export.py           # daily (Task Scheduler 06:00): export, trim, commit, push
  python tools/thaisook_export.py --nstda   # daily (Task Scheduler 02:00): colour-team results -> data/nstda.json

What the daily run does
  1. opens https://thaisook-admin.web.app/challengesummary/<id> with the saved browser session
  2. clicks Export and saves the file to Downloads (replacing the old one)
  3. runs tools/prepare_csv.py on it, so only the trimmed columns go into data/ (same file name, replaced)
  4. commits data/ and pushes to GitHub

No password is stored anywhere. The login session lives in the browser profile folder
%USERPROFILE%\\.mtecstep\\browser-profile. When the session expires the daily run stops,
writes the reason to %USERPROFILE%\\.mtecstep\\export.log, shows a Windows message,
and you run --login again.
"""
import datetime as dt
import os
import subprocess
import sys

CHALLENGE = "rzmU3oE488OOaVhA408F"
URL = f"https://thaisook-admin.web.app/challengesummary/{CHALLENGE}"
FILE_NAME = f"challenge-{CHALLENGE}-000000000000.csv"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# not under AppData: the Microsoft Store Python redirects AppData writes into its own package folder
HOME = os.path.join(os.path.expanduser("~"), ".mtecstep")
PROFILE = os.path.join(HOME, "browser-profile")
LOG = os.path.join(HOME, "export.log")
DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")
# child scripts print Thai text; force UTF-8 so their output can be read when run from Task Scheduler
CHILD_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def log(msg):
    os.makedirs(HOME, exist_ok=True)
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def alert(msg):
    """Pop up a Windows message so a failed 06:00 run does not go unnoticed."""
    if os.name == "nt":
        subprocess.Popen(["msg", "*", "/TIME:36000", f"mtecstep: {msg}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


EXPORT_RE = r"export|ส่งออก|download|ดาวน์โหลด|csv"


def export_button(page):
    import re
    rx = re.compile(EXPORT_RE, re.I)
    return page.get_by_role("button", name=rx).or_(page.get_by_role("link", name=rx)).first


def on_login_page(page):
    return page.get_by_role("button", name="Log in with LINE").count() > 0


def record_buttons(page):
    """Save the button labels of the summary page, to help fix the Export locator if the site changes."""
    try:
        labels = [(e.inner_text() or e.get_attribute("aria-label") or "").strip()[:60] for e in page.query_selector_all("button, a, [role=button]")]
        with open(os.path.join(HOME, "buttons.txt"), "w", encoding="utf-8") as f:
            f.write(page.url + "\n" + "\n".join(l for l in labels if l))
    except Exception:
        pass


def open_summary(page, interactive=False):
    """Open the challenge summary; if the site shows its login page, sign in with LINE.
    LINE remembers the account in the browser profile, so this needs no password after the first time."""
    page.goto(URL, wait_until="load", timeout=120_000)
    page.wait_for_timeout(3000)
    if not on_login_page(page):
        return
    log("site asks for login, using LINE")
    page.get_by_role("button", name="Log in with LINE").click()
    try:
        page.wait_for_url("**line.me/**", timeout=30_000)
    except Exception:
        pass
    # LINE either shows the remembered account (one "Log in" button, no password) or its full login form
    limit = 15 * 60 if interactive else 120
    clicked = False
    for _ in range(limit // 2):
        page.wait_for_timeout(2000)
        url = page.url
        if "thaisook-admin" in url:
            page.wait_for_timeout(3000)
            if not on_login_page(page) and page.get_by_text("Logout").count():
                break
        elif "line.me" in url and not interactive and not clicked:
            if page.locator("input[type=password]").filter(visible=True).count():
                raise RuntimeError("LINE ต้องการรหัสผ่าน ให้เข้าสู่ระบบใหม่: python tools/thaisook_export.py --login")
            btn = page.get_by_role("button", name="Log in", exact=True)
            if btn.count() and btn.first.is_visible():
                btn.first.click()
                clicked = True
    else:
        raise RuntimeError("เข้าสู่ระบบผ่าน LINE ไม่สำเร็จ ให้เข้าสู่ระบบใหม่: python tools/thaisook_export.py --login")
    log("logged in via LINE")
    if "challengesummary" not in page.url:
        page.goto(URL, wait_until="load", timeout=120_000)
        page.wait_for_timeout(3000)


def login():
    from playwright.sync_api import sync_playwright

    os.makedirs(PROFILE, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, headless=False, accept_downloads=True, viewport=None)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        print("กด Log in with LINE แล้วเข้าสู่ระบบในหน้าต่างที่เปิดขึ้น (ติ๊ก 'จำการเข้าสู่ระบบ' ถ้ามี)")
        print("เมื่อเห็นหน้า challenge summary แล้ว ปิดหน้าต่างได้เลย")
        try:
            open_summary(page, interactive=True)
            record_buttons(page)
            log("login ok: " + page.url)
            page.wait_for_event("close", timeout=15 * 60 * 1000)
        except Exception as e:
            log(f"login window: {e}")
        try:
            ctx.close()
        except Exception:
            pass
    print("เสร็จแล้ว")


def export():
    from playwright.sync_api import sync_playwright

    if not os.path.isdir(PROFILE):
        raise RuntimeError("ยังไม่ได้เข้าสู่ระบบ ให้รัน python tools/thaisook_export.py --login ก่อน")
    dest = os.path.join(DOWNLOADS, FILE_NAME)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, headless=True, accept_downloads=True, viewport={"width": 1400, "height": 900})
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            open_summary(page)
            record_buttons(page)
            btn = export_button(page)
            try:
                btn.wait_for(state="visible", timeout=120_000)
            except Exception:
                raise RuntimeError(f"ไม่พบปุ่ม Export ที่ {page.url} (ดูรายชื่อปุ่มใน {os.path.join(HOME, 'buttons.txt')})")
            page.wait_for_timeout(3000)  # let the table finish loading
            with page.expect_download(timeout=300_000) as dl:
                btn.click()
            tmp = dest + ".part"
            dl.value.save_as(tmp)
        finally:
            ctx.close()
    head = open(tmp, "rb").read(4000).decode("utf-8-sig", "replace")
    if "activityType" not in head or "steps" not in head:
        os.remove(tmp)
        raise RuntimeError("ไฟล์ที่ export ได้ไม่มีคอลัมน์ activityType / steps")
    os.replace(tmp, dest)
    log(f"exported {dest} ({os.path.getsize(dest):,} bytes)")
    return dest


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=CHILD_ENV)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def publish(raw):
    git("pull", "--ff-only", "-q")
    # remove every CSV already in data/, so only the new export is published
    data = os.path.join(ROOT, "data")
    for name in os.listdir(data):
        if name.lower().endswith(".csv"):
            os.remove(os.path.join(data, name))
            log(f"removed data/{name}")
    # trim to the public columns; writes data/<file name> and rebuilds the manifest
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "prepare_csv.py"), raw], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=CHILD_ENV)
    log(r.stdout.strip() or "prepare_csv: no output")
    if r.returncode:
        raise RuntimeError(f"prepare_csv.py failed: {r.stderr.strip()}")
    if not git("status", "--porcelain", "data").strip():
        log("no change in data/")
        return
    git("add", "-A", "data")
    git("commit", "-q", "-m", f"Daily export {dt.date.today():%Y-%m-%d}")
    git("push", "-q", "origin", "HEAD")
    log("pushed to GitHub")


def sync_nstda():
    """Fetch the colour-team results (tools/fetch_nstda.py) and push data/nstda.json if it changed."""
    git("pull", "--ff-only", "-q")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "fetch_nstda.py")], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=CHILD_ENV)
    if r.returncode:
        raise RuntimeError(f"fetch_nstda.py failed: {(r.stderr or r.stdout).strip()[-300:]}")
    log("nstda: " + (r.stdout.strip().splitlines() or ["no output"])[-1])
    if not git("status", "--porcelain", "data/nstda.json").strip():
        return
    git("add", "data/nstda.json")
    git("commit", "-q", "-m", f"NSTDA results {dt.date.today():%Y-%m-%d}")
    git("push", "-q", "origin", "HEAD")
    log("nstda: pushed to GitHub")


def main(args):
    if "--login" in args:
        login()
        return
    if "--nstda" in args:
        try:
            sync_nstda()
        except Exception as e:
            import traceback
            log(f"nstda FAILED: {e}" + chr(10) + traceback.format_exc())
            alert(f"ดึงผลการแข่งขัน ThaiSook ไม่สำเร็จ: {e}")
            sys.exit(1)
        return
    try:
        publish(export())
    except Exception as e:
        log(f"FAILED: {e}")
        alert(f"อัปเดตข้อมูลก้าวไม่สำเร็จ: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
