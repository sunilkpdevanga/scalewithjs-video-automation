"""Offscreen OpenGL presentation of animated Blender assemblies via Mesa EGL."""
import os,sys,struct,ctypes as c
from pathlib import Path
import numpy as np

W,H=1080,1920
P,I,F=c.c_void_p,c.c_int,c.c_float

def context():
    os.environ.setdefault("EGL_PLATFORM","surfaceless")
    os.environ.setdefault("LP_NUM_THREADS","2")
    egl=c.CDLL("libEGL.so.1")
    egl.eglGetDisplay.restype=egl.eglCreateContext.restype=egl.eglCreatePbufferSurface.restype=P
    display=P(egl.eglGetDisplay(None))
    if not egl.eglInitialize(display,None,None) or not egl.eglBindAPI(0x30A2):
        raise RuntimeError("Mesa OpenGL unavailable")
    config,n=P(),I()
    attributes=[0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3025,24,0x3038]
    if not egl.eglChooseConfig(display,(I*len(attributes))(*attributes),c.byref(config),1,c.byref(n)) or not n.value:
        raise RuntimeError("No RGB8 depth surface")
    surface=P(egl.eglCreatePbufferSurface(display,config,(I*5)(0x3057,W,0x3056,H,0x3038)))
    ctx=P(egl.eglCreateContext(display,config,None,None))
    if not surface or not ctx or not egl.eglMakeCurrent(display,surface,surface,ctx):
        raise RuntimeError("Cannot create render context")
    return c.CDLL("libGL.so.1")


VERT=b"""#version 120
attribute vec3 pos,normal;
uniform mat4 obj,cam;
uniform float focal;
uniform int mode;
varying vec3 p,n;
void main(){
 if(mode==4){gl_Position=vec4(pos,1.);return;}
 p=(obj*vec4(pos,1.)).xyz;
 n=mat3(obj)*normal;
 if(mode==1){p.z=-p.z;n.z=-n.z;}
 if(mode==2){p.xy+=vec2(.55,.44)*p.z;p.z=.001;}
 vec3 v=(p-cam[3].xyz)*mat3(cam);
 gl_Position=vec4(v.x*focal/540.,-v.y*focal/960.,-v.z*1.002-.1,-v.z);
}
"""
FRAG=b"""#version 120
uniform mat4 cam;
uniform vec3 base;
uniform float gloss;
uniform int mode;
varying vec3 p,n;
float gauss(float v){return exp(-v*v);}
void main(){
 if(mode==4){
    vec2 uv=gl_FragCoord.xy/vec2(1080.,1920.);
    float beam=gauss((uv.x+.5*uv.y-.86)*2.5)*gauss((uv.y-.34)*5.);
    gl_FragColor=vec4(vec3(.021,.047,.086)+vec3(.046,.125,.188)*beam,1.);
    return;
 }
 vec3 V=normalize(cam[3].xyz-p);
 if(mode==2){gl_FragColor=vec4(.025,.051,.086,1.);return;}
 if(mode==3){
    float r=length(p.xy);
    vec3 col=vec3(.025,.06,.106)+vec3(.025,.19,.23)*gauss((r-6.)*.28);
    col+=vec3(.18,.08,.035)*gauss((p.x+3.)*.61)*gauss(p.y*.36);
    col+=vec3(.08,.21,.25)*gauss((r-1.62)*95.);
    col+=vec3(.08,.28,.32)*gauss((r-1.70)*230.);
    col*=.68+.32*smoothstep(.15,1.2,r);
    gl_FragColor=vec4(col,.73+.26*smoothstep(1.,4.,r));return;
 }
 vec3 N=normalize(n),L=normalize(vec3(-.55,-.44,1.));
 vec3 R=reflect(-V,N);
 float rim=pow(1.-clamp(dot(N,V),0.,1.),3.);
 float key=max(dot(N,L),0.);
 vec3 fill=vec3(.2,.34,.54)*max(dot(N,normalize(vec3(1.,-.4,.4))),0.);
 vec3 c=base*(vec3(.22,.28,.34)+vec3(1.,.9,.77)*key+fill);
 c+=vec3(.07,.68,.95)*max(0.,dot(N,normalize(vec3(.6,1.,.4))))*(.42+rim);
 float width=mix(3.,13.,gloss);
 c+=gloss*(.38+.62*rim)*(vec3(1.,.87,.68)*gauss((R.x+.63)*width)
    +vec3(.52,.85,1.)*gauss((R.x-.75)*width)+vec3(.55,.8,1.)*gauss((R.z-.85)*width));
 c+=vec3(.35,.7,.83)*rim*.72;
 c*=.57+.43*smoothstep(-.02,.24,abs(p.z));
 c=c/(.87+.25*c);
 gl_FragColor=vec4(c,1.);
}
"""

def program(gl):
    prog=gl.glCreateProgram()
    for kind,src in [(35633,VERT),(35632,FRAG)]:
        shader=gl.glCreateShader(kind)
        gl.glShaderSource(shader,1,c.byref(c.c_char_p(src)),None)
        gl.glCompileShader(shader)
        ok=I()
        gl.glGetShaderiv(shader,35713,c.byref(ok))
        if not ok.value:
            msg=c.create_string_buffer(2048)
            gl.glGetShaderInfoLog(shader,2048,None,msg)
            raise RuntimeError(msg.value)
        gl.glAttachShader(prog,shader)
    gl.glBindAttribLocation(prog,0,b"pos")
    gl.glBindAttribLocation(prog,1,b"normal")
    gl.glLinkProgram(prog)
    ok=I()
    gl.glGetProgramiv(prog,35714,c.byref(ok))
    if not ok.value:
        raise RuntimeError("Studio shader link failed")
    gl.glUseProgram(prog)
    return {k:gl.glGetUniformLocation(prog,k.encode()) for k in ("cam","obj","focal","base","gloss","mode")}


def vertices(tri):
    # Weld smooth neighbors while retaining hard creases on mechanical parts.
    face=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    face/=np.maximum(np.linalg.norm(face,axis=1,keepdims=True),1e-8)
    v=tri.reshape(-1,3)
    normals=np.repeat(face,3,axis=0)
    _,indices=np.unique(v,axis=0,return_inverse=True)
    indices=indices.reshape(-1)
    sums=np.zeros_like(v)
    np.add.at(sums,indices,normals)
    averaged=sums[indices]
    averaged/=np.maximum(np.linalg.norm(averaged,axis=1,keepdims=True),1e-8)
    normals=np.where((averaged*normals).sum(1,keepdims=True)>.91,averaged,normals)
    return np.ascontiguousarray(np.hstack((v,normals)),dtype="f")


def render(path,output):
    gl=context()
    u=program(gl)
    for i in range(2):
        gl.glEnableVertexAttribArray(i)
    gl.glBlendFunc(770,771)
    gl.glClearColor(F(.023),F(.057),F(.105),F(1))
    pixels=c.create_string_buffer(W*H*3)
    def matrix(key,m):
        gl.glUniformMatrix4fv(u[key],1,0,P(m.ctypes.data))
    def draw(item,mode):
        geo,color,gloss,m=item
        matrix("obj",m)
        gl.glUniform1i(u["mode"],mode)
        gl.glUniform3f(u["base"],*(F(x/255) for x in color))
        gl.glUniform1f(u["gloss"],F(gloss))
        for j in range(2):
            gl.glVertexAttribPointer(j,3,5126,0,24,P(geo.ctypes.data+12*j))
        gl.glDrawArrays(4,0,len(geo))
    screen=vertices(np.array([[[-1,-1,0],[3,-1,0],[-1,3,0]]],dtype="f"))
    with path.open("rb") as f:
        count,frames=struct.unpack("ii",f.read(8))
        def mat():
            m=np.eye(4,dtype="f")
            m[:,:3]=np.fromfile(f,dtype="f",count=12).reshape(4,3)
            return m
        meshes=[]
        for _ in range(count):
            r,g,b,gloss,num=struct.unpack("ffffi",f.read(20))
            geo=vertices(np.fromfile(f,dtype="f",count=num*9).reshape(num,3,3))
            meshes.append((geo,(r,g,b),gloss))
        for _ in range(frames):
            gl.glClear(16640)
            matrix("cam",mat())
            gl.glUniform1f(u["focal"],F(struct.unpack("f",f.read(4))[0]))
            objs=[(*mesh,mat()) for mesh in meshes]
            # The bake ends with the floor and two display discs.
            parts=objs[:-3]
            gl.glDisable(2929)
            draw((screen,(0,0,0),0,np.eye(4,dtype="f")),4)
            gl.glEnable(2929)
            for item in parts: draw(item,1)
            gl.glDisable(2929)
            gl.glEnable(3042)
            draw(objs[-3],3)
            gl.glDisable(3042)
            gl.glEnable(2929)
            gl.glClear(256)
            for item in parts: draw(item,2)
            gl.glClear(256)
            for item in parts: draw(item,0)
            gl.glReadPixels(0,0,W,H,6407,5121,pixels)
            if gl.glGetError():
                raise RuntimeError("OpenGL frame failed")
            output.write(pixels.raw)

if __name__=="__main__":
    render(Path(sys.argv[1]),sys.stdout.buffer)
