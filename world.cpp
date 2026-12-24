// Native portrait rasterization of Blender meshes and sampled world matrices.
#include "raster_core.hpp"
struct Mesh {V color; float gloss; vector<Tri> faces;};
struct Matrix {
 V x,y,z,p;
 V apply(V v)const{return p+x*v.x+y*v.y+z*v.z;}
};
V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 FILE *src=fopen(argv[1],"rb");
 if(!src)return 1;
 auto read=[&](auto &x){if(fread(&x,sizeof(x),1,src)!=1)exit(3);};
 int count,frames;
 read(count);read(frames);
 vector<Mesh> scene(count);
 for(auto &obj:scene){
  read(obj.color);read(obj.gloss);
  int size;read(size);obj.faces.resize(size);
  for(auto &face:obj.faces){read(face.a);read(face.b);read(face.c);}
 }
 vector<unsigned char> pixels(W*H*3);
 for(int frame=0;frame<frames;frame++){
  Matrix cam;read(cam);
  float focal;read(focal);
  auto project=[&](V p){
   auto d=p-cam.p;
   float z=-d.dot(cam.z);
   if(z<.05f)return V{0,0,-1};
   return V{W*.5f+focal*d.dot(cam.x)/z,H*.5f-focal*d.dot(cam.y)/z,1/z};
  };
  vector<Pixel> buf(W*H,Pixel{{95,155,191},0}), depth(W*H);
  V sun=V{-.6f,-.45f,1}.unit();
  auto shadow=[](V p){return V{540+110*(p.x+.6f*p.z),960+110*(p.y+.45f*p.z),10+p.z};};
  for(auto &obj:scene){
   Matrix m;read(m);
   for(auto &face:obj.faces){
    V a=m.apply(face.a),b=m.apply(face.b),c=m.apply(face.c);
    V n=cross(b-a,c-a).unit();
    if(n.dot(sun)>0)draw(depth,shadow(a),shadow(b),shadow(c),{});
    V eye=(cam.p-a).unit();
    if(n.dot(eye)<=0)continue;
    V p=project(a),q=project(b),r=project(c);

    float key=sat(n.dot(sun)),rim=sat(n.dot(V{.5f,.8f,.3f}));
    float shineValue=shine(n.dot((eye+sun).unit()))*obj.gloss;
    V color=obj.color*(.49f+.64f*key+.26f*rim)+V{118,169,215}*(shineValue+.22f*rim);
    if(min({p.z,q.z,r.z})>0){
     draw(buf,p,q,r,color);
    }else{
     // Clip large surfaces crossing the camera plane before projection.
     V vertices[]={a,b,c}, poly[4];
     int k=0;
     for(int j=0;j<3;j++){
      V start=vertices[j], end=vertices[(j+1)%3];
      float da=(cam.p-start).dot(cam.z)-.1f, db=(cam.p-end).dot(cam.z)-.1f;
      if(da>=0)poly[k++]=project(start);
      if((da>=0)!=(db>=0))poly[k++]=project(start+(end-start)*(da/(da-db)));
     }
     for(int j=2;j<k;j++)draw(buf,poly[0],poly[j-1],poly[j],color);
    }
   }
  }
  for(int y=0;y<H;y++){
   V ray=cam.y*((H*.5f-y)/focal)-cam.z;
   for(int x=0;x<W;x++){
    auto &px=buf[y*W+x];
    if(!px.inv)continue;
    V p=cam.p+(ray+cam.x*((x-W*.5f)/focal))*(1/px.inv);
    V s=shadow(p);
    int u=int(s.x),v=int(s.y);
    if(u>0&&u<W-1&&v>0&&v<H-1){
     float light=1;
     for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)
      if(depth[(v+j)*W+u+i].inv>s.z+.043f)light-=.048f;
     px.color=px.color*light;
    }
    float haze=.65f*sat((1/px.inv-8)*.055f);
    px.color=px.color*(1-haze)+V{114,164,201}*haze;
   }
  }
  finish(buf,pixels.data());
  if(fwrite(pixels.data(),1,pixels.size(),stdout)!=pixels.size())return 4;
 }
}
