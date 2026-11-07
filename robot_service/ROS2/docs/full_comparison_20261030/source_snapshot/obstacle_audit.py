"""Read-only geometry for conservative planar footprint clearance auditing."""
import math


def footprint(pose):
    c,s=math.cos(pose['yaw']),math.sin(pose['yaw'])
    return [(pose['x']+c*x-s*y,pose['y']+s*x+c*y)
            for x,y in [(-.27,-.26),(.27,-.26),(.27,.26),(-.27,.26)]]


def polygon_distance(a,b):
    separated=False
    for polygon in (a,b):
        for u,v in zip(polygon,polygon[1:]+polygon[:1]):
            nx,ny=-(v[1]-u[1]),v[0]-u[0]
            pa=[nx*x+ny*y for x,y in a];pb=[nx*x+ny*y for x,y in b]
            if max(pa)<min(pb) or max(pb)<min(pa):separated=True
    if not separated:return 0.
    def point_segment(p,u,v):
        dx,dy=v[0]-u[0],v[1]-u[1]
        t=max(0.,min(1.,((p[0]-u[0])*dx+(p[1]-u[1])*dy)/(dx*dx+dy*dy)))
        return math.hypot(p[0]-u[0]-t*dx,p[1]-u[1]-t*dy)
    return min(point_segment(p,u,v) for first,second in [(a,b),(b,a)]
               for p in first for u,v in zip(second,second[1:]+second[:1]))


def obstacle_clearance(pose):
    return polygon_distance(footprint(pose),[(1.8,10.865),(2.2,10.865),(2.2,11.185),(1.8,11.185)])
