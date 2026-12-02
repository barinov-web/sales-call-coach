"""Voice the narration with ElevenLabs, one MP3 + character timings per sentence.

ELEVENLABS_API_KEY=... python3 tts.py <voice_id> [s1 s2 ...]
The walkthrough uses the premade voice "Eric" (cjVigY5qzO86Huf0OWal), model eleven_multilingual_v2.
"""
import json, os, sys, base64, urllib.request
K=os.environ["ELEVENLABS_API_KEY"]; V=sys.argv[1]; only=sys.argv[2:] 
S=json.load(open('script.json'))
for i,s in enumerate(S):
    if only and s["id"] not in only: continue
    body={"text":s.get("tts",s["text"]),"model_id":"eleven_multilingual_v2",
          "voice_settings":{"stability":0.55,"similarity_boost":0.75,"style":0.1,"use_speaker_boost":True,"speed":0.97},
          "previous_text":S[i-1]["text"] if i else None,"next_text":S[i+1]["text"] if i+1<len(S) else None}
    req=urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{V}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps(body).encode(),headers={"xi-api-key":K,"Content-Type":"application/json"})
    try:
        d=json.load(urllib.request.urlopen(req,timeout=120))
    except urllib.error.HTTPError as e:
        print(s["id"],e.code,e.read()[:300]); break
    open(f'{s["id"]}.mp3','wb').write(base64.b64decode(d["audio_base64"]))
    json.dump(d["alignment"],open(f'{s["id"]}.align.json','w'))
    print(s["id"], round(d["alignment"]["character_end_times_seconds"][-1],2))
