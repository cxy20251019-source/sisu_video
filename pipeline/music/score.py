"""《未落笔的晨光》. D major, film-time rubato. Run this script before master.py."""
from collections import defaultdict
import json
import random

import numpy as np
from scipy.interpolate import PchipInterpolator
from analysis import WORK, ROOT, SR
from render import midi, render


# The cue sheet belongs to the original 150 s music master, independent of the film edit.
T = json.loads((ROOT / 'assets/audio/score_clock.json').read_text(encoding='utf8'))
# program, zero-based channel, pan. Different hands allow independent phrasing/pedal.
parts = dict(Melody=(0,0,66), Flow=(0,1,57), Nylon=(24,2,40), Harp=(46,3,88),
             Bells=(8,4,77), Pluck=(45,5,85), Ground=(49,6,84), Silk=(49,7,38),
             Cantabile=(48,8,44), Cymbal=(0,9,76), Octave=(48,10,81),
             Wind=(73,11,76), Drum=(47,12,59), Rise=(119,13,53))
rng = random.Random(771949)
notes = defaultdict(list)
events = defaultdict(list)
bars = []


def key(n):
    if isinstance(n, int):
        return n
    return 12*(1+int(n[-1])) + dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11)[n[0]] + n.count('#')-n.count('b')


def cc(p, time, ctrl, value):
    events[p].append((round(time*2000), bytes([176+parts[p][1],ctrl,round(value)])))


def play(p, t, n, duration, velocity, loose=.009):
    t = max(.006, t+rng.uniform(-loose,loose))
    pitch = key(n)
    if p=='Melody':
        velocity += {81:6,85:4,76:2}.get(pitch,0)
    v = round(velocity+rng.uniform(-1.8,1.8))
    assert 0 < t < t+duration < 146 and 0 < v < 128 and 24 <= pitch <= 93
    notes[p].append([round(t,4),round(duration,4),pitch,v])


def breath(p, points):
    t, vals = zip(*points)
    curve = PchipInterpolator(t, vals)
    prev = None
    for time in np.linspace(t[0],t[-1],round(50*(t[-1]-t[0]))+1):
        value = round(float(curve(time)))
        if value != prev:
            cc(p,time,11,value)
            prev = value


for p,(prog,c,pan) in parts.items():
    events[p].append((0,bytes([192+c,prog])))
    for ctrl,v in [(7,104),(10,pan),(91,0),(93,0)]:
        cc(p,0,ctrl,v)

# Bass, left-hand open voicing, guitar strings, inner string divisi.
chords = {
    'D':    (38,'A2 D3 F#3 A3 D4 E4 F#4 A4 D5 E5 F#5 A5','D3 A3 D4 F#4 E4','D3 A3 F#4'),
    'D9':   (38,'A2 D3 F#3 A3 C#4 E4 F#4 A4 C#5 E5 F#5 A5','D3 A3 C#4 F#4 E4','D3 F#3 E4'),
    'A/C#': (37,'A2 E3 A3 C#4 E4 A4 B4 C#5 E5 A5 B5 C#6','C#3 A3 C#4 E4 B3','C#3 E3 A3'),
    'Bm':   (35,'F#2 B2 D3 F#3 A3 D4 F#4 A4 B4 D5 F#5 A5','B2 F#3 A3 D4 F#4','B2 F#3 D4'),
    'F#m':  (42,'C#3 F#3 A3 C#4 E4 F#4 A4 C#5 E5 F#5 A5 C#6','F#2 C#3 E3 A3 C#4','F#3 A3 E4'),
    'F#/A': (45,'C#3 F#3 A3 C#4 E4 F#4 A4 C#5 E5 F#5 A5 C#6','A2 F#3 A3 C#4 E4','A2 F#3 C#4'),
    'G':    (43,'D3 G3 B3 D4 F#4 G4 A4 B4 D5 F#5 G5 B5','G2 D3 G3 B3 D4','G3 B3 D4'),
    'A/G':  (43,'E3 A3 C#4 E4 A4 B4 C#5 E5 A5 B5 C#6 E6','G2 E3 A3 C#4 E4','G3 A3 C#4'),
    'D/F#': (42,'A2 D3 F#3 A3 D4 E4 F#4 A4 D5 E5 F#5 A5','F#2 D3 A3 D4 E4','F#3 A3 D4'),
    'Em':   (40,'B2 E3 G3 B3 D4 E4 G4 B4 D5 E5 G5 B5','E2 B2 G3 B3 D4','E3 G3 D4'),
    'As':   (33,'E3 A3 D4 E4 G4 A4 B4 D5 E5 G5 A5 D6','A2 E3 G3 D4 E4','A2 E3 D4'),
    'A':    (33,'E3 A3 C#4 E4 G4 A4 B4 C#5 E5 G5 A5 C#6','A2 E3 A3 C#4 E4','A2 E3 C#4'),
    'G/B':  (35,'D3 G3 B3 D4 F#4 G4 A4 B4 D5 F#5 G5 B5','B2 D3 G3 B3 D4','B2 G3 D4'),
    'D/A':  (33,'D3 F#3 A3 D4 E4 F#4 A4 D5 E5 F#5 A5 D6','A2 D3 A3 D4 F#4','A2 F#3 D4')
}


def passage(a,b,harmony,style,force):
    # Each token is one harmonic span, with optional length in quarter notes.
    items = [(s.split(':')[0],int(s.split(':')[1]) if ':' in s else 4) for s in harmony.split()]
    beat = (b-a)/sum(n for _,n in items)
    pos = 0
    for j,(name,n) in enumerate(items):
        t = a+pos*beat
        end = t+n*beat
        power = round(np.interp(j,[0,max(len(items)-1,1)],force))
        bars.append(dict(time=t, end=end, chord=name, beats=n, bpm=60/beat, style=style))
        bass,scale,guitar,pad = chords[name]
        arp = [bass]+[key(s) for s in scale.split()]
        g = guitar.split()
        i = len(bars)
        # Thumb alternates with inner strings. Top-string pinches answer the piano.
        if style in ('ink','lamp','rise','stars','return','hand','out'):
            pattern = [(0,2,1,3,1,2,4,2),(0,1,3,2,1,4,2,1),(0,2,3,1,2,1,3,4)][i%3]
            for h,k in enumerate(pattern[:n*2]):
                if (style=='return' and (j==0 or h%2)) or (style=='out' and j>0):
                    continue
                if style in ('rise','hand') and h in (2,5):
                    continue
                v = (70,53,59,54,63,55,61,50)[h]+power
                play('Nylon',t+h*beat/2+.012*(h%2),g[k],min(beat*(1.84 if k==0 else 1.08),end-t-h*beat/2+.07),v)
            if style in ('ink','lamp','rise') and n==4:
                # A few light finger returns between the eighth notes.
                for u,k in ([(1.75,2),(3.75,1)] if i%2 else [(.75,1),(2.75,2)]):
                    play('Nylon',t+u*beat,g[k],beat*.51,49+power)
            if style in ('ink','lamp','out') and i%2==1:
                play('Nylon',t+.032,g[3],beat*1.6,54+power)
        if style not in ('ink','out','return'):
            cc('Flow',t+.045,64,108)
            cc('Flow',end-.044,64,0)
            if style in ('sun','climb'):
                order = ([0,1,2,3,4,5,7,8,10,9,8,7,5,4,3,1] if i%2 else
                         [0,1,3,4,6,7,8,9,11,10,8,7,6,5,4,3])
                if style=='climb':
                    order = [0,1,2,3,4,5,4,3,2,3,4,5,7,6,5,4] if i%2 else [0,1,2,4,5,4,3,2,1,3,4,5,6,7,5,4]
                grid = 4
            else:
                order = [[0,1,3,4,5,4,3,2],[0,2,4,3,5,4,6,5],[0,1,2,4,3,5,4,3]][i%3]
                grid = 2
            for h in range(n*grid):
                if style=='stars' and (j>=3 and h>2 or h in [3,6]):
                    continue
                idx = order[h%len(order)]
                if style=='sun' and h>=16:
                    idx = [2,4,5,7][h-16]
                vel = (66 if h==0 else 56 if h%grid==0 else 48)+power
                if grid==4:
                    vel += 3*np.sin(h*np.pi/8)
                play('Flow',t+beat*h/grid,arp[idx],beat*(1.3 if h==0 else .63),vel)
            if style in ('lamp','rise','gallery','hand','stars') and n>=3 and t<107:
                # One arch evolves across successive pairs of bars.
                cells = ([(1.25,2),(1.75,3),(2.25,5),(2.75,6)]
                         if i%2 else [(.75,2),(1.25,3)])
                if style in ('gallery','rise') and n==4:
                    cells += [(3.25,6),(3.75,4)]
                for u,k in cells:
                    if k not in (order[int(u*2)],order[(int(u*2)+1)%8]):
                        play('Flow',t+u*beat,arp[k],.29,52+power)
            if style in ('sun','climb','rise','gallery','hand'):
                play('Flow',t+.022,bass+12,beat*1.7,54+power)
        if style in ('gallery','climb'):
            for h in range(n):
                if h==0 or h%2 and (i+h)%3:
                    play('Pluck',t+h*beat,bass+12 if h==0 else arp[3],.21,78+power)
                if (h+i)%3 or style=='climb':
                    play('Pluck',t+(h+.5)*beat,arp[4+(i+h)%3],.15,67+power)
        if style in ('lamp','rise','climb','sun','hand','stars') and t<108:
            for q,k in enumerate(pad.split()):
                # Adjacent common tones are joined after the full score is written.
                play('Ground' if q==0 else 'Silk',t-.085+q*.02,k,end-t+.055,67+power-3*q)
        pos += n
    return beat


intro = passage(0,7.6,'D A/C# Bm','ink',(3,1))
turn = passage(7.6,17,'F#/A G D/F# Em:1 A:2','ink',(0,-2))
a = passage(17,37.4,'D A/C# Bm F#/A G D/F# Em:2 As:2 D9','lamp',(-3,2))
lift = passage(37.4,49.7,'G A/G F#m Bm Em:2 A:2','rise',(1,5))
old = passage(49.7,63.3,'G:4 D/F#:4 Em:4 Bm:4 G:3 A:3','gallery',(0,3))
light = passage(63.3,73.3,'D9 G/B Em As:2 A:2','gallery',(4,0))
night = passage(73.3,83.4,'Bm G D/F# Em','climb',(-5,1))
bridge = passage(83.4,92.2,'G:4 G/B:3 As:4 A:3','climb',(1,9))
b = passage(92.2,100.4,'G:4 A/G:4 F#m:2 Bm:3','sun',(11,8))
stars = passage(100.4,107.4,'G:4 D/F#:4 Em:3','stars',(0,-4))
quiet = passage(107.4,113.58,'As:2 A:2 D9:3 D:3','stars',(-4,-12))
solo = passage(116,122,'D:4 A/C#:3 Bm:2','return',(-6,-4))
give = passage(122,131.2,'G D/F# Em As:1 A:2','hand',(-3,7))
final = passage(131.2,138.6,'G:4 A:4 D:4','sun',(10,8))
out = passage(138.6,143.8,'D9 D','out',(-4,-9))

# A phrase uses quarter-note lengths. A dash is a rest, + marks a soft chord.
def line(t, beat, text, strength, p='Melody', shift=0):
    pos = 0
    for chunk in text.split('|'):
        for item in chunk.split():
            token, dur = item.split(':') if ':' in item else (item,'1')
            d = float(dur)
            if token != '-':
                velocity = strength+(4 if pos%2==0 else 0 if pos%1==0 else -3)
                velocity += 2 if d>=1.5 else -3 if d<.5 else 0
                for i,n in enumerate(reversed(token.split('+'))):
                    lead = .015 if p=='Melody' else -.085 if p in ('Octave','Cantabile') else -.04
                    frac = 1.025 if p=='Melody' else 1.015 if p in ('Octave','Cantabile') else .88
                    play(p,t+pos*beat+lead-.018*i,key(n)+shift,d*beat*frac,velocity-i*12)
            pos += d
    return pos


def glint(t, length, pitches, v, p='Harp'):
    keys = pitches.split()
    for i,n in enumerate(keys):
        u = i/len(keys)
        play(p,t+length*(1.24*u-.24*u*u),n,.72+.75*u,v+8*u,.004)


# The open fifth A–E resolves down a step. A second answer reaches the sixth.
A = ('F#4:.5 A4:.5 E5:1.5 D5:.5 B4:.5 A4:.5 | C#5:1.5 B4:.5 A4 E4 | '
     'F#4:.5 A4:.5 E5 D5:1.5 F#5:.5 | E5:2 C#5 -:.5 A4:.5 | '
     'B4:.5 D5:.5 A5:1.5 G5:.5 F#5:.5 E5:.5 | F#5:1.5 E5:.5 D5 A4 | '
     'B4:.5 D5:.5 G5 F#5:.5 E5:.5 D5:.5 E5:.5 | D5:3 -')
assert line(17,a,A,78)==32
line(.025,intro,'F#4:.5 A4:.5 E5:1.5 D5:.5 B4:.5 A4:.5 | C#5:1.5 B4:.5 A4 - | '
     'F#4:.5 A4:.5 E5 D5:2',77)
line(7.6,turn,'-:.5 C#5:.5 E5:1.5 C#5:.5 A4 | B4:.5 D5:.5 A5:1.5 G5:.5 F#5 | '
     'E5 D5:1.5 A4:.5 F#4 | G4:.5 B4:.5 E5:1.5 -:.5',74)
for t,n in [(.11,'A4'),(1.27,'F#5'),(7.63,'A5'),(10.81,'B5'),(15.16,'G5')]:
    play('Harp',t,n,1.14,47)
glint(16.19,.75,'A3 E4 A4 B4 C#5 E5',43)
line(37.4,lift,'B4:.5 D5:.5 F#5 A5:1.5 B5:.5 | A5:1.5 E5:.5 C#5 E5 | '
     'F#5:1.5 A5:.5 C#6 B5:.5 A5:.5 | B5:2 A5:.5 F#5:.5 D5 | '
     'E5:.5 G5:.5 B5 A5:.5 G5:.5 E5:.5 C#5:.5',79)
line(17+a*6,a,'-:.5 E4:.5 A4 | B4:1.5 A4:.5 F#4:2 | A4:2 -:2',62,'Wind')
line(17+a*21,a,'A4 D5 F#5 | E5:2 D5:1.5 -:.5 | A4 D5:.5 E5:.5 F#5:1.8',64,'Wind')
line(37.4+lift*4,lift,'C#5 E5:2 A4 | C#5:1.5 A4:.5 F#4 A4 | B4 D5 F#5:2',66,'Wind')
glint(41.53,.87,'A3 C#4 E4 A4 C#5 E5 A5',47)
glint(48.88,.80,'A3 E4 A4 B4 C#5 E5 A5 C#6',51)

# A question passed from the keyboard to flute across the gallery.
line(49.7,old,'D5:.5 G5:.5 B5:1.5 A5:.5 F#5 | E5:.5 F#5:.5 A5 D5:1.5 -:.5 | '
     'B4:.5 D5:.5 G5:1.5 F#5:.5 E5 | D5:2 -:2 | B4 D5:.5 G5:.5 A5 | E5:2 -',75)
line(49.7+old*11,old,'B4 D5:1.5 F#5:.5 A5 F#5 | D5:2 B4 | C#5 E5:1.8',63,'Wind')
line(63.3,light,'F#5:.5 A5:.5 C#6 D6:1.5 A5:.5 | B5:1.5 A5:.5 F#5 D5 | '
     'E5:.5 G5:.5 B5:1.5 G5:.5 E5 | D5:.5 E5:.5 A5 G5:.5 E5:.5 C#5',76)
for t,n in [(49.73,'B5'),(54.66,'G5'),(59.62,'D6'),(63.32,'F#5'),(68.34,'B5')]:
    play('Bells',t,n,1.25,48)
glint(56.9,1.3,'D4 F#4 A4 B4 D5 F#5 A5',49)
glint(62.41,.86,'E4 A4 C#5 E5 A5 C#6',54)
glint(72.39,.81,'A5 E5 C#5 A4 E4 C#4',51)

line(73.3,night,'F#4:.5 A4:.5 E5 D5:2 | -:.5 B4:.5 D5 F#5:1.5 E5:.5 | '
     'D5:1.5 A4:.5 F#4 A4 | B4:.5 D5:.5 E5 G5:2',75)
line(83.4,bridge,'-:.5 D5:.5 F#5 A5:1.5 G5:.5 | F#5 D5 B4 | '
     'D5:.5 E5:.5 A5:1.5 G5:.5 E5 | C#5 E5:.5 A5:.5 B5:.5 C#6:.5',81)
line(83.4,bridge,'B4:2 A4 G4 | B4:1.5 D5:.5 G5 | E5:2 D5:2 | C#5:1.5 E5 A5:.5',67,'Wind')
glint(91.32,.87,'A3 E4 G4 A4 C#5 E5 G5 A5 C#6',56)

# B: octave ensembles sing the longer arc. Piano adds the short answers.
B = 'D5:1.5 F#5:.5 A5:2 | B5:1.5 A5:.5 E5:2 | F#5 A5 | B5:1.5 A5:.5 F#5'
B2 = 'D5:1.5 F#5:.5 A5:2 | B5:1.5 A5:.5 E5 C#5 | D5:4'
for start,beat,theme in [(92.2,b,B),(131.2,final,B2)]:
    for p,v,shift in [('Cantabile',83,0),('Octave',78,-12)]:
        line(start,beat,theme,v,p,shift)
    line(start,beat,'G4+B4+D5:1.5 F#5:.5 A5 B5:.5 D6:.5 | B5:1.5 A5:.5 E5 C#5 | '+
         ('F#5 A5 B5:1.5 A5:.5 F#5' if start<100 else 'F#4+A4+D5:2 A5:.5 F#5:.5 E5:.5 D5:.5'),86)
    line(start,beat,'- B5:.5 A5:.5 D6:2 | E5:2 C#6 A5 | '+
         ('C#6:2 D6:2 -' if start<100 else 'F#5:1.5 A5:.5 D6:1.8'),65,'Wind')
    glint(start+.012,1.14,'G2 D3 B3 D4 F#4 A4 B4 D5 F#5 A5 D6',57)
    for p in ['Cantabile','Octave']:
        breath(p,[(start-.14,64),(start+.4,95),(start+1.89,109),(start+2.44,91),
                  (start+3.06,107),(start+4.41,83),(start+5.19,95),
                  (start+6.04,113),(start+beat*(13 if start<100 else 12),52)])
    # A real cymbal sample on standard drum channel 10 and a separate rising wash.
    play('Rise',start-1.37,60,1.36,53)
    play('Cymbal',start,49,2.4,57,.002)
    for h in range(12):
        play('Drum',start-1.65+1.63*(h/12)**.88,45,.115,32+2.6*h)
    play('Drum',start,43,1.27,83,.001)

line(100.4,stars,'D5:.5 B4:.5 A4:1.5 G4:.5 B4 | A4:1.5 D5:.5 F#5 E5 | D5 B4 G4',73)
line(107.4,quiet,'A4 D5 C#5:1.5 E5:.5 | A4+D5:2 - | F#4+A4:2 -',68)
line(116,solo,'F#4:.5 A4:.5 E5:1.5 D5:.5 B4:.5 A4:.5 | C#5:1.5 B4:.5 A4 | F#4+D5:2',71)
play('Flow',116.68,'D3',1.87,50)
play('Flow',116.73,'A3',1.67,43)
play('Flow',120.68,'B2',1.41,48)
line(122,give,'B4:.5 D5:.5 A5:1.5 G5:.5 F#5:.5 E5:.5 | F#5:1.5 E5:.5 D5 A4 | '
     'B4 D5 E5 G5 | A5 E5:.5 A5:.5 C#6',78)
line(122+3*give,give,'D5 | A4:1.5 D5:.5 F#5:2 | G5:1.5 F#5:.5 E5 B4 | D5 C#5 E5',65,'Wind')
glint(130.36,.81,'A3 E4 A4 B4 C#5 E5 A5',52)
line(138.6,out,'F#4+A4+E5:1.5 D5:.5 A4:2',69)
glint(141.12,1.44,'D3 A3 C#4 E4 F#4 A4',45,'Nylon')
for i,n in enumerate('D3 A3 F#4 C#5 E5 A5 D6'.split()):
    play('Melody',141.22+[0,.075,.18,.29,.4,.67,1.24][i],n,2.95,52+[0,-4,1,0,-1,4,7][i])
cc('Melody',141.28,64,110)
cc('Melody',145.48,64,0)

for p in ('Ground','Silk'):
    breath(p,[(16.84,25),(21.2,54),(24.65,42),(30,60),(32,50),(36.4,71),
              (39.1,62),(43.3,75),(46.5,77),(49.74,43),(73.17,43),(77.3,63),
              (79.12,48),(83.4,72),(86.7,78),(88.3,72),(91.6,99),(92.23,109),
              (96,95),(98.5,104),(100.5,64),(103,53),(107.5,30),(109,18),
              (121.8,33),(125,61),(128,81),(130.9,103),(133.1,106),(135,94),
              (136.7,106),(138.66,46)])
for start,end in [(20.76,25.94),(30.35,37.36),(39.78,44.79),(56.47,63.25),(83.3,92.18),
                  (92.66,100.28),(123.73,131.1),(131.7,138.57)]:
    d=end-start
    breath('Wind',[(start,48),(start+.36,88),(start+d*.43,79),(start+d*.7,94),(end,47)])


# Light pedal exchanges, clearing on harmonic changes and at exposed rests.
for chord in bars:
    t = chord['time']
    stop = chord['end']
    if t<138.6:
        beat = 60/chord['bpm']
        spans = [(t,stop)]
        if chord['beats']>=4 and chord['style'] not in ('return','stars'):
            spans = [(t,t+2*beat),(t+2*beat,stop)]
        for a0,b0 in spans:
            cc('Melody',a0+.062,64,94)
            cc('Melody',b0-.055,64,0)

def sequence():
    for p,ns in notes.items():
        by_pitch = {}
        joined = []
        for n in sorted(ns):
            t,d,k,v = n
            prev = by_pitch.get(k)
            if prev:
                stop = prev[0]+prev[1]
                if p in ('Ground','Silk') and abs(stop-t)<.1 and t+d-prev[0]<5.3:
                    prev[1] = t+d-prev[0]
                    continue
                if stop>=t-.018:
                    prev[1] = t-prev[0]-.018
                    assert prev[1]>.03, (p,prev,n)
            by_pitch[k] = n
            joined.append(n)
        notes[p] = joined
        c = parts[p][1]
        for t,d,k,v in joined:
            events[p].extend([(round(t*2000),bytes([144+c,k,v])),
                              (round((t+d)*2000),bytes([128+c,k,42]))])


sequence()
if __name__ == '__main__':
    import sys
    midi(WORK/'Morning_Light.mid', events, T['shotsSec'])
    (WORK/'performance.json').write_text(json.dumps(dict(bars=bars,notes=notes),indent=1))
    if "--midi-only" in sys.argv: sys.exit(0)
    for p in parts:
        print(p,len(notes[p]),flush=True)
        render(p,events[p])
