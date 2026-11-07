#include <atomic>
#include <gz/sim/components/Model.hh>
#include "adam_dynamic_obstacles/wander_grid.hpp"
#include <cmath>
#include <optional>
#include <gz/sim/components/Pose.hh>
#include <gz/sim/components/Visual.hh>
#include <chrono>
#include <gz/common/Console.hh>
#include <gz/msgs/boolean.pb.h>
#include <gz/msgs/double_v.pb.h>
#include <gz/plugin/Register.hh>
#include <gz/sim/Model.hh>
#include <gz/sim/System.hh>
#include <gz/sim/Util.hh>
#include <gz/sim/components/ContactSensorData.hh>
#include <gz/sim/components/ParentEntity.hh>
#include <gz/sim/components/Collision.hh>
#include <gz/sim/components/Name.hh>
#include <gz/transport/Node.hh>
#include "adam_dynamic_obstacles/trajectory.hpp"

namespace adam_dynamic_obstacles
{
class WanderV6 : public gz::sim::System,public gz::sim::ISystemConfigure,
  public gz::sim::ISystemPreUpdate,public gz::sim::ISystemPostUpdate
{
public:
  void Configure(const gz::sim::Entity & entity,const std::shared_ptr<const sdf::Element> & sdf,
    gz::sim::EntityComponentManager & ecm,gz::sim::EventManager &) override
  {
    model=gz::sim::Model(entity);
    try{
      if(!model.Valid(ecm) || !model.Static(ecm))throw std::invalid_argument("attach only to scripted static proxy model");
      name=model.Name(ecm);
      if(name.rfind("adam_dynamic_",0)!=0)throw std::invalid_argument("refusing non-proxy model");
      if(name.rfind("adam_dynamic_crowd_",0)!=0)throw std::invalid_argument("not a crowd model");
      seed=sdf->Get<unsigned>("seed");rng.seed(seed);
      grid.load(sdf->Get<double>("grid_x"),sdf->Get<double>("grid_y"),sdf->Get<double>("grid_resolution"),sdf->Get<int>("grid_width"),sdf->Get<int>("grid_height"),sdf->Get<std::string>("grid_data"));
      body=model.LinkByName(ecm,"body");
      if(body==gz::sim::kNullEntity)throw std::invalid_argument("missing body link");
      collision=ecm.EntityByComponents(gz::sim::components::ParentEntity(body),gz::sim::components::Name("body_collision"),gz::sim::components::Collision());
      if(collision==gz::sim::kNullEntity)throw std::invalid_argument("missing collision");
      if(!ecm.Component<gz::sim::components::ContactSensorData>(collision))ecm.CreateComponent(collision,gz::sim::components::ContactSensorData());
      auto initial=gz::sim::worldPose(entity,ecm).Pos();
      if(!grid.valid(grid.index({initial.X(),initial.Y()})))throw std::invalid_argument("spawn outside wander grid");
      const auto prefix="/model/"+name+"/motion";
      publisher=node.Advertise<gz::msgs::Double_V>(prefix+"/state");
      if(!node.Advertise(prefix+"/enable",&WanderV6::Enable,this))throw std::runtime_error("service advertise failed");
      for(const auto & limb_name:{"left_leg","right_leg","left_arm","right_arm"}){
        const auto link=model.LinkByName(ecm,limb_name);
        if(link==gz::sim::kNullEntity)throw std::invalid_argument("missing pedestrian limb");
        std::vector<std::pair<gz::sim::Entity,gz::math::Pose3d>> part;
        for(auto visual:ecm.ChildrenByComponents(link,gz::sim::components::Visual())){
          auto pose=ecm.Component<gz::sim::components::Pose>(visual);
          if(pose)part.push_back({visual,pose->Data()});
        }
        if(part.empty())throw std::invalid_argument("pedestrian limb has no visuals");
        limbs.push_back(part);
      }
      last_position=initial;facing=-M_PI/2;
      valid=true;gzmsg<<"ADAM scripted proxy ready: "<<name<<" (paused)\n";
    }catch(const std::exception & e){gzerr<<"ADAM proxy rejected: "<<e.what()<<"\n";}
  }
  bool Enable(const gz::msgs::Boolean & request,gz::msgs::Boolean & reply)
  {
    requested.store(request.data());reply.set_data(true);return true;
  }
  void PreUpdate(const gz::sim::UpdateInfo & info,gz::sim::EntityComponentManager & ecm) override
  {
    if(!valid || info.paused)return;
    const double dt=std::chrono::duration<double>(info.dt).count();
    if(dt<0){requested=false;done=true;return;}
    if(!requested.load())return;
    elapsed+=dt;decision_elapsed+=dt;yield_elapsed+=dt;
    auto current_pose=gz::sim::worldPose(model.Entity(),ecm);XY current={current_pose.Pos().X(),current_pose.Pos().Y()};
    if(decision_elapsed>=.10){
      decision_elapsed=0.;others.clear();robot.reset();
      ecm.Each<gz::sim::components::Model,gz::sim::components::Name>([&](const gz::sim::Entity & e,const auto *,const auto * n){
        if(e!=model.Entity()&&(n->Data()=="adam_robot"||n->Data().rfind("adam_dynamic_",0)==0)){
          auto p=gz::sim::worldPose(e,ecm).Pos();
          if(n->Data()=="adam_robot")robot=XY{p.X(),p.Y()};else others.push_back({p.X(),p.Y()});
        }return true;
      });
      if(wait_left<=0. && (path.empty()||yield_elapsed>reroute_after)){
        auto blockers=others;if(robot)blockers.push_back(*robot);
        path=grid.random_path(current,rng,blockers,2.);next=0;
        if(path.empty())wait_left=1.;
        if(!path.empty()){
          goal=path.back();++goals;target_speed=std::uniform_real_distribution<double>(.25,.50)(rng);
          reroute_after=std::uniform_real_distribution<double>(4.,8.)(rng);yield_elapsed=0.;
        }
      }
    }
    if(wait_left>0.){wait_left-=dt;speed=0.;return;}
    if(path.empty()){speed=0.;return;}
    while(next<path.size()&&distance(current,path[next])<.07)++next;
    if(next==path.size()){
      path.clear();speed=0.;wait_left=std::uniform_real_distribution<double>(.5,3.)(rng);yield_elapsed=0.;return;
    }
    XY destination=path[next];double d=distance(current,destination);double desired=target_speed;
    // Slow at corners; acceleration bounded. Fixed grid prevents wall cutting.
    if(next+1<path.size()&&d<.45)desired=std::min(desired,.28);
    speed=std::min(desired,speed+.45*dt);double step=std::min(d,speed*std::min(dt,.03));
    XY candidate={current[0]+(destination[0]-current[0])*step/d,current[1]+(destination[1]-current[1])*step/d};
    XY ahead={current[0]+(destination[0]-current[0])*std::min(d,.35)/d,current[1]+(destination[1]-current[1])*std::min(d,.35)/d};
    blocked=!grid.clear(current,candidate);
    for(auto person:others)if(distance(candidate,person)<.67||distance(ahead,person)<.62)blocked=true;
    if(robot&&(distance(candidate,*robot)<.95||distance(ahead,*robot)<.90))blocked=true;
    if(blocked){speed=0.;return;}
    yield_elapsed=0.;auto p=gz::math::Vector3d(candidate[0],candidate[1],0.);
    auto delta=p-last_position;
    if(delta.Length()>1e-7){
      facing=std::atan2(delta.Y(),delta.X());distance_walked+=delta.Length();
      const double swing=.12*std::sin(distance_walked*2*M_PI/.55);
      for(size_t i=0;i<limbs.size();++i){
        const double sign=(i%2==0)?1.:-1.,pitch=i<2?sign*swing:-sign*swing*1.1;
        for(const auto & visual:limbs[i]){
          ecm.SetComponentData<gz::sim::components::Pose>(visual.first,gz::math::Pose3d(0,0,0,0,pitch,0)*visual.second);
          ecm.SetChanged(visual.first,gz::sim::components::Pose::typeId,gz::sim::ComponentState::OneTimeChange);
        }
      }
    }
    last_position=p;model.SetWorldPoseCmd(ecm,gz::math::Pose3d(p[0],p[1],p[2],0,0,facing));
  }

  void PostUpdate(const gz::sim::UpdateInfo & info,const gz::sim::EntityComponentManager & ecm) override
  {
    if(!valid || info.paused)return;
    const double now=std::chrono::duration<double>(info.simTime).count();
    bool contacts_available=false;unsigned robot_contacts=0,people_contacts=0,wall_contacts=0;
    auto data=ecm.Component<gz::sim::components::ContactSensorData>(collision);
    if(data){
      contacts_available=true;
      auto belongs_to_robot=[&](gz::sim::Entity entity){
        for(unsigned i=0;i<6 && entity!=gz::sim::kNullEntity;++i){
          auto n=ecm.Component<gz::sim::components::Name>(entity);if(n && n->Data()=="adam_robot")return true;
          auto parent=ecm.Component<gz::sim::components::ParentEntity>(entity);entity=parent?parent->Data():gz::sim::kNullEntity;
        }return false;
      };
      auto ancestor_name=[&](gz::sim::Entity e){
        for(unsigned i=0;i<6&&e!=gz::sim::kNullEntity;++i){
          auto n=ecm.Component<gz::sim::components::Name>(e);
          if(ecm.Component<gz::sim::components::Model>(e))return n?n->Data():std::string{};
          auto p=ecm.Component<gz::sim::components::ParentEntity>(e);e=p?p->Data():gz::sim::kNullEntity;
        }return std::string{};
      };
      for(const auto & c:data->Data().contact()){
        if(belongs_to_robot(c.collision1().id())||belongs_to_robot(c.collision2().id()))++robot_contacts;
        auto a=ancestor_name(c.collision1().id()),b=ancestor_name(c.collision2().id());auto other=a==name?b:a;
        if(other.rfind("adam_dynamic_",0)==0)++people_contacts;
        else if(other!="ground_plane"&&other!="adam_robot"&&other!=name)++wall_contacts;
      }
    }
    people_contact_steps+=people_contacts>0;wall_contact_steps+=wall_contacts>0;
    contact_steps+=robot_contacts>0;
    if(now>=last_publish && now-last_publish<.05)return;
    last_publish=now;
    gz::msgs::Double_V msg;
    msg.add_data(now);  // Double_V has no Header: first field is sim time.
    auto pose=gz::sim::worldPose(model.Entity(),ecm);
    for(double v:{elapsed,pose.Pos().X(),pose.Pos().Y(),pose.Pos().Z(),pose.Rot().Yaw(),requested.load()?1.:0.,done.load()?1.:0.,contacts_available?1.:0.,static_cast<double>(contact_steps)})msg.add_data(v);
    for(double v:{goal[0],goal[1],speed,static_cast<double>(goals),blocked?1.:0.,static_cast<double>(people_contact_steps),static_cast<double>(wall_contact_steps),static_cast<double>(seed)})msg.add_data(v);
    publisher.Publish(msg);
  }
private:
  gz::sim::Model model;gz::sim::Entity body=gz::sim::kNullEntity,collision=gz::sim::kNullEntity;unsigned long contact_steps=0;
  gz::transport::Node node;gz::transport::Node::Publisher publisher;
  std::vector<std::vector<std::pair<gz::sim::Entity,gz::math::Pose3d>>> limbs;gz::math::Vector3d last_position;double distance_walked=0.,facing=0.;
  WanderGrid grid;std::mt19937 rng;unsigned seed=0,goals=0;std::vector<XY> path,others;size_t next=0;
  std::optional<XY> robot;XY goal{0.,0.};double speed=0.,target_speed=.3,wait_left=0.,decision_elapsed=0.,yield_elapsed=0.,reroute_after=5.;
  unsigned long people_contact_steps=0,wall_contact_steps=0;bool blocked=false;
  std::string name;bool valid=false;double elapsed=0.,last_publish=-1.;
  std::atomic<bool> requested{false},done{false};
};
}
GZ_ADD_PLUGIN(adam_dynamic_obstacles::WanderV6,gz::sim::System,
  adam_dynamic_obstacles::WanderV6::ISystemConfigure,adam_dynamic_obstacles::WanderV6::ISystemPreUpdate,
  adam_dynamic_obstacles::WanderV6::ISystemPostUpdate)
GZ_ADD_PLUGIN_ALIAS(adam_dynamic_obstacles::WanderV6,"adam_dynamic_obstacles::WanderV6")
