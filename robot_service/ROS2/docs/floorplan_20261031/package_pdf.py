from pathlib import Path
import io,json
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A3,landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader,PdfWriter
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/pdf';TMP=ROOT/'tmp/pdfs'
pdfmetrics.registerFont(TTFont('DejaVu','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('DejaVuBold','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
base=io.BytesIO();c=canvas.Canvas(base,pagesize=landscape(A3));c.setTitle('ADAM IUH X03 - Mat bang 2D co kich thuoc');c.setAuthor('ADAM simulation project')
for page,scale in [(1,150),(2,125)]:
 c.setStrokeColorRGB(.22,.28,.34);c.setLineWidth(.5);c.rect(8*mm,6*mm,404*mm,23*mm)
 for x in [257,340]:c.line(x*mm,6*mm,x*mm,29*mm)
 c.setFont('DejaVuBold',9);c.drawString(11*mm,22*mm,'ADAM / IUH - HÀNH LANG TẦNG X3')
 c.setFont('DejaVu',6.8);c.drawString(11*mm,16*mm,'Nguồn: iuh_x03_realistic.sdf - trích trực tiếp hình học collision.')
 c.drawString(11*mm,10*mm,'Kích thước mô phỏng; không phải bản đo đạc hoàn công. Đơn vị: mét (m).')
 c.setFont('DejaVuBold',8);c.drawString(261*mm,22*mm,f'TỶ LỆ 1:{scale} @ A3')
 c.setFont('DejaVu',6.8);c.drawString(261*mm,16*mm,'In 100%, không dùng Fit to page.')
 c.drawString(261*mm,10*mm,'Ngày lập: 31/10/2026')
 c.setFont('DejaVuBold',10);c.drawString(345*mm,21*mm,f'MB-{page:02d} / 02')
 c.setFont('DejaVu',6.8);c.drawString(345*mm,13*mm,'Tường dày 0,150 m')
 c.showPage()
c.save();base.seek(0);reader=PdfReader(base);writer=PdfWriter()
for i,page in enumerate(reader.pages):
 source=PdfReader(TMP/f'sheet_{i+1:02d}_geometry.pdf').pages[0];page.merge_page(source,over=False);writer.add_page(page)
writer.add_metadata({'/Title':'ADAM IUH X03 - Dimensioned 2D floor plans','/Subject':'Simulation SDF geometry. Units m. A3 scale 1:150 / 1:125.','/Author':'ADAM simulation project'})
path=OUT/'iuh_x03_mat_bang_kich_thuoc.pdf'
with path.open('wb') as f:writer.write(f)
check=PdfReader(path);assert len(check.pages)==2
for p in check.pages:
 assert abs(float(p.mediabox.width)-420*mm)<.1 and abs(float(p.mediabox.height)-297*mm)<.1
text='\n'.join(p.extract_text() or '' for p in check.pages)
for token in ['2,400','1,920','1,350','22,070','25,025','X03.06','Home']:
 assert token in text,token
(ROOT/'docs/floorplan_20261031/pdf_text.txt').write_text(text)
print(path)
