// Persistent, whitelist-scoped Gazebo RPC client. No ADAM velocity commands.
#include <gz/transport/Node.hh>
#include <gz/msgs/scene.pb.h>
#include <gz/msgs/empty.pb.h>
#include <gz/msgs/entity_factory.pb.h>
#include <gz/msgs/entity.pb.h>
#include <gz/msgs/boolean.pb.h>
#include <gz/msgs/double_v.pb.h>
#include <nlohmann/json.hpp>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <mutex>
#include <regex>
#include <thread>
using Json=nlohmann::json;
using Clock=std::chrono::steady_clock;
const std::string world="/world/iuh_x03_world";
bool owned(const std::string & n){
 return std::regex_match(n,std::regex("adam_dynamic_(crossing|opposing|balcony|following)(_[0-9]{19})?")) ||
        std::regex_match(n,std::regex("adam_dynamic_crowd_0[1-6]"));
}
template<class Request,class Reply>
bool request(gz::transport::Node & node,const std::string & service,const Request & req,Reply & reply,unsigned timeout=4000){
 bool result=false;return node.Request(service,req,timeout,reply,result)&&result;
}
gz::msgs::Scene scene(gz::transport::Node & node){
 for(int i=0;i<3;++i){
  gz::msgs::Scene reply;
  if(request(node,world+"/scene/info",gz::msgs::Empty(),reply,5000)&&reply.model_size())return reply;
  std::this_thread::sleep_for(std::chrono::milliseconds(100));
 }
 throw std::runtime_error("Scene RPC unavailable");
}
bool present(gz::transport::Node & node,const std::string & name){
 auto snapshot=scene(node);
 for(const auto & m:snapshot.model())if(m.name()==name)return true;
 return false;
}
int main(){
 if(!std::getenv("GZ_PARTITION")){std::cerr<<"Explicit GZ_PARTITION required\n";return 2;}
 gz::transport::Node node;
 std::this_thread::sleep_for(std::chrono::milliseconds(300));
 std::cout<<Json({{"ready",true}}).dump()<<std::endl;
 std::string line;
 while(std::getline(std::cin,line)){
  try{
   Json command=Json::parse(line),answer;
   std::string op=command.at("op"),name=command.value("name",std::string());
   if(op=="scene"||op=="scene_text"){
    auto s=scene(node);
    if(op=="scene_text")answer=s.DebugString();
    else{
     answer=Json::array();
     for(const auto & m:s.model()){
      bool person=false;for(const auto & l:m.link())if(l.name()=="left_leg")person=true;
      answer.push_back({{"name",m.name()},{"id",m.id()},{"xyz",{m.pose().position().x(),m.pose().position().y(),m.pose().position().z()}},{"appearance",person?"person":"proxy"}});
     }
    }
   }else{
    if(!owned(name))throw std::runtime_error("Refusing unrelated model");
    gz::msgs::Boolean reply;
    if(op=="spawn"){
     if(present(node,name))throw std::runtime_error("Model already present");
     gz::msgs::EntityFactory req;req.set_sdf(command.at("sdf").get<std::string>());req.set_allow_renaming(false);
     bool ok=request(node,world+"/create",req,reply);
     if(ok&&!reply.data())throw std::runtime_error("Model creation refused");
     if(!ok&&!present(node,name))throw std::runtime_error("Creation unconfirmed");
     answer=true;
    }else if(op=="remove"){
     if(!present(node,name))answer=false;
     else{
      gz::msgs::Entity req;req.set_name(name);req.set_type(gz::msgs::Entity::MODEL);
      bool ok=request(node,world+"/remove",req,reply);
      if(ok&&!reply.data())throw std::runtime_error("Removal refused");
      if(!ok&&present(node,name))throw std::runtime_error("Removal unconfirmed");
      answer=true;
     }
    }else if(op=="enable"){
     bool enabled=command.at("enabled").get<bool>();
     struct Evidence{std::mutex mutex;std::condition_variable cv;Clock::time_point stamp;bool active=false;};
     auto evidence=std::make_shared<Evidence>();std::string topic="/model/"+name+"/motion/state";
     node.Subscribe<gz::msgs::Double_V>(topic,[evidence](const gz::msgs::Double_V & state){
      if(state.data_size()<10)return;
      {std::lock_guard<std::mutex> lock(evidence->mutex);evidence->active=state.data(6)!=0.;evidence->stamp=Clock::now();}
      evidence->cv.notify_all();
     });
     auto began=Clock::now();gz::msgs::Boolean req;req.set_data(enabled);
     bool ok=request(node,"/model/"+name+"/motion/enable",req,reply,1000);
     bool confirmed=ok&&reply.data();
     if(!ok){
      std::unique_lock<std::mutex> lock(evidence->mutex);
      confirmed=evidence->cv.wait_for(lock,std::chrono::milliseconds(1200),[&]{return evidence->stamp>began&&evidence->active==enabled;});
     }
     node.Unsubscribe(topic);
     if(!confirmed)throw std::runtime_error("Motion command unconfirmed or refused");
     answer=true;
    }else throw std::runtime_error("Unknown operation");
   }
   std::cout<<Json({{"ok",true},{"result",answer}}).dump()<<std::endl;
  }catch(const std::exception & e){std::cout<<Json({{"ok",false},{"error",e.what()}}).dump()<<std::endl;}
 }
}
