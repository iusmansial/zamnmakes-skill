# A Thousand Miles

A 20-second fictional memory. A father promises the sea to a child who lives in the desert. The viewer hears surf before there is any water.

> When I was six, my dad promised me the ocean.
> We lived a thousand miles from the sea.
> Then one morning, I woke up.
> And there it was.
> He'd painted it on my ceiling.

| Time | Picture | Sound |
| --- | --- | --- |
| 0–3.4 | A shell at a child's ear. The paper sea rises around her. | Foam, distant wings and the first notes of Tide. |
| 3.4–7.7 | A wave clears to a dry valley. Telephone poles pass at different speeds. The setting sun fills the frame. | Leave space after “sea” for a different explanation. |
| 7.7–10.27 | Match the sun to a round paint tin. The brush sweeps across the camera. | Lid, drop and wet bristles timed to the strokes. |
| 10.27–15.2 | Blue paint opens into a whale, dappled light and a school of tiny fish. | Strata enters from underneath. Hold the breath after “there it was.” |
| 15.2–20 | Pull the whole moving sea into perspective overhead. Only now reveal the sleeping child. | Return to the opening surf and let the last word settle. |

## Production

Six original transparent cutouts generated with OpenAI image generation. Each [art prompt](art-prompts.json) combines the common print treatment with one subject description. Choose an image tool that can keep transparent edges, or isolate each subject locally. The house, mesa, child with shell, whale, brush and bed are independent plates. The flock, layered waves, telegraph poles, paint tin, fish, bubbles, light and bedroom projection are drawn in [film.py](film.py) and the printshop library. Mesa and Marine supply the inks. Every frame uses the same 1600 × 900 design space.

The narrator is the local Kokoro English voice af_bella, rendered once at speed 0.86. The source WAV is time-stretched to 0.904× playback speed. The five entries in [mix.json](mix.json) place pauses in that performance. The [captions](voice/captions.srt) describe the final timeline. To use the planner with these captions, supply the **rendered voice stem** from build/voice.wav. The source in voice/voice.wav has shorter pauses.

The two musical cues and the scene effects come from the [sound bank](../../references/sound-bank.md). This is an illustrative story, with no documentary claim. Use the match in shape and the change in perspective as techniques to borrow for another story.
