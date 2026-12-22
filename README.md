# ก้าวสู่ 7,000

Dashboard ติดตามจำนวนก้าว เป้าหมาย 7,000 ก้าวต่อวัน

- หน้าเว็บ: https://surasitman.github.io/mtecstep/
- แท็บแรก NSTDA Step Challenge 2026 แสดงผลการแข่งขันระหว่างสีของทั้ง สวทช. คัดลอกจาก
  https://www.thaisook.org/2026/11/04/nstda-step-challenge/ (ท้ายแท็บฝังรายงานต้นฉบับแบบสดไว้ด้วย)
  ดึงตัวเลขใหม่ลง `data/nstda.json` ทุกวันเวลา 02:00 น. 2 ทาง: งาน `mtecstep nstda sync` ในเครื่องผู้ดูแล
  และ GitHub Action `Update daily` (02:00 และ 12:30 น. แต่ GitHub อาจเลื่อนหรือข้ามรอบได้)
  ด้วย `tools/fetch_nstda.py` (เปิดรายงาน Looker Studio ด้วย Playwright แล้วอ่านตัวเลข)
  ถ้าดึงไม่ได้ หน้าเว็บจะใช้ตัวเลขสำรองใน `NSTDA` ของ `index.html`
  สั่งรันทันทีได้ที่แท็บ Actions → Update daily → Run workflow
- เปิดหน้าแล้วจะโหลดไฟล์ CSV ล่าสุดใน `data/` ให้อัตโนมัติ โดยอ่านรายชื่อไฟล์จาก `data/manifest.json`
- แท็บ Mission#1 (21–22 พ.ย.) และ Mission#2 (23–29 พ.ย.) แสดงรายชื่อคนที่เดิน ≥7,000 ก้าวทุกวันในช่วงนั้น
- แท็บ Mission#3 (30 พ.ย. 2569 – 8 ม.ค. 2570) ผ่านเมื่อเดิน ≥7,000 ก้าวอย่างน้อย 36 จาก 40 วัน (ค่า `need` ใน `MISSIONS`)
- แท็บ Mission#4 (5–7 ธ.ค. 2569) ใช้เกณฑ์เดียวกัน
- แท็บ BMI (`#bmi`) เรียงตาม BMI ล่าสุด อ่านจากไฟล์ export ดิบที่ผู้ใช้เลือกจากเครื่องตัวเองเท่านั้น ห้ามใส่ข้อมูล BMI ลง repo
- แท็บทีม M-MAN (`#mman`) แสดงก้าวสะสมและคนที่ผ่าน 7,000 ก้าวทุกวัน ช่วง 29 ธ.ค. 2569 – 4 ม.ค. 2570 · แก้ช่วงวันได้ที่ `MMAN` ใน `index.html`
  ลิงก์ตรง: `#mission1`–`#mission4` · แก้ช่วงวันได้ที่ `MISSIONS` ใน `index.html`
- `summary.html` คือรายงานสรุปและระบบรางวัลจากข้อมูล 1–18 พ.ย.

## อัปเดต CSV อัตโนมัติทุกวัน 06:00 น.

งาน `mtecstep daily export` ใน Windows Task Scheduler ของเครื่องผู้ดูแลรัน `tools/thaisook_export.py`
เปิดหน้า ThaiSook Web Admin กด Export บันทึกไฟล์ลง Downloads ตัดคอลัมน์ด้วย `prepare_csv.py` แล้ว push ทับไฟล์เดิมใน `data/`

- ไม่มีการเก็บรหัสผ่านไว้ในสคริปต์ ต้องเข้าสู่ระบบด้วย LINE เองครั้งแรก และทุกครั้งที่ session หมดอายุ:
  `python tools/thaisook_export.py --login`
- ก่อน push จะลบ CSV ทุกไฟล์ใน `data/` ออกก่อน แล้วใส่เฉพาะไฟล์ที่ export ใหม่
- บันทึกการทำงานอยู่ที่ `%LOCALAPPDATA%\mtecstep\export.log` ถ้ารันไม่สำเร็จจะมีข้อความเด้งขึ้นบนหน้าจอ
- เครื่องต้องเปิดอยู่และ login Windows อยู่ ถ้าเวลา 06:00 เครื่องปิดอยู่ งานจะรันเมื่อเปิดเครื่องครั้งถัดไป

## เพิ่มข้อมูลชุดใหม่

repo นี้เป็น public ทุกไฟล์ที่ push ขึ้นมาจะเปิดดูได้ทั่วไป และยังอยู่ในประวัติ git แม้จะลบไฟล์ภายหลัง
ดังนั้นต้องตัดคอลัมน์ที่ไม่ใช้ออกก่อน commit ทุกครั้ง

```powershell
python tools/prepare_csv.py "C:\path\to\export.csv"
git add data
git commit -m "Add data"
git push
```

สคริปต์จะทำสิ่งต่อไปนี้:

- เก็บเฉพาะแถวที่ `activityType = steps`
- ตัดบัญชีแอดมินออก
- ตัดแถวที่ลงวันที่ก่อน 1 พ.ย. 2569 ออก
- เก็บเฉพาะคอลัมน์ date, time, firstname, lastname, groupName, activityType, source, steps
  (ตัดเพศ วันเกิด ส่วนสูง น้ำหนัก BMI uid groupId รหัสพนักงาน และคอลัมน์อื่นทิ้ง)
- เขียนไฟล์ผลลัพธ์ลง `data/` แล้วสร้าง `data/manifest.json` ใหม่

หลัง push แล้ว GitHub Action `Prepare data` จะรันสคริปต์ซ้ำอีกรอบ เพื่ออัปเดตเวลาใน manifest
และตัดคอลัมน์ที่อาจหลุดมา แต่ Action รันหลังจากไฟล์เข้า git ไปแล้ว จึงใช้แทนการรันสคริปต์ก่อน commit ไม่ได้
