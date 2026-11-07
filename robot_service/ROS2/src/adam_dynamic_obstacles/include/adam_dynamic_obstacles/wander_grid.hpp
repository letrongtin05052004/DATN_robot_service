#pragma once
#include <algorithm>
#include <cmath>
#include <limits>
#include <queue>
#include <random>
#include <sstream>
#include <stdexcept>
#include <vector>
#include <array>
namespace adam_dynamic_obstacles {
using XY=std::array<double,2>;
inline double distance(XY a,XY b){return std::hypot(a[0]-b[0],a[1]-b[1]);}
struct WanderGrid {
 double ox=0,oy=0,res=.2;int width=0,height=0;std::vector<unsigned char> free;
 void load(double x,double y,double r,int w,int h,const std::string & data){
  if(!std::isfinite(x)||!std::isfinite(y)||!std::isfinite(r)||r<.1||r>.3||w<1||h<1||w*h>100000||static_cast<int>(data.size())!=w*h)throw std::invalid_argument("invalid wander grid");
  ox=x;oy=y;res=r;width=w;height=h;free.clear();
  for(char c:data){if(c!='0'&&c!='1')throw std::invalid_argument("invalid grid cell");free.push_back(c=='1');}
 }
 int index(XY p) const {int x=std::lround((p[0]-ox)/res),y=std::lround((p[1]-oy)/res);return x<0||y<0||x>=width||y>=height?-1:y*width+x;}
 XY point(int i) const{return {ox+(i%width)*res,oy+(i/width)*res};}
 bool valid(int i)const{return i>=0&&i<static_cast<int>(free.size())&&free[i];}
 bool clear(XY a,XY b,const std::vector<XY> & people={},double margin=.70)const {
  int steps=std::max(1,static_cast<int>(std::ceil(distance(a,b)/(.25*res))));
  for(int k=0;k<=steps;++k){double t=static_cast<double>(k)/steps;XY p={a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])};if(!valid(index(p)))return false;for(auto q:people)if(distance(p,q)<margin)return false;}
  return true;
 }
 std::vector<XY> path(XY start,XY goal,const std::vector<XY>& people={})const {
  int from=index(start),to=index(goal);if(!valid(from)||!valid(to))return {};
  std::vector<double> cost(free.size(),std::numeric_limits<double>::infinity());std::vector<int> parent(free.size(),-1);
  using Entry=std::pair<double,int>;std::priority_queue<Entry,std::vector<Entry>,std::greater<Entry>> queue;
  cost[from]=0.;queue.push({distance(point(from),point(to)),from});
  while(!queue.empty()){
   auto [f,i]=queue.top();queue.pop();if(f>cost[i]+distance(point(i),point(to))+1e-8)continue;if(i==to)break;
   int ix=i%width,iy=i/width;
   for(int dy=-1;dy<=1;++dy)for(int dx=-1;dx<=1;++dx){
    if(dx==0&&dy==0)continue;int x=ix+dx,y=iy+dy;if(x<0||y<0||x>=width||y>=height)continue;
    int j=y*width+x;if(!valid(j)||!clear(point(i),point(j),people))continue;
    double g=cost[i]+std::hypot(dx,dy)*res;
    if(g+1e-8<cost[j]){cost[j]=g;parent[j]=i;queue.push({g+distance(point(j),point(to)),j});}
   }
  }
  if(from!=to&&parent[to]<0)return {};
  std::vector<XY> raw;for(int i=to;i!=from;i=parent[i])raw.push_back(point(i));std::reverse(raw.begin(),raw.end());
  std::vector<XY> result;XY p=start;size_t begin=0;
  while(begin<raw.size()){size_t end=begin;while(end+1<raw.size()&&clear(p,raw[end+1],people))++end;result.push_back(raw[end]);p=raw[end];begin=end+1;}
  return result;
 }
 std::vector<XY> random_path(XY start,std::mt19937 & rng,const std::vector<XY> & people={},double min_dist=2.)const{
  if(free.empty())return {};std::uniform_int_distribution<int> pick(0,free.size()-1);
  for(int attempt=0;attempt<80;++attempt){int i=pick(rng);if(!valid(i)||distance(start,point(i))<min_dist)continue;auto result=path(start,point(i),people);if(!result.empty())return result;}
  return {};
 }
};
}
