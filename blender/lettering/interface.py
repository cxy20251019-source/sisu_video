"""Rebuild the multilingual interface plate for the model hall."""
from pathlib import Path
from math import sin, cos, pi, tau, radians, sqrt, exp, atan2
import random, subprocess, sys, argparse
import numpy as np

src=Path(__file__).resolve()
build=src.parents[2]/'build'
tex=build/'blender_tex'
tex.mkdir(parents=True, exist_ok=True)
def plate(name):
    return tex/('s14_llm_'+name+'.png')

W,H=4096,1664
rows=[('English','Harmony in Diversity','True Mutual Understanding'),
      ('Русский','Гармония в многообразии','Глубокое взаимопонимание'),
      ('Français','Harmonie dans la diversité','Compréhension mutuelle'),
      ('Español','Armonía en la diversidad','Entendimiento profundo'),
      ('日本語','和して同ぜず','心通わす相知')]
stages=['语料库 · 50余种语言','语境与文化意蕴理解','跨文化表达']
card_top,step=294,224

def typography():
    from PIL import Image, ImageDraw, ImageFont
    from fontTools.ttLib import TTFont
    from functools import lru_cache
    rng=random.Random(1949)
    fonts=Path('C:/Windows/Fonts')
    @lru_cache(None)
    def cmap(face):
        return TTFont(fonts/face,fontNumber=0).getBestCmap()
    @lru_cache(None)
    def font(face,size):
        return ImageFont.truetype(str(fonts/face),size)
    gold='#ffcb77'
    white='#e0f5ff'
    blue='#75d9ff'
    cn='msyh.ttc'
    bold='msyhbd.ttc'
    latin='seguisb.ttf'
    jp='YuGothB.ttc'
    checked=[]
    def write(s,face,size,x,y,ink,maxwidth,left=False,stroke=0):
        for ch in s:
            assert cmap(face).get(ord(ch)) not in (None,'.notdef','uni25A1'),(face,ch)
            assert ch.isspace() or font(face,80).getmask(ch).getbbox(),(face,ch)
        checked.extend(s)
        f=font(face,size)
        a,b,c,d=f.getbbox(s,stroke_width=stroke)
        while c-a>maxwidth:
            size-=1
            f=font(face,size)
            a,b,c,d=f.getbbox(s,stroke_width=stroke)
        X=round(x if left else x-(c-a)/2)
        Y=round(y-(d-b)/2)
        assert X>=0 and X+c-a<=W and Y>=0 and Y+d-b<=H
        draw.text((X-a,Y-b),s,font=f,fill=ink,stroke_width=stroke)
        print('GLYPH OK',face,size,s,flush=True)
    # A single backlit plate retains the different optical densities of its
    # edges, labels and multilayer glass. The lower arc is left clear for 3D sound.
    y,x=np.ogrid[:H,:W]
    edge=np.minimum(np.minimum(x,W-1-x),np.minimum(y,H-1-y))
    haze=np.exp(-edge/45)*.62+.16*np.cos(x/370+y/490)+.6*(y/H)**3
    rgba=np.empty((H,W,4),'uint8')
    for n,(base,gain) in enumerate([(6,9),(24,25),(47,43),(249,-31)]):
        rgba[:,:,n]=np.clip(base+haze*gain,0,255)
    im=Image.fromarray(rgba)
    layer=Image.new('RGBA',im.size)
    draw=ImageDraw.Draw(layer)
    def dot(x,y,r,ink):
        draw.ellipse((x-r,y-r,x+r,y+r),fill=ink)
    def diamond(x,y,r,ink):
        draw.polygon([(x-r,y),(x,y+r),(x+r,y),(x,y-r)],fill=ink)
    # Header / paired pitches
    for side in (-1,1):
        for i in range(320):
            X=2048+side*(1250+i*2)
            draw.line((X,142,X+2*side,142),(123,208,245,round(185*(1-i/320))),3)
        diamond(2048+side*1230,142,10,gold)
    write('上外语言科学大模型',bold,110,1462,140,white,1030)
    write('·',latin,120,2034,141,gold,58)
    write('SISU Language Science LLM',latin,86,2632,144,blue,1092)
    draw.line((106,250,3990,250),(116,199,244,120),2)
    # Thin listening arcs, with no technical readouts.
    for i in range(4):
        r=422+i*31
        for start in [202,22]:
            draw.arc((625-r,825-r,625+r,825+r),start,start+131,(100,185,248,70-i*12),3)
    for i in range(180):
        a=i*tau/180
        if abs(sin(a))<.48:continue
        r=541 if i%5 else 550
        draw.line((625+531*cos(a),825+531*sin(a),625+r*cos(a),825+r*sin(a)),(132,205,255,110),3)
    write('和而不同','STKAITI.TTF',266,628,666,'#ffd084',1040,stroke=3)
    draw.line((356,851,898,851),(255,193,105,140),2)
    diamond(627,851,10,gold)
    write('认识  →  相知',cn,119,626,1000,white,880,stroke=1)
    # Three branches. The markers that travel along them are native geometry.
    for i,label in enumerate(stages):
        cy=525+324*i
        for j in range(6):
            points=[]
            for k in range(401):
                t=k/400
                v=sin(t*pi)**1.5
                Y=866+(cy-866)*v+(j-2)*11*sin(t*tau+i*.7)+5*sin(t*tau*2)
                points.append((1110+1340*t,Y))
            draw.line(points,((255,183,85) if i!=1 else (73,190,255))+(145 if j==2 else 64,),5 if j==2 else 2)
        draw.rounded_rectangle((1340,cy-87,2220,cy+87),87,(6,27,51,255),(99,183,226,146),3)
        write(label,cn,81,1780,cy,white if i==1 else '#ffda96',756,stroke=1)
        if i<2:
            draw.line((1780,cy+99,1780,cy+202),(112,206,251,172),4)
            for offset in (0,21):
                yy=cy+159+offset
                draw.line([(1755,yy),(1780,yy+18),(1805,yy)],(255,202,112,238),6)
        for xx in [1340,2220]:
            dot(xx,cy,10,blue if i==1 else gold)
    for x0 in [1110,2450]:
        dot(x0,866,17,gold)
        draw.ellipse((x0-31,835,x0+31,897),outline='#6dc4ec',width=3)
    for i,(lang,line1,line2) in enumerate(rows):
        y0=card_top+step*i
        draw.rounded_rectangle((2482,y0,4000,y0+201),31,(15,47,75,243),(90,185,238,140),3)
        draw.rounded_rectangle((2485,y0+50,2493,y0+151),4,gold)
        draw.line((2837,y0+43,2837,y0+159),(97,171,217,140),3)
        write(lang,jp if i==4 else latin,67,2661,y0+101,gold,295)
        for k,s in enumerate([line1,line2]):
            write(s,jp if i==4 else 'segoeui.ttf',66 if i==4 else 69,2887,y0+59+83*k,white if not k else '#a8deff',1074,True,1)
    for i in range(700):
        x0=rng.randrange(85,4010)
        y0=rng.randrange(1420,1630)
        dot(x0,y0,rng.random()**3*3,(183,224,255,rng.randrange(40,190)))
    im=Image.alpha_composite(im,layer)
    # Video cards are exposed separately by a single, animated UV mask in Eevee.
    im.save(plate('interface'))
    print('Verified',len(checked),'characters,',len(set(checked)),'distinct, 0 missing',flush=True)

if __name__ == "__main__":
    typography()
