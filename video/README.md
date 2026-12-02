# Walkthrough video

How `site/video/walkthrough.mp4` was made. All steps run on a laptop.

1. `script.json`: the narration, one sentence per scene (`tts` holds a spelling hint for the voice where needed).
2. `tts.py`: voices each sentence with ElevenLabs (premade voice "Eric", model `eleven_multilingual_v2`) and saves the character timings used for the subtitles.
3. `capture.py`: opens the demo (served locally by `serve.py`, which supports range requests so the audio player can seek; `python3 -m http.server` does not) in headless Chromium and records each scene as screen frames, timed to the narration.
4. `assemble.py`: turns the frames into 1080p video, places each sentence at the start of its scene, normalises loudness and burns in subtitles (ffmpeg).

```bash
cd video
# the call recordings live in data/audio; copy them into the demo as the Pages workflow does
python3 -c "import json,shutil,os; os.makedirs('../site/audio',exist_ok=True); [shutil.copy2(f'../data/audio/{c}.mp3', f'../site/audio/{c}.mp3') for c in json.load(open('../data/audio/selection.json'))]"
python3 serve.py ../site 8779 &   # the demo, with seeking
ELEVENLABS_API_KEY=... python3 tts.py cjVigY5qzO86Huf0OWal
python3 capture.py dur.json        # dur.json: seconds per scene (narration + pause)
python3 assemble.py dur.json walkthrough.mp4 --audio
```
