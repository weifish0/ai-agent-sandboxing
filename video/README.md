# Demo video (Remotion)

~3.5-minute demo of the project, narrated in a team member's own voice (Gemini TTS voice clone).

| Path | What |
| --- | --- |
| `voiceover/build_script.py` | Builds `voiceover/script.json`; every number spoken is read from `../results/summary.json` |
| `public/vo/` | Narration MP3s + `manifest.json` (real durations drive scene lengths) |
| `capture/term_capture.py` | Runs real commands on the lab VM; `capture/sessions.json` is replayed verbatim by the `Terminal` component |
| `src/scenes/Scenes.tsx` | The 13 scenes, styled like the slide deck (`slides/deck.css` tokens in `src/theme.ts`); charts read `src/data/summary.json` |
| `scripts/sync-data.sh` | Copies summary / sessions / manifest into `src/data/` |
| `scripts/render.sh` | Renders `out/demo.mp4` |

```bash
npm i
python3 voiceover/build_script.py
python3 ~/.agents/skills/video-voiceover-tts/scripts/tts.py --input voiceover/script.json --out public/vo --format mp3 --fps 30
./scripts/sync-data.sh
npm run dev            # Remotion Studio preview
./scripts/render.sh    # -> out/demo.mp4
```

**Known issue:** Remotion's headless renderer hangs at "Waiting for root component to load" when the project path
contains non-ASCII characters (this repo sits under a CJK folder). `scripts/render.sh` mirrors the project to an
ASCII path (`$TMPDIR/remotion-ai-sandboxing`) and renders there.
