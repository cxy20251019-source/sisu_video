"""Stereo print master and decoded-file QA. No reference audio is used by mix()."""
import json
import os
import sys

import numpy as np
from scipy import ndimage, signal
from scipy.interpolate import PchipInterpolator
from scipy.io import wavfile

from analysis import ROOT, WORK, SR, db, digest, measure, rms
from score import T, notes, events, parts, bars
from render import SF

N = SR*150
A,B = T['gap']
END = T['filmFrames']
DEST = ROOT/'assets/audio/bgm_original.wav'
# fader, hall send, high pass, presence shelf (dB)
MIX = dict(Melody=(.2,-8,42,2.6), Flow=(.2,-11,40,2.5), Nylon=(-3.4,-11,64,1.5),
           Harp=(-3,-9,58,1), Bells=(-1,-8,150,0), Pluck=(-.8,-10,64,1.5),
           Ground=(-2.2,-7,55,0), Silk=(-3.4,-7,90,0),
           Cantabile=(-2,-6.5,155,0), Octave=(-1.5,-7,98,0), Wind=(-5,-7,190,0),
           Drum=(-4,-8,47,0), Rise=(-9,-8,350,0), Cymbal=(-4,-9,350,0))


def amp(level):
    return 10**(level/20)


def at(sec):
    return round(sec*SR)


def shelf(x, hz, gain):
    k = np.tan(np.pi*hz/SR)
    g = amp(gain)
    return signal.lfilter([k+g,k-g],[1+k,k-1],x,axis=0).astype('f')


def curve(x,points):
    t,d = zip(*points)
    shape = PchipInterpolator(t,d)
    for start in range(0,len(x),SR):
        block = x[start:start+SR]
        block *= amp(shape((start+np.arange(len(block)))/SR))[:,None]


def room():
    # Synthetic stereo hall IR. Independent, progressively damped late fields.
    rng = np.random.default_rng(7712)
    t = np.arange(at(2.72))/SR
    ir = np.zeros((len(t),2),'f')
    for lo,hi,rt,weight in [(105,520,2.03,.69),(520,3400,1.83,1),(3400,10500,1.08,.65)]:
        sos = signal.butter(2,[lo,hi],'bandpass',fs=SR,output='sos')
        field = signal.sosfilt(sos,rng.standard_normal(ir.shape),axis=0)
        ir += weight*field*(np.clip((t-.029)/.033,0,1)*np.exp(-6.908*t/rt))[:,None]
    ir /= np.linalg.norm(ir,axis=0)
    for c,ms in enumerate([[16.8,25.4,36.8,41.3,56.2,69.4],[21.7,28.3,33.1,47.7,51.6,73.1]]):
        for delay,level in zip(ms,[.44,-.29,.32,.23,-.15,.14]):
            ir[at(delay*.001),c] += level
    return ir


def mix():
    x = np.zeros((N,2),'f')
    bus = np.zeros_like(x)
    assert MIX.keys()==parts.keys()
    for name,(gain,send,hp,hf) in MIX.items():
        sr,y = wavfile.read(WORK/(name+'.wav'),mmap=True)
        assert sr==SR and len(y)>=N
        stem = signal.sosfilt(signal.butter(2,hp,'highpass',fs=SR,output='sos'),y[:N],axis=0).astype('f')
        if hf:
            stem = shelf(stem,1250,hf)
        stem *= amp(gain)
        if name=='Nylon':
            curve(stem,[(0,1.4),(15,1.3),(18,-1.5),(47,-2),(101,0),(114,0),(118,1),(122,-1),
                        (130,-2),(138,1),(150,1)])
        if name=='Melody':
            curve(stem,[(0,0),(33,0),(48,1),(64,.7),(76,0),(91,1),(94,1.7),(100,1),
                        (107,0),(116,1.7),(122,0),(131,1.6),(137,1),(139,0),(150,0)])
        if name=='Wind':
            curve(stem,[(0,1.6),(80,1.6),(91,0),(92,-2),(101,-2),(122,1),(130,0),(132,-2),(150,-2)])
        x += stem
        bus += amp(send)*stem
    ir = room()
    wet = np.empty_like(x)
    for c in range(2):
        wet[:,c] = signal.oaconvolve(.68*bus[:,c]+.32*bus[:,1-c],ir[:,c])[:N]
    wet *= rms(bus)/rms(wet)
    x += wet
    del bus,wet
    # Give early reflections room at the sides, leaving the lead near centre.
    side = (x[:,0]-x[:,1])*.04
    x[:,0] += side
    x[:,1] -= side
    # Rebalance the grand's strong upper fundamental octave, retaining its harmonics.
    for hz, q, level in [(320,.92,2.67),(736,1.15,-2.17),(1670,.9,.72)]:
        w = 2*np.pi*hz/SR
        alpha = np.sin(w)/(2*q)
        g = amp(level/2)
        x = signal.lfilter([1+alpha*g,-2*np.cos(w),1-alpha*g],
                           [1+alpha/g,-2*np.cos(w),1-alpha/g],x,axis=0).astype('f')
    x = shelf(shelf(x,1550,2.19),8500,-1.35)
    curve(x,[(0,-2.45),(10,-2.45),(16.7,-1.75),(18,0),(32,0),(36,.45),(47,.7),
             (50,.4),(63,1.2),(71,.9),(74,-.6),(79,-.5),(84,.5),(89,1.1),(91.9,1.8),
             (92.32,3.7),(99.6,3.3),(101,.2),(106,0),(110,-1.2),(113.58,-4),(114,-6),
             (116,.55),(121,.4),(123,-.2),(127,.5),(130.9,1.8),(131.5,3.35),(137,3),
             (138.5,.5),(139,-.4),(142,-.8),(146,-4),(150,-4)])
    # Gentle linked bus compressor with 1 ms detector frames, then a peak guard.
    energy = (x*x).reshape(-1,96).mean(1)
    level = 10*np.log10(np.maximum(ndimage.gaussian_filter1d(energy,55),1e-14))
    reduction = 2.4*np.logaddexp(0,(level+32)/2.4)*.22
    apply_gain(x,-reduction)
    for end,length in [(A,.4),(END,3.72)]:
        fade = .5+.5*np.cos(np.linspace(0,np.pi,at(length)))
        x[end-len(fade):end] *= fade[:,None]
    x[A:B] = 0
    x[B:at(116)] = 0
    x[END:] = 0
    x *= amp(-17.12)/rms(x)
    peaks = np.max(abs(x.reshape(-1,96)),axis=1)
    held = ndimage.maximum_filter1d(peaks,43)
    gr = np.maximum(0,20*np.log10(held+1.e-10)+1.88)
    gr = ndimage.gaussian_filter1d(gr,6)
    apply_gain(x,-gr)
    print('Peak guard dB, fraction over 1 dB:',float(gr.max()),float(np.mean(gr>1)),flush=True)
    x *= min(1,amp(-1.68)/np.max(abs(x)))
    z = np.rint(x*32768).astype('<i2')
    z[A:B] = 0
    z[END:] = 0
    return z


def apply_gain(x,levels):
    grid = np.arange(len(levels))
    for i in range(0,len(x),SR):
        block = x[i:i+SR]
        block *= amp(np.interp((i+np.arange(len(block)))/48,grid,levels))[:,None]


def assess(path):
    sr,z = wavfile.read(path)
    assert sr==SR and z.shape==(N,2) and z.dtype==np.int16
    x = z.astype('f')/32768
    info = measure(x)
    truepk = 0
    for i in range(0,N,4*SR):
        block = x[max(0,i-100):i+4*SR+100]
        truepk = max(truepk,float(abs(signal.resample_poly(block,4,1,axis=0,window=('kaiser',10))).max()))
    shots = T['shotsSec']
    starts = list(shots.values())
    cues = {k:db(rms(x[at(a):at(e)])) for k,a,e in zip(shots, starts, starts[1:]+[146])}
    env = (x*x).reshape(-1,9600).mean(1)
    rolling = np.convolve(env,np.full(30,1/30),mode='valid')
    gap = dict(frames=[A,B],seconds=[A/sr,B/sr],durationSec=(B-A)/sr,
               nonzeroValues=int(np.count_nonzero(z[A:B])),
               edgeStepLSB=[int(np.max(abs(z[t].astype(int)-z[t-1]))) for t in [A,B,END]],
               preFadeSec=.4,last10msPeakLSB=int(abs(z[A-480:A]).max()),
               post146Nonzero=int(np.count_nonzero(z[END:])))
    checks = dict(duration=len(z)==150*sr, format=sr==48000 and z.shape[1]==2 and z.dtype==np.int16,
                  cleanBreath=gap['nonzeroValues']==0 and not any(gap['edgeStepLSB']) and B-A==96000,
                  truePeak=db(truepk)<=-1.5, tail=gap['post146Nonzero']==0, rms=-18<=info['rmsDbFS']<=-15)
    return dict(**info,sha256=digest(path),sampleRate=sr,channels=2,frames=len(z),codec='pcm_s16le',
                truePeak4xDbTP=db(truepk),silence=gap,checks=checks,rmsByCueDbFS=cues,
                peak3sStartSec=int(rolling.argmax())/10,peak3sRmsDbFS=db(np.sqrt(rolling.max())),
                rmsContrastDb=round(cues['DC01']-db(rms(x[:17*sr])),3))


def report(tmp):
    result = assess(tmp)
    print({k:v for k,v in result.items() if k!='perSecondRmsDbFS'},flush=True)
    stats = {p:dict(gm=parts[p][0],channelZeroBased=parts[p][1],noteCount=len(ns),
                    midiRange=[min(n[2] for n in ns),max(n[2] for n in ns)],
                    expressionChanges=sum(1 for _,m in events[p] if m[0]>>4==11 and m[1]==11))
             for p,ns in notes.items()}
    return dict(**result, score=stats, key="D major", soundFontSha256=digest(SF))


if __name__=='__main__':
    tmp = WORK/'master.wav'
    wavfile.write(tmp,SR,mix())
    qa = report(tmp)
    check = WORK/'qa.json'
    check.write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf8')
    assert all(qa['checks'].values()),qa['checks']
    if '--publish' in sys.argv:
        os.replace(tmp,DEST)
        assert digest(DEST)==qa['sha256']
        os.replace(check,ROOT/'build/bgm_qa.json')
