#include <gtest/gtest.h>
#include "adam_dynamic_obstacles/wander_grid.hpp"
using namespace adam_dynamic_obstacles;
TEST(WanderGrid,RejectsInvalidData){WanderGrid g;EXPECT_THROW(g.load(0,0,.2,3,3,"111"),std::invalid_argument);}
TEST(WanderGrid,DetoursAndNeverCutsWalls){
 WanderGrid g;g.load(0,0,.2,7,7,"1111111" "1110111" "1110111" "1110111" "1110111" "1110111" "1111111");
 auto p=g.path({.2,.6},{1.,.6});ASSERT_FALSE(p.empty());XY last{.2,.6};for(auto q:p){EXPECT_TRUE(g.clear(last,q));last=q;}EXPECT_NEAR(last[0],1.,1e-8);
 EXPECT_FALSE(g.clear({.2,.6},{1.,.6}));
}
TEST(WanderGrid,SameSeedReplaysChoicesAndNewGoalsVary){
 WanderGrid g;g.load(0,0,.2,25,25,std::string(625,'1'));std::mt19937 a(31),b(31);XY start{2.,2.};std::vector<XY> goals;
 for(int i=0;i<5;++i){auto p=g.random_path(start,a),q=g.random_path(start,b);ASSERT_FALSE(p.empty());ASSERT_EQ(p,q);goals.push_back(p.back());}
 EXPECT_TRUE(std::any_of(goals.begin()+1,goals.end(),[&](auto p){return p!=goals[0];}));
}
TEST(WanderGrid,DynamicPeopleBlockNarrowPath){WanderGrid g;g.load(0,0,.2,12,1,std::string(12,'1'));EXPECT_TRUE(g.path({0.,0.},{2.,0.},{{1.,0.}}).empty());}
