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
const V emit[]={{},{},{35,231,355},{380,71,32},{58,339,195},{350,180,53}};
float sat(float x){return min(1.f,max(0.f,x));}
float sq(float x){return x*x;}
float shine(float a){a=sat(a);a*=a;a*=a;a*=a;return a*a;}
V shade(V p,V n,V v,int m,int shot){
 float facing=sat(n.dot(v));
 if(m>=2)return emit[m]*(.67f+.52f*facing);
 V refl=n*(2*facing)-v;
 V key=V{-4,-4,8}-p,rim=V{3,5,5}-p;
 float l=sat(n.dot(key.unit())),r=sat(n.dot(rim.unit()));
 float edge=sq(1-facing);
 V base=V{16,27,46}+V{47,79,108}*l+V{98,57,27}*r;
 float light=shine(refl.dot(key.unit()))+.8f*shine(refl.dot(V{.9f,-.2f,.3f}.unit()));
 V spec=V{125,187,231}*(light+.63f*edge)+V{235,146,64}*shine(refl.dot(rim.unit()));
 float bounce=sat(1-abs(p.x)*.27f)*sat(1-abs(p.y+.9f)*.38f);
 V color=base*(m?.85f:.26f)+spec*(m?.61f:.36f);
 color=color+emit[shot<2?2:shot<4?3:4]*(bounce*.12f);
 return color*(.56f+.44f*sat(p.z*3))*(.55f+.45f*sat(1-abs(p.y)*.08f));
}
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
void render(const vector<vector<Tri>>&model,const Object*obj,Camera cam,unsigned char*out){
 vector<Pixel> buf(W*H);
 float f=cam.lens*H/36;
 auto project=[&](V p){
  p=p-cam.pos;
  float d=-cam.back.dot(p);
  if(d<.16f)return V{0,0,-1};
  return V{W*.5f+f*cam.right.dot(p)/d,H*.5f-f*cam.up.dot(p)/d,1/d};
 };
 // A virtual set below the ground plane supplies planar reflections.
 for(int pass=0;pass<2;pass++){
  for(size_t i=0;i<model.size();i++){
   auto o=obj[i];
   if(o.scale<=0||o.p.z<0||(cam.shot>0&&o.p.y< -3.5f&&abs(o.p.x)>3.f))continue;
   V center=o.p;
   if(!pass)center.z=-center.z;
   for(auto &tri:model[i]){
    V n=tri.n;
    if(!pass)n.z=-n.z;
    auto world=[&](V a){if(!pass)a.z=-a.z;return center+a*o.scale;};
    V a=world(tri.a),b=world(tri.b),c=world(tri.c);
    V v=cam.pos-a;
    if(n.dot(v)<=0)continue;
    V p=project(a),q=project(b),r=project(c);
    if(min({p.z,q.z,r.z})<0)continue;
    if(max({p.x,q.x,r.x})<0||min({p.x,q.x,r.x})>=W||
       max({p.y,q.y,r.y})<0||min({p.y,q.y,r.y})>=H)continue;
    V col=shade(o.p,n,(cam.pos-center).unit(),int(o.m),int(cam.shot));
    draw(buf,p,q,r,col);
   }
  }
  if(pass)break;
  for(int y=0;y<H;y++){
   V dir=cam.up*((H*.5f-y)/f)-cam.back;
   for(int x=0;x<W;x++){
    auto &px=buf[y*W+x];
    V ray=dir+cam.right*((x-W*.5f)/f);
    float depth=-ray.z/cam.pos.z;
    if(depth>0){
     V pos=cam.pos+ray*(1/depth);
     float occlusion=sat(max(abs(pos.x)-1.05f,abs(pos.y+.65f)-.77f)*2);
     occlusion*=sat((sq(pos.x)+sq(pos.y-2.35f)-1)*.8f);
     float grid=abs(pos.x-roundf(pos.x))<.005f||abs(pos.y-roundf(pos.y))<.005f;
     px.color=(V{10,20,34}+V{14,20,24}*grid+px.color*(.13f+.32f*sat(1+ray.z)))*(.23f+.77f*occlusion);
    }else px.color=V{7,14,24}+V{17,32,45}*sat(1-ray.z*2);
    px.inv=0;
   }
  }
 }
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
int main(int argc,char**argv){
 if(argc!=5)return 2;
 FILE*f=fopen(argv[1],"rb");if(!f)return 1;
 auto read=[&](void*p,size_t n){if(fread(p,1,n,f)!=n)exit(3);};
 int n;read(&n,4);vector<vector<Tri>>model(n);
 for(auto& m:model){int count;read(&count,4);m.resize(count);read(m.data(),count*sizeof(Tri));}
 long offset=ftell(f);int step=atoi(argv[4]);
 int start=atoi(argv[2]),stop=atoi(argv[3]);
 #pragma omp parallel for ordered schedule(dynamic,1) num_threads(6)
 for(int i=start;i<stop;i+=step){
  Camera cam;vector<Object>objs(n);vector<unsigned char>rgb(W*H*3);
  #pragma omp critical
  {
   fseek(f,offset+i*(sizeof(cam)+n*sizeof(Object)),SEEK_SET);
   read(&cam,sizeof(cam));read(objs.data(),n*sizeof(Object));
  }
  render(model,objs.data(),cam,rgb.data());
  #pragma omp ordered
  {
   fwrite(rgb.data(),1,rgb.size(),stdout);
   if(i%48==0)fprintf(stderr,"frame %d\n",i);
  }
 }
}
