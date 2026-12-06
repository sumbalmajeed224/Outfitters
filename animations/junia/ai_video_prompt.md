# Junia hilltop: prompt for an image-to-video tool

Use with Runway (Gen-4 / Aleph), Kling, Google Veo or Luma Ray, with `source.png`
as the start frame. Generate 8 s at 24 fps, 16:9, with audio off. The sound and
narration are added afterwards with `render.py`.

## Prompt

Cinematic live-action shot, 24 fps, keep the reference image exactly: the same
woman, face, freckles, braided brown hair, olive raincoat, cream dress and
patched backpack, the same cobbled road, wall and town below. Steady rain at
dusk.

0–2.5 s: locked-off camera. The dark green coach behind her pulls away up the
road into the rain mist; its red tail lights shrink and fade, and their red
reflections on the wet cobbles fade with them. She stands still, gripping her
backpack strap, face tilted slightly down.

2.5–5 s: a very slow push-in on her begins. She exhales and a soft visible breath
drifts from her lips. She glances back once over her right shoulder toward the
fading tail lights, then back.

5–8 s: she slowly turns her face toward the town below, jaw tightening, eyes
lifting. She ends on tired resolve, looking toward the town.

Throughout: wind lifts her loose braid and coat hem, rain ripples the puddles,
and mist drifts over the hills and town.

## Negative prompt

morphing, face drift, changing face, extra people, duplicate characters, warped
hands, extra fingers, objects appearing or disappearing, sudden camera moves,
text, subtitles, watermark, cartoon style, flicker

## Tips

- Tools that support start + end frames (Kling, Luma, Runway): leave the end
  frame empty. Forcing an end frame without her turned head fights the action.
- If the head turn drifts her face, generate two clips: 0–4 s (coach leaves,
  breath, glance back) and 4–8 s (turn toward the town). Then cut them together.
- Most tools cap clips at 5–10 s. Pick 8 s or 10 s and trim.
