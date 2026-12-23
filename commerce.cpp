// Perspective product renderer. Length units are half a phone width.
#include <cstdio>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <algorithm>
#include <string>
using namespace std;
constexpr float PI=3.14159265f;
struct V{
 float x,y,z;
 V operator+(V b)const{return{x+b.x,y+b.y,z+b.z};}
 V operator-(V b)const{return{x-b.x,y-b.y,z-b.z};}
 V operator*(float a)const{return{x*a,y*a,z*a};}
 float dot(V a)const{return x*a.x+y*a.y+z*a.z;}
 V unit()const{return *this*(1/sqrtf(dot(*this))); }
 V cross(V a)const{return{y*a.z-z*a.y,z*a.x-x*a.z,x*a.y-y*a.x};}
};
V white={255,255,255},gold={224,161,82},blue={74,206,234};
float sq(float x){return x*x;}
float sat(float x){return clamp(x,0.f,1.f);}
float smooth(float x){x=sat(x);return x*x*(3-2*x);}
V mix(V a,V b,float u){return a+(b-a)*sat(u);}
float randomUnit(int i,int j){unsigned n=unsigned(i)*2342621u+unsigned(j)*198793u;n=(n^(n>>13))*1274126177u;return (n^(n>>16))/4294967296.f;}
float box(float x,float y,float a,float b,float r){
 x=abs(x)-a+r;y=abs(y)-b+r;
 return min(max(x,y),0.f)+sqrtf(sq(max(x,0.f))+sq(max(y,0.f)))-r;
}
unsigned char screen[2000][1000][3],dial[768][768];
float line(float x,float y,float a,float len,float w){
 float along=x*sinf(a)+y*cosf(a);
 return sat(.5f+min({w-abs(x*cosf(a)-y*sinf(a)),len-along,along+.115f})*350);
}
V face(float x,float y,float t,float view){
 float r=sqrtf(x*x+y*y),a=atan2f(x,y);
 float spec=.5f+.5f*cosf(a*2+view*2+.5f);
 float sheen=cosf(a*6+view*4)*.24f+spec*.71f+.04f;
 V metal=V{46,53,65}+V{201,188,162}*(.36f+sheen);
 if(r>.946f)return metal*(.73f+.24f*cosf(105*(r-.948f)));
 if(r>.881f)return gold*(.45f+sheen+.15f*sinf(a*120));
 if(r>.84f)return V{18,26,29};
 V c=V{4,14,24}+V{21,62,78}*(.12f+.86f*spec+.08f*sinf(a*183))*(1.2f-.56f*r);
 float tick=abs(remainderf(a,PI/30));
 float hour=abs(remainderf(a,PI/6));
 if(r>.774f&&tick<.008f)c=white*.8f;
 if(r>.622f&&r<.765f&&hour<.032f)c=hour<.021f?V{239,237,199}:gold;
 if(abs(x-.52f)<.074f&&abs(y)<.052f)c=V{5,9,11};
 int i=clamp(int(384+x*465),0,767),j=clamp(int(384-y*465),0,767);
 c=mix(c,white,dial[j][i]/255.f);
 for(float angle:{-.93f,1.047f}){
  float len=angle<0?.493f:.69f;
  c=mix(c,{4,7,9},line(x-.018f,y+.027f,angle,len,.038f)*.84f);
  c=mix(c,gold,line(x,y,angle,len,.032f));
  c=mix(c,white,line(x,y,angle,len-.044f,.015f));
 }
 c=mix(c,{255,114,49},line(x,y,2.4f+t*PI/30,.775f,.006f));
 if(r<.053f)c=gold*(1.2f-r*8);
 return c+V{50,69,78}*sat(.85f-abs(x+.54f*y+view*.6f+.3f)*1.82f);
}
V band(float x,float y,float view){
 float a=abs(x),b=abs(y);
 float w=.486f-.042f*sat(b-1);
 if(a>w)return {};
 float k=remainderf(b,.212f);
 float edge=min(w-a,.106f-abs(k));
 float n=.55f+.23f*cosf(10*x+view*4)+.125f*cosf(26*x+view*7);
 if(a<.225f)n=.43f+.36f*cosf(8*x-view*3);
 if(abs(a-.225f)<.009f||edge<.006f)n=.11f;
 if(edge>.006f&&edge<.013f)n=1;
 return V{201,208,216}*(n+.065f*sinf(y*895));
}
V listing(float x,float y,float t,float view){
 V c={242,238,229};
 if(abs(y)<.91f){
  x/=.32f;y/=.32f;float r=x*x+y*y;
  float shadow=sat((1.28f-sq(x-.055f)-sq(y+.1f))*2.5f);
  c=c*(1-.24f*max(shadow,sat((.75f-abs(x-.04f))*4)));
  if(r<=1)c=face(x,y,t,view);
  else if(abs(x)<.48f)c=band(x,y,view);
  else if(x>0&&x<1.106f&&abs(y)<.112f)c=gold*(.7f+.23f*cosf(101*y));
 }
 return c;
}
struct Shot{int mode;float t,u,dist,turn,down,touch,wait;};
V wrist(V ro,V ray,float t,float rot){
 // Intersect front crystal, case wall and independent segmented bracelet.
 V x={cosf(rot),0,-sinf(rot)},y={0,1,0},z={sinf(rot),0,cosf(rot)};
 auto local=[&](V v){return V{x.dot(v),y.dot(v),z.dot(v)};};
 V o=local(ro),d=local(ray);
 V q=o+d*(-o.z/d.z);
 if(q.x*q.x+q.y*q.y<=1)return face(q.x,q.y,t,rot);
 float a=sq(d.x)+sq(d.y),b=o.x*d.x+o.y*d.y,h=b*b-a*(sq(o.x)+sq(o.y)-1);
 if(h>0&&a>.00001f){
  V side=o+d*((-b-sqrtf(h))/a);
  if(side.z<0&&side.z>-.31f){
   float edge=side.z>-.07f?.55f+.37f*cosf(atan2f(side.x,side.y)*130):.5f;
   return V{193,189,178}*(edge+.3f*cosf(7*side.y+rot*3));
  }
 }
 V strap=o+d*((-.17f-o.z)/d.z);
 if(abs(strap.x)<.48f&&abs(strap.y)<3.4f)return band(strap.x,strap.y,rot);
 if(strap.x>.91f&&strap.x<1.11f&&abs(strap.y)<.11f)return gold*(.59f+.19f*cosf(127*strap.y));
 return V{9,14,23}+V{70,100,122}*sat(1.1f-.45f*sqrtf(sq(q.x+.89f)+sq(q.y-.4f)));
}
V phone(float x,float y,float t,float view,float wait,float tap,int i,int j){
 float border=box(x,y,1,2,.278f);
 if(border>-.023f)return V{144,153,163}*(.84f+.29f*cosf(x*4+view*2+y*2)+.3f*sin(155*border));
 if(border>-.077f)return V{8,10,15};
 if(box(x,y-1.79f,.21f,.054f,.052f)<0)return V{2,6,8};
 int u=clamp(int(500+x*543),0,999),v=clamp(int(1000-y*521),0,1999);
 auto p=screen[v][u];
 V c={(float)p[0],(float)p[1],(float)p[2]};
 if(v>290&&v<1240)c=listing(x,(y-.43f),t,view);
 if(tap>0){
  float r=sqrtf(sq(x-.4f)+sq(y+1.3f));
  c=mix(c,blue,sat(1-abs(r-.56f*tap)*35)*(1-tap));
 }
 if(wait>0){
  float a=atan2f(x,y)+t*5+randomUnit(i,j)*6;
  V cover={12,26,40};
  if(abs(sqrtf(x*x+y*y)-.24f)<.019f)cover=mix(cover,blue,.53f+.47f*cosf(a));
  c=mix(c,cover,wait*.92f);
 }
 return c+V{30,34,37}*sat(1-abs(view*1.5f+.5f*x-.23f*y+.36f)*3);
}
// Tapered distal phalanx with a curved, translucent nail and fingertip contact shadow.
V finger(V c,float x,float y,float lift,float tone){
 float u=(x-.38f)*.69f-(y+1.32f)*.724f+lift*.74f;
 float v=(x-.38f)*.724f+(y+1.32f)*.69f-lift*.06f;
 float rad=.244f+.055f*sat(u)+.02f*cosf(u*6);
 float h=sq(v/rad)+sq(min(0.f,u-.16f)/.26f);
 c=c*(1-.33f*sat((1.9f-h)*.84f));
 if(h>1)return c;
 float n=sqrtf(1-h);
 V skin=mix({237,166,121},{134,71,47},tone);
 float crease=.12f*sat(1-abs(u-.72f-.49f*v*v)*95)+.07f*sat(1-abs(u-.76f-.36f*v*v)*95);
 V col=skin*(.47f+.5f*n+.19f*v/rad-crease)+V{27,13,9};
 float nail=box(u-.192f,v-.036f,.193f,.165f,.116f);
 if(nail<.016f){
  V polish=mix({255,194,170},{190,116,98},tone);
  polish=polish*(.84f+.16f*n+.09f*sin(8*v))+V{48,47,46}*sat(1-abs(v-.115f)*34);
  if(u<.047f)polish=mix(polish,white,.27f);
  col=mix(col,polish,sat(-nail*110));
 }
 return mix(c,col,sat((1-h)*24));
}
void frame(Shot s,unsigned char*out){
 V ro={s.dist*sinf(s.turn),-s.dist*s.down,s.dist*cosf(s.turn)};
 V forward=(V{0,s.mode==0?-.59f:-.13f,0}-ro).unit(),right=forward.cross({0,1,0}).unit(),up=right.cross(forward);
 for(int py=0;py<1920;py++)for(int px=0;px<1080;px++){
  float a=(px-540)/1920.f,b=(960-py)/1920.f;
  V ray=forward+right*a+up*b;
  V p=ro+ray*(-ro.z/ray.z);
  float x=p.x,y=p.y;
  V c;
  if(s.mode==1)c=wrist(ro,ray,s.t,s.turn*-.9f);
  else{
   int i=s.mode==2?roundf(x/2.49f):0,j=s.mode==2?roundf(y/4.45f):0;
   x-=2.49f*i;y-=4.45f*j;
   bool many=s.mode==2;
   float variation=randomUnit(i,j);
   float angle=many?.14f*(variation-.5f):0;
   float old=x;x+=y*angle;y-=old*angle;
   float r=box(x,y,1,2,.278f);
   if(many){
    c=V{11,20,30}+V{11,17,24}*variation;
   }else{
    float wood=y+.16f*x+.033f*sinf(2*x+.7f*y);
    float grain=.04f*sinf(wood*82+.7f*sinf(wood*107))+.025f*sinf(wood*275)+.03f*sinf(wood*27);
    c=V{155,95,58}*(clamp(.75f+.1f*x+.12f*y,.26f,1.5f)+grain);
    c=c*(1-.53f*sat((.54f-r)*2.2f));
   }
   if(r<0&&(many||(!i&&!j))){
    float wait=s.wait;
    if(many&&s.touch<0)wait=sat(wait*2-variation);
    c=phone(x,y,s.t,s.turn+angle,wait,s.touch,i,j);
    if(many)c=c*(.65f+.35f*variation);
   }else if((many||(!i&&!j))&&box(x+.19f*ray.x/ray.z,y+.19f*ray.y/ray.z,1,2,.278f)<0)c=V{47,50,53};
   if(!many&&s.touch>=0)c=finger(c,p.x,p.y,abs(s.touch-.25f)*2,.48f);
  }
  float vign=1-.54f*(a*a+b*b);
  c=c*vign;
  int k=(py*1080+px)*3;
  out[k]=clamp(c.x,0.f,255.f);out[k+1]=clamp(c.y,0.f,255.f);out[k+2]=clamp(c.z,0.f,255.f);
 }
}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 auto load=[&](string path,void*data,size_t n){
  FILE*f=fopen((string(argv[1])+"/"+path).c_str(),"rb");
  if(!f||fread(data,1,n,f)!=n)exit(3);
  fclose(f);
 };
 load("screen.rgb",screen,sizeof(screen));load("dial.gray",dial,sizeof(dial));
 FILE*in=fopen(argv[2],"r");if(!in)return 4;
 vector<Shot> list;Shot s;
 while(fscanf(in,"%d%f%f%f%f%f%f%f",&s.mode,&s.t,&s.u,&s.dist,&s.turn,&s.down,&s.touch,&s.wait)==8)list.push_back(s);
 #pragma omp parallel for ordered schedule(dynamic,1) num_threads(6)
 for(int i=0;i<(int)list.size();i++){
  vector<unsigned char>rgb(1080*1920*3);
  frame(list[i],rgb.data());
  #pragma omp ordered
  {
   fwrite(rgb.data(),1,rgb.size(),stdout);
   if(i%48==0)fprintf(stderr,"shot %d\n",i);
  }
 }
}
