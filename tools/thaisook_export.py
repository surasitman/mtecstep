"""Export the step-challenge CSV from ThaiSook Web Admin and publish it to the dashboard.

Usage
  python tools/thaisook_export.py --login   # once: opens a browser window, you log in with LINE yourself
  python tools/thaisook_export.py           # daily (Task Scheduler 06:00): export, trim, commit, push

What the daily run does
  1. opens https://thaisook-admin.web.app/challengesummary/<id> with the saved browser session
  2. clicks Export and saves the file to Downloads (replacing the old one)
  3. runs tools/prepare_csv.py on it, so only the trimmed columns go into data/ (same file name, replaced)
  4. commits data/ and pushes to GitHub

No password is stored anywhere. The login session lives in the browser profile folder
%LOCALAPPDATA%\\mtecstep\\browser-profile. When the session expires the daily run stops,
writes the reason to %LOCALAPPDATA%\\mtecstep\\export.log, shows a Windows message,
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
HOME = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "mtecstep")
PROFILE = os.path.join(HOME, "browser-profile")
LOG = os.path.join(HOME, "export.log")
DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")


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


def export_button(page):
    return page.get_by_role("button", name="export", exact=False).or_(page.get_by_text("export", exact=False)).first


def on_login_page(page):
    return "challengesummary" not in page.url or page.get_by_text("login", exact=False).first.is_visible()


def login():
    from playwright.sync_api import sync_playwright

    os.makedirs(PROFILE, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, headless=False, accept_downloads=True, viewport=None)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL)
        print("เข้าสู่ระบบด้วย LINE ในหน้าต่างที่เปิดขึ้น แล้วเปิดหน้า challenge summary ให้เห็นปุ่ม Export")
        print("รอได้สูงสุด 10 นาที ...")
        deadline = dt.datetime.now() + dt.timedelta(minutes=10)
        while dt.datetime.now() < deadline:
            try:
                if "challengesummary" not in page.url and "thaisook-admin" in page.url and "login" not in page.url.lower():
                    page.goto(URL)
                if "challengesummary" in page.url and export_button(page).is_visible():
                    break
            except Exception:
                pass
            page.wait_for_timeout(2000)
        else:
            ctx.close()
            raise SystemExit("ยังไม่ได้เข้าสู่ระบบภายใน 10 นาที ลองใหม่อีกครั้ง")
        page.wait_for_timeout(3000)
        ctx.close()
    log("login saved")
    print("บันทึกการเข้าสู่ระบบแล้ว งาน 06:00 น. จะใช้ session นี้")


def export():
    from playwright.sync_api import sync_playwright

    if not os.path.isdir(PROFILE):
        raise RuntimeError("ยังไม่ได้เข้าสู่ระบบ ให้รัน python tools/thaisook_export.py --login ก่อน")
    dest = os.path.join(DOWNLOADS, FILE_NAME)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, headless=True, accept_downloads=True, viewport={"width": 1400, "height": 900})
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(URL, wait_until="networkidle", timeout=120_000)
            btn = export_button(page)
            try:
                btn.wait_for(state="visible", timeout=120_000)
            except Exception:
                if on_login_page(page):
                    raise RuntimeError("session หมดอายุ ต้องเข้าสู่ระบบใหม่: python tools/thaisook_export.py --login")
                raise RuntimeError(f"ไม่พบปุ่ม Export ที่ {page.url}")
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
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def publish(raw):
    git("pull", "--ff-only", "-q")
    # trim to the public columns; writes data/<same file name>, replacing the old file
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "prepare_csv.py"), raw], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    log(r.stdout.strip() or "prepare_csv: no output")
    if r.returncode:
        raise RuntimeError(f"prepare_csv.py failed: {r.stderr.strip()}")
    if not git("status", "--porcelain", "data").strip():
        log("no change in data/")
        return
    git("add", "data")
    git("commit", "-q", "-m", f"Daily export {dt.date.today():%Y-%m-%d}")
    git("push", "-q", "origin", "HEAD")
    log("pushed to GitHub")


def main(args):
    if "--login" in args:
        login()
        return
    try:
        publish(export())
    except Exception as e:
        log(f"FAILED: {e}")
        alert(f"อัปเดตข้อมูลก้าวไม่สำเร็จ: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
