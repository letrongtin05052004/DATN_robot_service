"""Dimensioned engineering views read directly from the unchanged simulation SDF."""
import hashlib,json,math
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/pdf';TMP=ROOT/'tmp/pdfs';DOC=Path(__file__).resolve().parent
SRC=ROOT/'src/adam_bringup/worlds/iuh_x03_realistic.sdf'
reg=yaml.safe_load((ROOT/'src/adam_bringup/config/iuh_x03_waypoints.yaml').read_text())
model=ET.parse(SRC).find("world/model[@name='iuh_building_x03']")
assert list(map(float,model.findtext('pose').split()))==[0.]*6
boxes={}
for link in model.findall('link'):
 p=list(map(float,link.findtext('pose').split()));c=link.find('collision');size=c.findtext('geometry/box/size') if c is not None else None
 if not size:continue
 cp=list(map(float,c.findtext('pose','0 0 0 0 0 0').split()));assert p[3:]==cp[3:]==[0.]*3
 sx,sy,sz=map(float,size.split());x,y,z=[p[i]+cp[i] for i in range(3)]
 boxes[link.get('name')]={'x':x,'y':y,'z':z,'sx':sx,'sy':sy,'sz':sz,'xmin':x-sx/2,'xmax':x+sx/2,'ymin':y-sy/2,'ymax':y+sy/2}
def b(k):return boxes[k]
core={'xmin':b('wall_mid_west_1')['xmin'],'xmax':b('wall_mid_east')['xmax'],'ymin':b('wall_mid_south')['ymin'],'ymax':b('wall_mid_north_1')['ymax']}
clear={'west':b('wall_west_corr_1')['xmax'],'east':b('wall_east_corr_1')['xmin'],'north':b('wall_north_corr_1')['ymin'],'south':b('balcony_railing')['ymax']}
widths={'north':clear['north']-core['ymax'],'west':core['xmin']-clear['west'],'east':clear['east']-core['xmax'],'south':core['ymin']-clear['south']}
assert all(abs(widths[k]-v)<1e-8 for k,v in {'north':2.4,'west':1.92,'east':1.92,'south':1.35}.items())
center={'west':(clear['west']+core['xmin'])/2,'east':(clear['east']+core['xmax'])/2,'north':(clear['north']+core['ymax'])/2,'south':(clear['south']+core['ymin'])/2}
bounds={key:(min if key.endswith('min') else max)(q[key] for q in boxes.values()) for key in ['xmin','xmax','ymin','ymax']}
loop={'xmin':b('wall_west_corr_1')['xmin'],'xmax':b('wall_east_corr_1')['xmax'],'ymin':b('balcony_railing')['ymin'],'ymax':b('wall_north_corr_1')['ymax']}
rooms_clear=[b('wall_mid_north_1')['ymin']-b('div_mid_1')['ymax'],b('div_mid_1')['ymin']-b('div_mid_2')['ymax'],b('div_mid_2')['ymin']-b('wall_mid_south')['ymax']]
inner_clear_w=b('wall_mid_east')['xmin']-b('wall_mid_west_1')['xmax']
inner_clear_h=b('wall_mid_north_1')['ymin']-b('wall_mid_south')['ymax']
plt.rcParams.update({'font.family':'DejaVu Sans','pdf.fonttype':42,'svg.fonttype':'none','font.size':8})
INK='#1e2936';DIM='#526371';BLUE='#17619c';FILL='#eaf5fb';ORANGE='#bc6a00'
fmt=lambda x:f'{x:.3f}'.replace('.',',')


def newpage(scale,limits):
 fig=plt.figure(figsize=(420/25.4,297/25.4),facecolor='white')
 xmin,xmax,ymin,ymax=limits;w=(xmax-xmin)*1000/scale;h=(ymax-ymin)*1000/scale
 ax=fig.add_axes([8/420,35/297,w/420,h/297]);ax.set_xlim(xmin,xmax);ax.set_ylim(ymin,ymax);ax.set_aspect('equal');ax.axis('off')
 return fig,ax

def text(fig,x,y,s,size=8,weight='normal',color=INK,**kwargs):
 fig.text(x/420,y/297,s,fontsize=size,fontweight=weight,color=color,va='top',**kwargs)

def hdim(ax,x1,x2,y,reference=None,label=None,color=DIM,size=6.6):
 if reference is not None:
  refs=reference if isinstance(reference,(list,tuple)) else [reference,reference]
  for x,r in zip([x1,x2],refs):ax.plot([x,x],[r,y+.16],color=color,lw=.45)
 ax.annotate('',(x1,y),(x2,y),arrowprops={'arrowstyle':'<->','lw':.65,'color':color,'mutation_scale':7},zorder=6)
 ax.text((x1+x2)/2,y+.13,label or fmt(x2-x1),ha='center',va='bottom',fontsize=size,color=color,bbox={'facecolor':'white','edgecolor':'none','pad':.7},zorder=7)

def vdim(ax,y1,y2,x,reference=None,label=None,color=DIM,size=6.6,rotate=True):
 if reference is not None:
  refs=reference if isinstance(reference,(list,tuple)) else [reference,reference]
  for y,r in zip([y1,y2],refs):ax.plot([r,x-.14],[y,y],color=color,lw=.45)
 ax.annotate('',(x,y1),(x,y2),arrowprops={'arrowstyle':'<->','lw':.65,'color':color,'mutation_scale':7},zorder=6)
 ax.text(x-.16 if rotate else x+.18,(y1+y2)/2,label or fmt(y2-y1),ha='right' if rotate else 'left',va='center',rotation=90 if rotate else 0,fontsize=size,color=color,bbox={'facecolor':'white','edgecolor':'none','pad':.7},zorder=7)

def base(ax,crop=None):
 for x0,x1,y0,y1 in [(clear['west'],clear['east'],core['ymax'],clear['north']),(clear['west'],core['xmin'],clear['south'],clear['north']),(core['xmax'],clear['east'],clear['south'],clear['north']),(clear['west'],clear['east'],clear['south'],core['ymin'])]:
  ax.add_patch(Rectangle((x0,y0),x1-x0,y1-y0,facecolor=FILL,edgecolor='none',zorder=0))
 for name,q in boxes.items():
  if crop and not name.startswith(('wall_mid_','door_','wall_north_corr','wall_west_corr','wall_east_corr','div_mid','balcony_railing')):continue
  x0,x1,y0,y1=[q[k] for k in ['xmin','xmax','ymin','ymax']]
  if crop:x0,x1,y0,y1=max(x0,crop['xmin']),min(x1,crop['xmax']),max(y0,crop['ymin']),min(y1,crop['ymax'])
  if x1<=x0 or y1<=y0:continue
  ax.add_patch(Rectangle((x0,y0),x1-x0,y1-y0,facecolor=BLUE if name.startswith('door_') else INK,edgecolor='none',zorder=3))

def roomlabels(ax):
 labels=[(-9,14.5,'Phó trưởng khoa B\nX03.02B'),(-3,14.5,'Phó trưởng khoa A\nX03.02A'),(3,14.5,'Trưởng khoa\nX03.01B'),(9,14.5,'Giáo vụ khoa\nX03.01A'),(-14.8,7.7,'PTN. Cơ điện tử\nX03.03'),(-14.8,1.1,'PTN. Tự động hóa\nX03.04'),(-14.8,-4.9,'Khí nén thủy lực 1\nX03.05'),(-14.8,-10.8,'Bộ môn Cơ điện tử\nX03.06'),(-2.5,5.85,'PTN. Nhà máy thông minh\nX03.07'),(-2.5,-1.75,'PTH. CAD/CAM/CAE\nX03.08'),(-2.5,-9.1,'PTH. CNC1\nX03.09'),(14.8,6.0,'PTN. Đo lường\nX03.10'),(14.8,-1.8,'PTN. CNC2\nX03.11'),(14.8,-9.75,'PTN. In3D / EDM\nX03.12')]
 for x,y,s in labels:ax.text(x,y,s,ha='center',va='center',fontsize=6.8,color=INK,linespacing=1.35,zorder=5)
 ax.text(-5,-14,'BAN CÔNG / HÀNH LANG NAM',ha='center',va='center',fontsize=6.1,color=BLUE)

def origin_home(ax):
 ax.annotate('',(1.35,0),(0,0),arrowprops={'arrowstyle':'->','color':'#777777','lw':.6});ax.annotate('',(0,1.35),(0,0),arrowprops={'arrowstyle':'->','color':'#777777','lw':.6})
 ax.text(1.45,0,'+X',fontsize=5.8,va='center',color='#777777');ax.text(0,1.5,'+Y',fontsize=5.8,ha='center',color='#777777');ax.text(.14,-.25,'O (0; 0)',fontsize=5.8,color='#777777')
 hx,hy,_=reg['waypoints']['home']['pose'];ax.scatter([hx],[hy],s=38,c=ORANGE,marker='*',zorder=10)
 ax.annotate('HOME',(hx,hy),xytext=(6.8,10.15),fontsize=6.2,color=ORANGE,arrowprops={'arrowstyle':'-','color':ORANGE,'lw':.5})

def boxnote(fig,x,y,w,h,title,lines,size=7):
 fig.patches.append(Rectangle((x/420,(y-h)/297),w/420,h/297,transform=fig.transFigure,facecolor='white',edgecolor='#b7c3cc',lw=.6))
 text(fig,x+3,y-3,title,8,'bold')
 for i,line in enumerate(lines):text(fig,x+3,y-10-i*4.6,line,size)

scales=[]
# SHEET 1: full, faithfully unclosed source wall topology.
fig,ax=newpage(150,(-22.5,22.5,-17.75,18.75));base(ax);roomlabels(ax);origin_home(ax)
text(fig,8,290,'ADAM / IUH X03 - MẶT BẰNG MÔ PHỎNG CÓ KÍCH THƯỚC',13,'bold')
text(fig,8,282.5,'Tờ 01: toàn bộ tường/cửa trong SDF | Kích thước ghi bằng mét (m), dấu phẩy thập phân.',8)
hdim(ax,bounds['xmin'],bounds['xmax'],18.05,reference=[17.05,17.05],label=fmt(bounds['xmax']-bounds['xmin']))
vdim(ax,bounds['ymin'],bounds['ymax'],-20.5,reference=[bounds['xmin'],-12.07],label=fmt(bounds['ymax']-bounds['ymin']))
hdim(ax,loop['xmin'],loop['xmax'],-16.45,reference=loop['ymin'],label='24,290 - bao vách vòng HL')
vdim(ax,core['ymax'],clear['north'],-4.4,label=fmt(widths['north']),color=BLUE,rotate=False,size=7.2)
hdim(ax,clear['west'],core['xmin'],9.0,label=fmt(widths['west']),color=BLUE,size=7)
hdim(ax,core['xmax'],clear['east'],9.0,label=fmt(widths['east']),color=BLUE,size=7)
vdim(ax,clear['south'],core['ymin'],0.0,label=fmt(widths['south']),color=BLUE,rotate=False,size=7)
hdim(ax,core['xmin'],core['xmax'],-11.65,label='20,150 - phủ bì khối giữa',size=7)
vdim(ax,core['ymin'],core['ymax'],8.5,label='23,150 - phủ bì',size=7)
segment_bounds=[(b('div_mid_1')['ymax'],b('wall_mid_north_1')['ymin']),(b('div_mid_2')['ymax'],b('div_mid_1')['ymin']),(b('wall_mid_south')['ymax'],b('div_mid_2')['ymin'])]
for (lo,hi),value in zip(segment_bounds,rooms_clear):vdim(ax,lo,hi,6.8,label=fmt(value)+' TT',size=6.3)
hdim(ax,b('wall_west_outer')['xmax'],b('wall_west_corr_1')['xmin'],-12.6,label='5,350 TT',size=6.4)
hdim(ax,b('wall_east_corr_1')['xmax'],b('wall_east_outer')['xmin'],-12.6,label='5,350 TT',size=6.4)
vdim(ax,b('wall_north_corr_1')['ymax'],b('wall_north_outer')['ymin'],-10.8,label='4,600 TT',size=6.2)
ax.annotate('',(20,16.5),(20,14.7),arrowprops={'arrowstyle':'-|>','color':INK,'lw':.8});ax.text(20,16.75,'BẮC / +Y',fontsize=6.2,ha='center')
boxnote(fig,315,274,97,91,'KÍCH THƯỚC CHÍNH (m)',[
 'HL Bắc (thông thủy):           2,400','HL Tây / Đông (thông thủy): 1,920','Ban công Nam (thông thủy): 1,350',
 'Khối giữa phủ bì: 20,150 x 23,150','Khối giữa lọt lòng: 19,850 x 22,850','Dày tường / cửa collision: 0,150',
 'Cao tường: 2,500 | lan can: 1,100','Rộng cửa: 1,500 (14 cửa)','Riêng cửa Giáo vụ: 1,276',
 'Sâu phòng ngoài Tây/Đông: 5,350','Sâu dãy phòng Bắc: 4,600','Gạch tham chiếu: 0,960 x 0,960'],size=7.2)
boxnote(fig,315,177,97,42,'HỆ TỌA ĐỘ / HOME',[
 '+X sang phải; +Y lên trên (world).','O = (0,000; 0,000) m.','Home = (8,000; 10,500) m.','Yaw Home = 180°; Z mặt sàn = 0.'],size=7.2)
boxnote(fig,315,129,97,40,'CHÚ GIẢI',[
 'Đen: tường / lan can collision.','Xanh đậm: cửa đóng có bảng hiệu.','Xanh nhạt: vùng hành lang đi được.','TT: thông thủy, đo giữa mặt vách.'],size=7.2)
boxnote(fig,315,83,97,45,'PHẠM VI BẢN VẼ',[
 'Kích thước lấy từ world hiện tại.','Không phải số đo hoàn công thực tế.','Bao SDF: 35,290 x 32,625 m; gồm','các đầu vách kéo dài ở phía Nam.','Giữ nguyên các đoạn hở của SDF.','Không vẽ vật cản test / trần / đèn.'],size=6.8)
fig.canvas.draw();mm_per_m=(ax.transData.transform((1,0))[0]-ax.transData.transform((0,0))[0])/fig.dpi*25.4;assert abs(mm_per_m-1000/150)<1e-6;scales.append(mm_per_m)
fig.savefig(TMP/'sheet_01_geometry.pdf');fig.savefig(OUT/'iuh_x03_mat_bang.svg');plt.close(fig)
# SHEET 2: corridor reference geometry, including geometric route lengths.
fig,ax=newpage(125,(-18.75,18.75,-16.25,13.75));base(ax,crop=loop);origin_home(ax)
text(fig,8,290,'ADAM / IUH X03 - CHI TIẾT VÒNG HÀNH LANG',13,'bold')
text(fig,8,282.5,'Tờ 02: kích thước mặt vách và tim hành lang | Không thay đổi hình học / gốc tọa độ.',8)
xs=[center['west'],center['east'],center['east'],center['west'],center['west']];ys=[center['north'],center['north'],center['south'],center['south'],center['north']]
ax.plot(xs,ys,color='#b77919',ls=(0,(5,3)),lw=.8,zorder=4)
hdim(ax,loop['xmin'],loop['xmax'],13.1,reference=loop['ymax'],label='24,290 - bao vách vòng HL',size=7)
vdim(ax,loop['ymin'],loop['ymax'],-16.5,reference=loop['xmin'],label='27,200 - bao ngoài',size=7)
vdim(ax,center['south'],center['north'],-14.4,reference=center['west'],label='25,025 - tim',color='#916214',size=7)
hdim(ax,center['west'],center['east'],-15.55,reference=center['south'],label='22,070 - tim',color='#916214',size=7)
vdim(ax,core['ymax'],clear['north'],-4.5,label='2,400',color=BLUE,rotate=False,size=7)
hdim(ax,clear['west'],core['xmin'],0,label='1,920',color=BLUE,size=7)
hdim(ax,core['xmax'],clear['east'],0,label='1,920',color=BLUE,size=7)
vdim(ax,clear['south'],core['ymin'],6.2,label='1,350',color=BLUE,rotate=False,size=7)
hdim(ax,core['xmin'],core['xmax'],-11.6,label='20,150 - phủ bì khối giữa',size=7)
vdim(ax,core['ymin'],core['ymax'],8.5,label='23,150 - phủ bì',size=7)
for x,y,s in [(-2.5,6,'KHỐI GIỮA\nPTN. Nhà máy thông minh'),(-2.5,-1.5,'PTH. CAD/CAM/CAE'),(-2.5,-8,'PTH. CNC1')]:ax.text(x,y,s,ha='center',va='center',fontsize=9,color=INK,linespacing=1.6)
for name,x,y in [('NW',center['west'],center['north']),('NE',center['east'],center['north']),('SW',center['west'],center['south']),('SE',center['east'],center['south'])]:
 ax.scatter([x],[y],s=10,color='#916214',zorder=6);ax.text(x+(0.45 if x<0 else -.45),y+(.25 if y<0 else -.3),name,fontsize=6.5,color='#916214',ha='left' if x<0 else 'right')
entry=reg['waypoints']['bo_mon_co_dien_tu'];px,py,_=entry['pose'];ax.scatter([px],[py],s=30,marker='D',color='#b74638',zorder=8);ax.annotate('Đích X03.06',(px,py),xytext=(-7.7,py+.5),fontsize=7,color='#b74638',arrowprops={'arrowstyle':'-','color':'#b74638','lw':.6})
boxnote(fig,315,274,97,59,'TIM HÀNH LANG (world, m)',[
 'Bắc:  Y = +11,025','Tây:   X = -11,035','Đông: X = +11,035','Nam:  Y = -14,000',
 'Khoảng ngang hai tim: 22,070','Khoảng dọc hai tim: 25,025','Chu vi hình chữ nhật tim: 94,190'],size=7.2)
boxnote(fig,315,209,97,53,'MẶT VÁCH GIỚI HẠN (m)',[
 'Ngoài Tây:  X = -11,995','Ngoài Đông: X = +11,995','Ngoài Bắc: Y = +12,225','Lan can:    Y = -14,675',
 'Khối giữa: X = ±10,075','Khối giữa: Y = +9,825 / -13,325'],size=7.2)
boxnote(fig,315,150,97,62,'VÍ DỤ HOME -> X03.06',[
 'Home: (8,000; 10,500) m.','Đích: (-11,035; -10,750) m.','Bắc -> Tây: khoảng 41,335 m.','Đông -> Nam -> Tây: 53,905 m.',
 'Tính dọc tim, gồm đoạn nối Home.','Đường thực có thể bo góc / né cản.','Các số này không phải chiều dài','quỹ đạo bắt buộc robot phải đi.'],size=7.1)
boxnote(fig,315,82,97,44,'ĐỌC KÍCH THƯỚC',[
 'Mũi tên xanh: bề rộng thông thủy.','Nét đứt nâu: tim đường tham chiếu.','Đen: tường; xanh đậm: cửa đóng.','Vòng HL phủ bì: 24,290 x 27,200 m.','Số đo ghi bằng m, có 3 số lẻ.'],size=7.2)
fig.canvas.draw();mm_per_m=(ax.transData.transform((1,0))[0]-ax.transData.transform((0,0))[0])/fig.dpi*25.4;assert abs(mm_per_m-1000/125)<1e-6;scales.append(mm_per_m)
fig.savefig(TMP/'sheet_02_geometry.pdf');fig.savefig(OUT/'iuh_x03_hanh_lang.svg');plt.close(fig)
data={'source_world':str(SRC),'sha256':hashlib.sha256(SRC.read_bytes()).hexdigest(),'unit':'m','corridor_clear_widths':widths,'building_wall_bbox':bounds,'building_wall_bbox_size':[bounds['xmax']-bounds['xmin'],bounds['ymax']-bounds['ymin']], 'corridor_loop_outer_faces':loop,'corridor_loop_outer_size':[loop['xmax']-loop['xmin'],loop['ymax']-loop['ymin']], 'core_outer_faces':core,'core_outer_size':[core['xmax']-core['xmin'],core['ymax']-core['ymin']],'core_clear_size':[inner_clear_w,inner_clear_h],'core_rooms_clear_heights':rooms_clear,'corridor_centers':center,'centerline_rectangle_size':[center['east']-center['west'],center['north']-center['south']],'verified_physical_mm_per_world_m':scales,'simulation_geometry_only':True}
(DOC/'dimensions.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print(json.dumps(data,ensure_ascii=False,indent=2))
