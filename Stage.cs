// Single-purpose software renderer for the packaged Mikky.glb.
// No graphics driver, window or external 3D libraries needed. Input is one pose per line.
using System;
using System.IO;
using System.Text;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using Map = System.Collections.Generic.Dictionary<string,object>;

sealed class Stage
{
    struct Vertex { public float x,y,z,dx,dy,dz,r,g,b; }
    sealed class Part { public string name; public Vertex[] local,screen; public int[] index; }
    List<Part> model = new List<Part>();
    static int N(object value) { return Convert.ToInt32(value); }
    static Map Get(Map o,string key,int i) { return (Map)((object[])o[key])[i]; }
    static int Offset(Map doc,int i,int start) { return start+N(Get(doc,"bufferViews",N(Get(doc,"accessors",i)["bufferView"]))["byteOffset"]); }
    static int Count(Map doc,int i) { return N(Get(doc,"accessors",i)["count"]); }
    static float ColorOf(int val) {
        float c=val/255f;
        return (float)(255*(c<=.0031308 ? 12.92*c : 1.055*Math.Pow(c,1/2.4)-.055));
    }
    int W,H;int[] pixels,frame;
    float[] depth;
    int[] parts;
    public Stage(string file,int w,int h)
    {
        if(w<60||w>2160||h<60||h>2160||new FileInfo(file).Length>12*1024*1024)
            throw new InvalidDataException("Invalid preview size");
        W=w;H=h;pixels=new int[w*h];frame=new int[w*h];depth=new float[w*h];parts=new int[w*h];
        using(var rd=new BinaryReader(File.OpenRead(file)))
        {
            if(rd.ReadUInt32()!=0x46546c67||rd.ReadUInt32()!=2||rd.ReadUInt32()!=rd.BaseStream.Length)
                throw new InvalidDataException("GLB header");
            int jsonLength=rd.ReadInt32();
            if(rd.ReadUInt32()!=0x4e4f534a)throw new InvalidDataException("GLB JSON");
            Map d=(Map)new JavaScriptSerializer().DeserializeObject(Encoding.UTF8.GetString(rd.ReadBytes(jsonLength)));
            rd.ReadInt64();
            int start=(int)rd.BaseStream.Position;
            foreach(Map mesh in (object[])d["meshes"])
            {
                Part part=new Part();
                part.name=(string)mesh["name"];
                Map p=Get(mesh,"primitives",0);
                Map attrs=(Map)p["attributes"];
                int pos=N(attrs["POSITION"]),color=N(attrs["COLOR_0"]),idx=N(p["indices"]);
                int count=Count(d,pos);
                if(count>150000||Count(d,idx)>1000000||count!=Count(d,color))throw new InvalidDataException("Bad part");
                Vertex[] v=part.local=new Vertex[count];
                part.screen=new Vertex[count];
                rd.BaseStream.Position=Offset(d,pos,start);
                for(int i=0;i<count;i++)
                {
                    v[i].x=rd.ReadSingle()*320;v[i].y=(part.name=="Coat"||part.name=="Sleeves"?935:375)-rd.ReadSingle()*320;v[i].z=rd.ReadSingle()*320;
                }
                rd.BaseStream.Position=Offset(d,color,start);
                for(int i=0;i<count;i++)
                {
                    v[i].r=ColorOf(rd.ReadByte());v[i].g=ColorOf(rd.ReadByte());v[i].b=ColorOf(rd.ReadByte());rd.ReadByte();
                }
                if(p.ContainsKey("targets"))
                {
                    rd.BaseStream.Position=Offset(d,N(Get(p,"targets",0)["POSITION"]),start);
                    for(int i=0;i<count;i++){v[i].dx=rd.ReadSingle()*320;v[i].dy=-rd.ReadSingle()*320;v[i].dz=rd.ReadSingle()*320;}
                }
                rd.BaseStream.Position=Offset(d,idx,start);
                int[] indices=part.index=new int[Count(d,idx)];
                bool small=N(Get(d,"accessors",idx)["componentType"])==5123;
                for(int i=0;i<indices.Length;i++){indices[i]=small?rd.ReadUInt16():rd.ReadInt32();}
                model.Add(part);
            }
        }
    }
    static float Cos(float a){return (float)Math.Cos(a);}
    static float Sin(float a){return (float)Math.Sin(a);}
    static float Min(float a,float b){return a<b?a:b;}
    static float Max(float a,float b){return a>b?a:b;}
    static int pack(float r,float g,float b){
        return -16777216|((int)Min(255,Max(0,r+.5f))<<16)|((int)Min(255,Max(0,g+.5f))<<8)|(int)Min(255,Max(0,b+.5f));
    }
    void Tri(ref Vertex a,ref Vertex b,ref Vertex c,int kind)
    {
        float abx=b.x-a.x,aby=b.y-a.y,acx=c.x-a.x,acy=c.y-a.y;
        float determinant=abx*acy-aby*acx;
        if(determinant<.002f&&determinant>-.002f)return;
        int left=(int)Max(0,Min(a.x,Min(b.x,c.x)));
        int right=(int)Min(W-1,Max(a.x,Max(b.x,c.x)));
        int top=(int)Max(0,Min(a.y,Min(b.y,c.y)));
        int bottom=(int)Min(H-1,Max(a.y,Max(b.y,c.y)));
        float inv=1/determinant, bx=acy*inv, by=-acx*inv,cx=-aby*inv,cy=abx*inv;
        float dbz=b.z-a.z,dcz=c.z-a.z;
        for(int y=top;y<=bottom;y++){
            float px=left-a.x+.5f,py=y-a.y+.5f;
            float fb=px*bx+py*by,fc=px*cx+py*cy;int k=y*W+left;
            for(int x=left;x<=right;x++,k++,fb+=bx,fc+=cx){
                if(fb<-.00008f||fc<-.00008f||fb+fc>1.00008f)continue;
                float z=a.z+fb*dbz+fc*dcz;
                if(z<depth[k])continue;
                depth[k]=z; parts[k]=kind;
                float fa=1-fb-fc;
                pixels[k]=pack(fa*a.r+fb*b.r+fc*c.r,fa*a.g+fb*b.g+fc*c.g,fa*a.b+fb*b.b+fc*c.b);
            }
        }
    }
    public int[] Render(float yaw,float tilt,float lip,float eye,float time,float zoom,bool glasses,float pan)
    {
        yaw*=.017453293f;
        tilt*=.017453293f;
        Array.Clear(pixels,0,pixels.Length);Array.Clear(depth,0,depth.Length);
        float rise=2.35f*Sin(time*1.87f);
        float sc=H*zoom/983f;
        int kind=0;
        foreach(Part part in model)
        {
            ++kind;
            bool body=part.name=="Coat"||part.name=="Sleeves",hair=part.name=="Locks";
            if(!glasses&&part.name=="Frames")continue;
            float bearing=body ? yaw-.48f*Sin(yaw) : yaw;
            float u=Cos(bearing),v=Sin(bearing);
            float p=Cos(tilt*(body?.19f:1)),q=Sin(tilt*(body?.19f:1));
            float morph=part.name=="Mouth"?lip:(part.name=="Blink"?eye:0);
            float sway=hair?Sin(time*2.2f-.65f)*.018f:0;
            Vertex[] local=part.local,t=part.screen;
            for(int j=0;j<t.Length;j++){
                Vertex a=local[j];
                float x=a.x+a.dx*morph;
                float y=a.y+a.dy*morph-375;
                float z=a.z+a.dz*morph;
                if(hair){x+=sway*Max(0,y+170);}
                float X=u*x+v*z;
                float Z=u*z-v*x;
                float Y=p*y+q*Z;
                float rz=p*Z-q*y;
                float d=1f/(1f-rz*.00021f);
                t[j].x=W*.5f+X*d*sc;
                t[j].y=H*(.388f+pan)+(Y*d-rise*(body?Min(1,Max(0,(515-y)/472)):1))*sc;
                t[j].z=rz+1200;
                t[j].r=a.r;t[j].g=a.g;t[j].b=a.b;
            }
            int[] idx=part.index;
            for(int k=0;k<idx.Length;k+=3)Tri(ref t[idx[k]],ref t[idx[k+1]],ref t[idx[k+2]],kind);
        }
        Array.Copy(pixels,frame,pixels.Length);
        float threshold=21+7/sc;
        for(int y=1;y<H-1;y++){
            for(int k=y*W+1;k<(y+1)*W-1;k++){
                int c=pixels[k];
                if(c==0)continue;
                float z=depth[k];
                float drop=z-Min(Min(depth[k-1],depth[k+1]),Min(depth[k-W],depth[k+W]));
                if(drop>threshold){
                    float v=drop>880?.67f:(drop>78?.79f:.88f);
                    frame[k]=pack(((c>>16)&255)*v+5,((c>>8)&255)*v+2,(c&255)*v+3);
                }
            }
        }
        return frame;
    }
    void Snapshot(string path,int[] data)
    {
        using (Bitmap image=new Bitmap(W,H,PixelFormat.Format32bppArgb)){
            var rect=new Rectangle(0,0,W,H);
            BitmapData locked=image.LockBits(rect,ImageLockMode.WriteOnly,PixelFormat.Format32bppArgb);
            Marshal.Copy(data,0,locked.Scan0,data.Length);image.UnlockBits(locked);
            image.Save(path,ImageFormat.Png);
        }
    }
    public static int Main(string[] a)
    {
        try{
            CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
            int w=int.Parse(a[1]),h=int.Parse(a[2]);
            Stage s=new Stage(a[0],w,h);
            if(a.Length>=5){
                s.Snapshot(a[3],s.Render(float.Parse(a[4]),a.Length>5?float.Parse(a[5]):0,
                    a.Length>6?float.Parse(a[6]):.38f,a.Length>7?float.Parse(a[7]):0,.1f,1,true,0));
            }else{
                var stream=Console.OpenStandardOutput();
                byte[] pixels=new byte[w*h*4];
                string line;
                while((line=Console.ReadLine())!=null){
                    string[] t=line.Trim().Split(' ');
                    if(t.Length!=8)continue;
                    int[] data=s.Render(float.Parse(t[0]),float.Parse(t[1]),float.Parse(t[2]),float.Parse(t[3]),
                        float.Parse(t[4]),float.Parse(t[5]),t[6]=="1",float.Parse(t[7]));
                    Buffer.BlockCopy(data,0,pixels,0,pixels.Length);stream.Write(pixels,0,pixels.Length);stream.Flush();
                }
            }
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}
