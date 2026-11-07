"""Capture only a verified app window's compositor pixmap, never the desktop."""
import ctypes as c,sys
from PIL import Image
x=c.CDLL('libX11.so.6');co=c.CDLL('libXcomposite.so.1')
class XImage(c.Structure):
 _fields_=[('width',c.c_int),('height',c.c_int),('xoffset',c.c_int),('format',c.c_int),('data',c.c_void_p),('byte_order',c.c_int),('bitmap_unit',c.c_int),('bitmap_bit_order',c.c_int),('bitmap_pad',c.c_int),('depth',c.c_int),('bytes_per_line',c.c_int),('bits_per_pixel',c.c_int)]
x.XOpenDisplay.argtypes=[c.c_char_p];x.XOpenDisplay.restype=c.c_void_p
x.XGetGeometry.argtypes=[c.c_void_p,c.c_ulong,c.POINTER(c.c_ulong),c.POINTER(c.c_int),c.POINTER(c.c_int),c.POINTER(c.c_uint),c.POINTER(c.c_uint),c.POINTER(c.c_uint),c.POINTER(c.c_uint)]
x.XGetImage.argtypes=[c.c_void_p,c.c_ulong,c.c_int,c.c_int,c.c_uint,c.c_uint,c.c_ulong,c.c_int];x.XGetImage.restype=c.POINTER(XImage)
x.XDestroyImage.argtypes=[c.POINTER(XImage)];x.XFreePixmap.argtypes=[c.c_void_p,c.c_ulong];x.XCloseDisplay.argtypes=[c.c_void_p]
co.XCompositeNameWindowPixmap.argtypes=[c.c_void_p,c.c_ulong];co.XCompositeNameWindowPixmap.restype=c.c_ulong
win=int(sys.argv[1],0);out=sys.argv[2];d=x.XOpenDisplay(None)
if not d:raise RuntimeError('No display')
pix=co.XCompositeNameWindowPixmap(d,win)
r=c.c_ulong();a=c.c_int();b=c.c_int();w=c.c_uint();h=c.c_uint();border=c.c_uint();depth=c.c_uint()
if not x.XGetGeometry(d,pix,c.byref(r),c.byref(a),c.byref(b),c.byref(w),c.byref(h),c.byref(border),c.byref(depth)):raise RuntimeError('Pixmap unavailable')
im=x.XGetImage(d,pix,0,0,w.value,h.value,c.c_ulong(-1).value,2);v=im.contents
assert v.bits_per_pixel==32 and v.byte_order==0
Image.frombytes('RGB',(v.width,v.height),c.string_at(v.data,v.bytes_per_line*v.height),'raw','BGRX',v.bytes_per_line,1).save(out)
x.XDestroyImage(im);x.XFreePixmap(d,pix);x.XCloseDisplay(d)
print(out,w.value,h.value)
