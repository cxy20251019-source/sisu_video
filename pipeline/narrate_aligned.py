"""Use one transcript for synthesis and display, retain the actual word timing track."""
import asyncio,hashlib,json,re
from pathlib import Path
import edge_tts
from common import ROOT, SR, load, save, ff, samples, digest, storyboard
def clean(s):
    return re.sub(r'[^\w]','',s)
folder=ROOT/'build/speech'
voice='zh-CN-YunjianNeural'
async def create(row):
    text=row['text']
    assert text==''.join(row['subtitleText'])
    rate=row.get('rate','-12%')
    key=hashlib.sha256((voice+text+rate+'-2Hz').encode()).hexdigest()[:16]
    media=folder/(key+'.mp3')
    meta=folder/(key+'.jsonl')
    if not (media.is_file() and meta.is_file() and meta.stat().st_size):
        for k in range(4):
            try:
                await edge_tts.Communicate(text,voice=voice,rate=rate,pitch='-2Hz',boundary='WordBoundary').save(str(media),str(meta))
                break
            except Exception:
                if k==3:raise
                await asyncio.sleep(2)
    words=[json.loads(line) for line in meta.read_text('utf8').splitlines()]
    words=[x for x in words if x['type']=='WordBoundary']
    assert clean(''.join(x['text'] for x in words))==clean(text),(words,text)
    tmp=folder/(key+'.wav')
    # Preserve original start and every internal pause. Decode MP3 and keep its time base.
    af=('highpass=f=75,equalizer=f=180:t=q:w=1.2:g=1.8,equalizer=f=3200:t=q:w=1.4:g=1.3,'
        'acompressor=threshold=-18dB:ratio=2.0:attack=12:release=140,aresample=48000')
    end=(words[-1]['offset']+words[-1]['duration'])/1e7
    ff('-i',media,'-af',af,'-t',f'{end+.34:.6f}','-ar',str(SR),'-ac','2','-c:a','pcm_s16le',tmp)
    n=samples(tmp)
    sha=digest(tmp)
    out=ROOT/'assets/audio/voice'/f"{row['id']}.wav"
    out.parent.mkdir(exist_ok=True,parents=True)
    import shutil
    shutil.copyfile(tmp,out)
    tick=lambda x:round(x*SR/10000000)
    row.update(path=out.relative_to(ROOT).as_posix(),samples=n,durationSec=n/SR,sha256=sha,
        spokenText=text,rate=rate,words=[dict(text=x['text'],begin=tick(x['offset']),end=tick(x['offset']+x['duration'])) for x in words])
    print(row['id'],round(n/SR,2),round(row['words'][-1]['end']/SR,2),text,flush=True)
    return row
def cues_for(row):
    words=row['words']
    cursor=0
    cues=[]
    for line in row['subtitleText']:
        start=cursor
        while len(clean(''.join(w['text'] for w in words[start:cursor])))<len(clean(line)):
            cursor+=1
            if cursor>len(words):raise ValueError(line)
        assert clean(''.join(w['text'] for w in words[start:cursor]))==clean(line),line
        a=words[start]['begin']
        b=words[cursor-1]['end']
        limit=words[cursor]['begin'] if cursor<len(words) else row['samples']
        tail=limit if limit-b<.43*SR else b+round(.28*SR)
        cues.append(dict(utteranceId=row['id'],text=line,startSample=a,endSample=tail))
    assert cursor==len(words)
    return cues
async def main():
    folder.mkdir(exist_ok=True,parents=True)
    audio=load(ROOT/'manifests/audio.json')
    caps=load(ROOT/'manifests/captions.json')
    board=storyboard(ROOT)
    rows=[]
    for row in board['utterances']:
        rows.append(await create(row))
    caps['cues']=[c for r in rows for c in cues_for(r)]
    audio.update(utterances=rows,voice=voice,resolvedVoice=voice+' / -2Hz / per-utterance rate',rate='per-utterance')
    save(ROOT/'manifests/audio.json',audio)
    save(ROOT/'manifests/captions.json',caps)
if __name__=='__main__': asyncio.run(main())
