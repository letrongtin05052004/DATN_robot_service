#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <vector>
namespace adam_corridor_controller {
// True when (x,y) is inside the closed polygon or within `margin` of its edge.
// Empty/degenerate/non-finite input -> false: mask nothing, painting unchanged.
template<class P>
inline bool nearFootprint(double x,double y,const std::vector<P> & poly,double margin){
 if(poly.size()<3||!std::isfinite(x)||!std::isfinite(y)||!std::isfinite(margin)||margin<0.)return false;
 bool inside=false;double best=std::numeric_limits<double>::infinity();
 for(std::size_t i=0,j=poly.size()-1;i<poly.size();j=i++){
  const double xi=poly[i].x,yi=poly[i].y,xj=poly[j].x,yj=poly[j].y;
  if(!std::isfinite(xi)||!std::isfinite(yi))return false;
  if((yi>y)!=(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)inside=!inside;
  const double dx=xj-xi,dy=yj-yi,l2=dx*dx+dy*dy;
  const double s=l2>0.?std::clamp(((x-xi)*dx+(y-yi)*dy)/l2,0.,1.):0.;
  best=std::min(best,std::hypot(x-xi-s*dx,y-yi-s*dy));
 }
 return inside||best<=margin;
}
}
