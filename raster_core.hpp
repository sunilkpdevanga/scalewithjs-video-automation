#pragma once
// CPU rendering backend for the Blender bake. Output is packed RGB24.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>
using namespace std;
struct V {
 float x,y,z;
 V operator+(V b)const{return {x+b.x,y+b.y,z+b.z};}
 V operator-(V b)const{return {x-b.x,y-b.y,z-b.z};}
 V operator*(float a)const{return {x*a,y*a,z*a};}
 float dot(V b)const{return x*b.x+y*b.y+z*b.z;}
 V unit()const{return *this*(1/sqrtf(max(1e-10f,dot(*this))));}
};
struct Tri{V a,b,c,n;};
struct Object{V p;float scale,m;};
struct Camera{V pos;float lens,t,shot,u;V right,up,back;};
struct Pixel{V color;float inv;};
constexpr int W=1080,H=1920,K=8,B=W/K,D=H/K;
float sat(float x){return min(1.f,max(0.f,x));}
float sq(float x){return x*x;}
float shine(float a){a=sat(a);a*=a;a*=a;a*=a;return a*a;}
void draw(vector<Pixel>&buf,V a,V b,V c,V color){
 float area=(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 if(abs(area)<.001)return;
 int x0=max(0,(int)ceilf(min({a.x,b.x,c.x}))),x1=min(W-1,(int)max({a.x,b.x,c.x}));
 int y0=max(0,(int)ceilf(min({a.y,b.y,c.y}))),y1=min(H-1,(int)max({a.y,b.y,c.y}));
 if(x0>x1||y0>y1)return;
 float dx=(c.y-a.y)/area,dy=(a.x-c.x)/area,ex=(a.y-b.y)/area,ey=(b.x-a.x)/area;
 for(int y=y0;y<=y1;y++){
  float u=(x0-a.x)*dx+(y-a.y)*dy,v=(x0-a.x)*ex+(y-a.y)*ey;
  Pixel* row=&buf[y*W];
  for(int x=x0;x<=x1;x++,u+=dx,v+=ex){
   if(u<-.00001f||v<-.00001f||u+v>1.00001f)continue;
   float z=a.z+u*(b.z-a.z)+v*(c.z-a.z);
   if(z>row[x].inv)row[x]={color,z};
  }
 }
}
void blur(vector<V>&data,int radius){
 vector<V> tmp(B*D);
 for(int i=0;i<B*D;i++){
  V sum={};
  for(int k=-radius;k<=radius;k++)sum=sum+data[i-i%B+clamp(i%B+k,0,B-1)];
  tmp[i]=sum*(1.f/(2*radius+1));
 }
 for(int i=0;i<B*D;i++){
  V sum={};
  for(int k=-radius;k<=radius;k++)sum=sum+tmp[clamp(i/B+k,0,D-1)*B+i%B];
  data[i]=sum*(1.f/(2*radius+1));
 }
}
void finish(const vector<Pixel>&buf,unsigned char*out){
 vector<V> glow(B*D);
 for(int i=0;i<W*H;i++){
  V c=buf[i].color;
  int j=(i/W/K)*B+(i%W/K);
  if(max({c.x,c.y,c.z})>165)glow[j]=glow[j]+c*(1.f/(K*K));
 }
 blur(glow,2);blur(glow,2);
 auto wide=glow;blur(wide,7);blur(wide,6);
 auto channel=[](float x){return (unsigned char)clamp(x>202?202+53*(x-202)/(x-149):x,0.f,255.f);};
 for(int y=0;y<H;y++){
  for(int x=0;x<W;x++){
   int i=y*W+x;
   float u=max(0.f,x/float(K)-.5f),v=max(0.f,y/float(K)-.5f);
   int j=min(B-2,int(u))+B*min(D-2,int(v));
   u-=j%B;v-=j/B;
   auto sample=[&](const vector<V>&g){
    return (g[j]*(1-u)+g[j+1]*u)*(1-v)+(g[j+B]*(1-u)+g[j+B+1]*u)*v;
   };
   float vignette=1-.26f*sq((x-540)/540.f)-.48f*sq((y-960)/960.f);
   V c=(buf[i].color+sample(glow)*.54f+sample(wide)*.49f)*vignette;
   out[3*i]=channel(c.x);out[3*i+1]=channel(c.y);out[3*i+2]=channel(c.z);
  }
 }
}
