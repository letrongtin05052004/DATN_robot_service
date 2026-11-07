#include <iostream>
#include "/opt/ros/jazzy/include/nav2_util/nav2_util/line_iterator.hpp"
int main(){int x0,y0,x1,y1;while(std::cin>>x0>>y0>>x1>>y1){for(nav2_util::LineIterator i(x0,y0,x1,y1);i.isValid();i.advance())std::cout<<i.getX()<<","<<i.getY()<<" ";std::cout<<"\n";}}
