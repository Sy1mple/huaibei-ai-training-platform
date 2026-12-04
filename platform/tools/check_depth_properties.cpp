#include <libobsensor/ObSensor.hpp>
#include <iostream>
#include <fstream>
#include <algorithm>
int main(){try{ob::Pipeline pipe;auto dev=pipe.getDevice();auto info=dev->getDeviceInfo();std::cout<<"DEVICE "<<info->name()<<" firmware "<<info->firmwareVersion()<<std::endl;
for(int id:{3,6,16,17,24,2025,2029}){try{auto prop=(OBPropertyID)id;if(dev->isPropertySupported(prop,OB_PERMISSION_READ)){std::cout<<"PROP_BOOL "<<id<<" "<<dev->getBoolProperty(prop)<<std::endl;}}catch(const ob::Error&e){std::cout<<"PROP_ERROR "<<id<<" "<<e.getMessage()<<std::endl;}}
for(int id:{75,79,99,2026}){try{auto prop=(OBPropertyID)id;if(dev->isPropertySupported(prop,OB_PERMISSION_READ)){std::cout<<"PROP_INT "<<id<<" "<<dev->getIntProperty(prop)<<std::endl;}}catch(const ob::Error&e){std::cout<<"PROP_ERROR "<<id<<" "<<e.getMessage()<<std::endl;}}
auto list=pipe.getStreamProfileList(OB_SENSOR_DEPTH);for(uint32_t i=0;i<list->count();i++){auto p=list->getProfile(i)->as<ob::VideoStreamProfile>();std::cout<<"PROFILE "<<p->width()<<" "<<p->height()<<" "<<p->fps()<<" format="<<p->format()<<std::endl;}
for(auto fmt:{OB_FORMAT_Y11,OB_FORMAT_Y12}){try{auto cfg=std::make_shared<ob::Config>();auto p=list->getVideoStreamProfile(640,400,fmt,30);cfg->enableStream(p);pipe.start(cfg);size_t best=0;int frames=0;for(int i=0;i<90;i++){auto fs=pipe.waitForFrames(1000);if(!fs)continue;auto d=fs->depthFrame();if(!d)continue;frames++;auto data=(const uint16_t*)d->data();size_t n=d->dataSize()/2;size_t nz=std::count_if(data,data+n,[](uint16_t v){return v>0;});if(nz>best){best=nz;std::ofstream f("/home/nvidia/ai-course/.diagnostics/camera/depth.raw",std::ios::binary);f.write((const char*)data,d->dataSize());std::cout<<"DEPTH_DATA format="<<d->format()<<" size="<<d->width()<<"x"<<d->height()<<" nonzero="<<nz<<" max="<<*std::max_element(data,data+n)<<" scale="<<d->getValueScale()<<std::endl;}}
pipe.stop();std::cout<<"RESULT requested_format="<<fmt<<" frames="<<frames<<" max_nonzero="<<best<<std::endl;}catch(const ob::Error&e){std::cout<<"MODE_ERROR "<<fmt<<" "<<e.getMessage()<<std::endl;try{pipe.stop();}catch(...){}}}
}catch(const std::exception&e){std::cerr<<e.what()<<std::endl;return 1;}}
