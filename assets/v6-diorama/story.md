# The Paper Horizon — Studio 6 Declarative Template

A runnable 12-second 3-act Red Thread Studio 6 starter authored in ~60 lines of declarative `story.json` and compiled to clean, inspectable `film.py` + `mix.json`.

- **Act 1 (`opening`, 0–4.0 s, `mesa` / `warm_nostalgia`)**: Multi-plane paper hills, halftone screen, raking light, `DioramaCam` dolly push, and `origami_fold` transition.
- **Act 2 (`turn`, 4.0–8.5 s, `marine` / `cool_tension`)**: Multi-keyframe `CameraRig` spline with handheld breath and animated `focus_z` rack focus, floating memory lanterns, hinged `page_unfold`, corner era counter, and `ink_bleed` transition.
- **Act 3 (`closing`, 8.5–12.0 s, `brass` / `cathartic_gold`)**: Full-bleed Swiss `closing_lockup` bound with `grade.printshop_finish` (`cotton` stock + subtle riso ink misregistration).

Replace the procedural shapes with isolated cutouts in `plates/`, edit `story.json`, and run `direct.py compose --project <dir>` (or `direct.py patch --project <dir> --shot <id> --set ...`).
