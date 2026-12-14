"""Independent optical and audio checks on the delivered file (not container durations)."""
import json, subprocess as sp, tempfile, shutil, wave
from pathlib import Path
import numpy as np
from scipy.signal import correlate
from PIL import Image
from common import ROOT,SR,FPS,load,save,digest
import re
def clean(s):
    return re.sub(r"[^\w]", "", s)
from timeline import timestamp
build=ROOT/'build'
video=ROOT/'outputs/final.mp4'
tl=load(build/'timeline.json')
work=build/f"rev{tl['editRevision']}"
work.mkdir(exist_ok=True)
def raw(*args,cwd=ROOT):
    return sp.check_output(['ffmpeg','-nostdin','-v','error','-threads','4',*map(str,args),'-'],cwd=cwd)
def speech_qa():
    # Seek each spoken clause in the decoded mix without relying on container PTS.
    mix=np.frombuffer(raw('-i',video,'-vn','-ac',1,'-ar',SR,'-f','f32le'),np.float32)
    ref=np.frombuffer(raw('-i',build/'narration.wav','-ac',1,'-ar',SR,'-f','f32le'),np.float32)
    report=[]
    for u in tl['utterances']:
        cues=[c for c in tl['captions'] if c['utteranceId']==u['id']]
        assert ''.join(c['text'] for c in cues)==u['spokenText']==u['text']
        words=u['words']
        i=0
        for c in cues:
            a=words[i]['begin']+u['startSample']
            phrase=''
            while len(clean(phrase))<len(clean(c['text'])):
                phrase+=words[i]['text']
                i+=1
            b=words[i-1]['end']+u['startSample']
            assert clean(phrase)==clean(c['text']) and a==c['startSample'] and c['endSample']>=b
            x=ref[a:b]
            pad=SR//2
            y=mix[a-pad:b+pad]
            cov=correlate(y,x,'valid',method='fft')
            k=int(cov.argmax())
            corr=float(cov[k]/(np.linalg.norm(y[k:k+len(x)])*np.linalg.norm(x)))
            report.append(dict(id=u['id'],text=c['text'],firstWordSec=round(a/SR,3),
                               lastWordSec=round(b/SR,3),delayMs=round(1000*(k-pad)/SR,2),
                               voiceCorrelation=round(corr,4)))
        assert i==len(words)
    return report
strip='crop=1920:90:0:990,scale=640:30:flags=area,format=gray'
def reference():
    # One labeled sample per second, independent of actual caption timings.
    with tempfile.TemporaryDirectory(dir=work) as name:
        d=Path(name)
        f=ROOT/tl['fonts']['sans']['path']
        shutil.copy(f,d/f.name)
        text=[]
        for i,c in enumerate(tl['captions']):
            text.extend([str(i+1),timestamp(i*SR)+' --> '+timestamp((i+1)*SR),c['text'],''])
        (d/'test.srt').write_text('\n'.join(text)+'\n','utf8')
        style=('FontName=Noto Sans SC,FontSize=15,PrimaryColour=&H00F5F6F8,OutlineColour=&H99040810,'
               'BackColour=&H99040810,Outline=0.6,Shadow=0.6,Spacing=1.2,Alignment=2,MarginV=8,MarginL=24,MarginR=24')
        buf=raw('-f','lavfi','-i','color=black:s=1920x1080:r=1','-vf',
                "subtitles=test.srt:fontsdir=.:force_style='"+style+"',"+strip,
                '-frames:v',len(tl['captions']),'-f','rawvideo',cwd=d)
        return np.frombuffer(buf,np.uint8).reshape(-1,30,640)
def unit(x):
    v=x.reshape(len(x),-1).astype(np.float32)
    v[v<18]=0
    return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1)
def optical_qa(rows):
    template=reference()
    pixels=np.frombuffer(raw('-i',video,'-an','-vf',strip,'-fps_mode','passthrough','-f','rawvideo'),np.uint8).reshape(-1,30,640)
    assert len(pixels)==tl['totalFrames']
    scores=unit(pixels)@unit(template).T
    observed=scores.argmax(axis=1)
    observed[pixels.max(axis=(1,2))<50]=-1
    proof=[]
    for i,(c,row) in enumerate(zip(tl['captions'],rows)):
        hits=np.flatnonzero(observed==i)
        if not len(hits):raise ValueError('Missing burnt caption '+str(i))
        a,b=int(hits[0]),int(hits[-1]+1)
        row.update(firstFrame=a,endExclusive=b,contiguous=len(hits)==b-a,
                   visibleStartSec=round(a/FPS,3),similarity=round(float(scores[hits,i].min()),4),
                   onsetErrorMs=round(1000*(a/FPS-c['startSample']/SR)-row['delayMs'],1),
                   endErrorMs=round(1000*(b/FPS-c['endSample']/SR),1))
        proof.append(pixels[(a+b)//2])
    Image.fromarray(np.vstack(proof)).save(work/'all_burned.png')
def main():
    rows=speech_qa()
    optical_qa(rows)
    checks=dict(complete=len(rows)==len(tl['allCaptions']) and len(set(r['id'] for r in rows))==15,
        contiguous=all(r['contiguous'] for r in rows),
        visibleTextMatched=min(r['similarity'] for r in rows)>.94,
        voiceMatched=min(r['voiceCorrelation'] for r in rows)>.64,
        timing=all(abs(r['delayMs'])<25 and max(abs(r['onsetErrorMs']),abs(r['endErrorMs']))<50 for r in rows))
    report=dict(schemaVersion='2.0',videoSha256=digest(video),checks=checks,
                maxAbsOnsetErrorMs=max(abs(r['onsetErrorMs']) for r in rows),
                maxAbsAudioShiftMs=max(abs(r['delayMs']) for r in rows),
                checkedFrames=tl['totalFrames'],cueCount=len(rows),cues=rows)
    save(build/(work.name+"_sync.json"),report)
    print(checks,report['maxAbsOnsetErrorMs'],report['maxAbsAudioShiftMs'],min(x['voiceCorrelation'] for x in rows))
    assert all(checks.values())
if __name__=='__main__':main()
