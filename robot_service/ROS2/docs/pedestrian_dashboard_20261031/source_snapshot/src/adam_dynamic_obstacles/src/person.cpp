#include <atomic>
#include <cmath>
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
class PersonV5 : public gz::sim::System,public gz::sim::ISystemConfigure,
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
      for(auto wp=sdf->FindElement("waypoint");wp;wp=wp->GetNextElement("waypoint")){
        auto p=wp->Get<gz::math::Vector3d>("position");route.keys.push_back({wp->Get<double>("time"),{p.X(),p.Y(),p.Z()}});
      }
      loop=sdf->Get<bool>("loop",false).first;route.validate(loop,sdf->Get<double>("max_speed",.6).first);
      body=model.LinkByName(ecm,"body");
      if(body==gz::sim::kNullEntity)throw std::invalid_argument("missing body link");
      collision=ecm.EntityByComponents(gz::sim::components::ParentEntity(body),gz::sim::components::Name("body_collision"),gz::sim::components::Collision());
      if(collision==gz::sim::kNullEntity)throw std::invalid_argument("missing collision");
      if(!ecm.Component<gz::sim::components::ContactSensorData>(collision))ecm.CreateComponent(collision,gz::sim::components::ContactSensorData());
      auto initial=gz::sim::worldPose(entity,ecm).Pos();auto p=route.keys.front().p;
      if((initial-gz::math::Vector3d(p[0],p[1],p[2])).Length()>.001)throw std::invalid_argument("initial model pose differs from route");
      const auto prefix="/model/"+name+"/motion";
      publisher=node.Advertise<gz::msgs::Double_V>(prefix+"/state");
      if(!node.Advertise(prefix+"/enable",&PersonV5::Enable,this))throw std::runtime_error("service advertise failed");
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
    if(request.data() && done.load()){reply.set_data(false);return true;}
    requested.store(request.data());reply.set_data(true);return true;
  }
  void PreUpdate(const gz::sim::UpdateInfo & info,gz::sim::EntityComponentManager & ecm) override
  {
    if(!valid || info.paused)return;
    const double dt=std::chrono::duration<double>(info.dt).count();
    if(dt<0){requested=false;done=true;return;}
    if(requested.load() && !done.load()){
      elapsed+=dt;
      if(!loop && elapsed>=route.keys.back().t){elapsed=route.keys.back().t;done=true;requested=false;}
      auto p=route.sample(elapsed,loop);
      gz::math::Vector3d position(p[0],p[1],p[2]);
      auto delta=position-last_position;
      if(delta.Length()>1e-7){
        facing=std::atan2(delta.Y(),delta.X());distance+=delta.Length();
        const double swing=.12*std::sin(distance*2*M_PI/.55);
        for(size_t i=0;i<limbs.size();++i){
          const double sign=(i%2==0)?1.:-1.;
          const double pitch=i<2?sign*swing:-sign*swing*1.1;
          const gz::math::Pose3d rotation(0,0,0,0,pitch,0);
          for(const auto & visual:limbs[i]){
            ecm.SetComponentData<gz::sim::components::Pose>(visual.first,rotation*visual.second);
            ecm.SetChanged(visual.first,gz::sim::components::Pose::typeId,gz::sim::ComponentState::OneTimeChange);
          }
        }
      }
      last_position=position;
      model.SetWorldPoseCmd(ecm,gz::math::Pose3d(p[0],p[1],p[2],0,0,facing));
    }
  }
  void PostUpdate(const gz::sim::UpdateInfo & info,const gz::sim::EntityComponentManager & ecm) override
  {
    if(!valid || info.paused)return;
    const double now=std::chrono::duration<double>(info.simTime).count();
    bool contacts_available=false;unsigned robot_contacts=0;
    auto data=ecm.Component<gz::sim::components::ContactSensorData>(collision);
    if(data){
      contacts_available=true;
      auto belongs_to_robot=[&](gz::sim::Entity entity){
        for(unsigned i=0;i<6 && entity!=gz::sim::kNullEntity;++i){
          auto n=ecm.Component<gz::sim::components::Name>(entity);if(n && n->Data()=="adam_robot")return true;
          auto parent=ecm.Component<gz::sim::components::ParentEntity>(entity);entity=parent?parent->Data():gz::sim::kNullEntity;
        }return false;
      };
      for(const auto & c:data->Data().contact())if(belongs_to_robot(c.collision1().id()) || belongs_to_robot(c.collision2().id()))++robot_contacts;
    }
    contact_steps+=robot_contacts>0;
    if(now>=last_publish && now-last_publish<.05)return;
    last_publish=now;
    gz::msgs::Double_V msg;
    msg.add_data(now);  // Double_V has no Header: first field is sim time.
    auto pose=gz::sim::worldPose(model.Entity(),ecm);
    for(double v:{elapsed,pose.Pos().X(),pose.Pos().Y(),pose.Pos().Z(),pose.Rot().Yaw(),requested.load()?1.:0.,done.load()?1.:0.,contacts_available?1.:0.,static_cast<double>(contact_steps)})msg.add_data(v);
    publisher.Publish(msg);
  }
private:
  gz::sim::Model model;gz::sim::Entity body=gz::sim::kNullEntity,collision=gz::sim::kNullEntity;unsigned long contact_steps=0;
  gz::transport::Node node;gz::transport::Node::Publisher publisher;
  std::vector<std::vector<std::pair<gz::sim::Entity,gz::math::Pose3d>>> limbs;gz::math::Vector3d last_position;double distance=0.,facing=0.;
  Trajectory route;std::string name;bool valid=false,loop=false;double elapsed=0.,last_publish=-1.;
  std::atomic<bool> requested{false},done{false};
};
}
GZ_ADD_PLUGIN(adam_dynamic_obstacles::PersonV5,gz::sim::System,
  adam_dynamic_obstacles::PersonV5::ISystemConfigure,adam_dynamic_obstacles::PersonV5::ISystemPreUpdate,
  adam_dynamic_obstacles::PersonV5::ISystemPostUpdate)
GZ_ADD_PLUGIN_ALIAS(adam_dynamic_obstacles::PersonV5,"adam_dynamic_obstacles::PersonV5")
