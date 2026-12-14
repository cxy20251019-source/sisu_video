"""Measure on-screen movement and sample all cut points in the encoded film."""
import json,subprocess as sp
import numpy as np
from PIL import Image,ImageDraw
from scipy.signal import fftconvolve
from common import ROOT,save,load
video=ROOT/'outputs/final.mp4'
tl=load(ROOT/'build/timeline.json')
out=ROOT/'build'/f"rev{tl['editRevision']}"
out.mkdir(exist_ok=True)
clips={c['id']:c for c in tl['clips']}
def gray(sid):
    c=clips[sid]
    raw=sp.check_output(['ffmpeg','-loglevel','error','-ss',str(c['startFrame']/30),'-threads','4','-i',str(video),'-frames:v',str(c['frames']),'-vf','scale=480:270:flags=area,format=gray','-f','rawvideo','-'])
    return np.frombuffer(raw,np.uint8).reshape(-1,270,480)[:,25:245].astype(np.float32)
def track(a,b):
    # Normalized cross-correlation over 32 textured windows. Measure at full-HD scale.
    from numpy.lib.stride_tricks import sliding_window_view
    loc=[(y,x) for y in (46,88,130,172) for x in range(65,450,52)]
    R=26;w=33
    p=np.stack([a[y-16:y+17,x-16:x+17] for y,x in loc])
    p-=p.mean((1,2),keepdims=True)
    q=np.stack([b[y-16-R:y+17+R,x-16-R:x+17+R] for y,x in loc])
    def sums(arr):
        integ=np.pad(arr.astype(float).cumsum(1).cumsum(2),((0,0),(1,0),(1,0)))
        return integ[:,w:,w:]-integ[:,:-w,w:]-integ[:,w:,:-w]+integ[:,:-w,:-w]
    var=np.maximum(1,sums(q*q)-sums(q)**2/w**2)
    denom=np.sqrt((p*p).sum((1,2),keepdims=True)*var)
    scores=fftconvolve(q,p[:,::-1,::-1],axes=(1,2),mode='valid')/np.maximum(1,denom)
    steps=[]
    for mat in scores:
        y,x=np.unravel_index(np.argmax(mat),mat.shape)
        if mat[y,x]<.78 or not(0<y<2*R and 0<x<2*R):continue
        def off(a,m,b):return np.clip(.5*(a-b)/min(-1e-5,a-2*m+b),-.5,.5)
        dx=off(*mat[y,x-1:x+2]);dy=off(*mat[y-1:y+2,x])
        steps.append(np.hypot(y+dy-R,x+dx-R)*4)
    return float(np.median(steps)) if steps else None
def movement():
    stats={}
    for sid,spans in {'S05':[(42,72),(216,246),(276,293)],'S07':[(1,18),(72,89)],
                      'S09':[(15,45),(172,202),(257,275)],'DC01':[(30,60),(237,256)]}.items():
        arr=gray(sid)
        vals=[]
        for a,b in spans:
            step=[track(arr[i],arr[i+1]) for i in range(a,b,2)]
            med=np.median([m for m in step if m is not None])
            assert np.isfinite(med)
            vals.append(dict(localFrameRange=[a,b],medianPixelsPerFrame=round(float(med),2)))
        stats[sid]=vals
        print(sid,vals,flush=True)
    save(out/'motion.json',dict(schemaVersion='2.0',description='Median local texture motion, full-HD pixels per frame. Includes moving objects.',shots=stats))
def contact():
    W,H=320,180
    points={}
    sheet=Image.new('RGB',(5*W,(H+18)*14),'#101217')
    draw=ImageDraw.Draw(sheet)
    for i,(a,b) in enumerate(zip(tl['clips'],tl['clips'][1:])):
        cut=b['startFrame']+a['overlapFrames']//2
        for j,delta in enumerate((-19,-4,0,4,19)):
            points[cut+delta]=(i,j)
        draw.text((7,i*(H+18)),f"{a['id']}   >   {b['id']}      {cut/30:.2f} s",fill='white')
    expr='+'.join('eq(n\\,'+str(n)+')' for n in sorted(points))
    raw=sp.check_output(['ffmpeg','-v','error','-threads','5','-i',str(video),'-an','-vf',f'select={expr},scale={W}:{H},format=rgb24','-fps_mode','passthrough','-f','rawvideo','-'])
    frames=np.frombuffer(raw,np.uint8).reshape(len(points),H,W,3)
    for n,frame in zip(sorted(points),frames):
        i,j=points[n]
        sheet.paste(Image.fromarray(frame),(j*W,i*(H+18)+18))
    sheet.save(out/'cuts.jpg',quality=94)
if __name__=='__main__':movement();contact()
