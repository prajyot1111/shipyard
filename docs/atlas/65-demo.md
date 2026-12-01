# The demo

**Demos are HTML films.** A Shipyard demo video is one `film.html` page that draws any frame
of the film from a time alone, `renderAt(t)`: every shot, caption, camera move and fade is
a function of `t`, never of a running clock. Playwright opens the page, sets `t` frame by
frame, takes a screenshot of each, and pipes the frames to ffmpeg with the soundtrack laid
under them. The film is drawn over real stills of a sandbox Keel and plays Harbor's real
answers, so what it shows is what Shipyard did. That footage is recorded on the sandbox,
which never touches the live board: `demo/sandbox/run` refuses any board that is not the
sandbox's, and `demo/record-day` refuses at once when `KEEL_LIVE_STATE` is set.

**The film tooling is not part of this repo.** The film page, the way it is written and
checked, and the render that steps it through Playwright into ffmpeg are the owner's own
tooling, kept with each film; neither this repo nor the public release carries them. This
page describes the method by what it does, and what keel holds is the footage it is made
over (below).

**The screen-recorded edit was dropped** (c-809). The first cut of the demo was a Remotion
project that edited the recorded takes into a video, rendered by a build script that also
made the 4:5 shorts (c-568 to c-807), over a CC0 music bed. It was retired for HTML films,
and the edit, its render step, the shorts and the music were removed; they are in git
history only. Do not bring that way back: a demo is a film page rendered frame by frame.

## What keel keeps for a film

What a film needs from Keel is real footage of a real day, and that part stays. The
sandbox, its seeded day, the scenes, the recorder with its sweep, the sandbox's Harbor
(gateway, mic, capture) and the contact sheet are on [the work adapter](60-work-adapter.md)
page ("The sandbox", "The seeded day", "Recording the scenes"). A film takes its stills
from the kept takes (`recordings/NN-name/take-K/clip.stills/`) and its Harbor answers from
what `demo/scenes/harbor capture` wrote beside them.

## Recording the day: `demo/record-day`

`demo/record-day --voice <dir>` plays the whole day once, in order, so a new film has a
fresh day of takes. `--home` picks the sandbox (default `~/keel-sandbox`), `--port` its
deck, and `--dry-run` prints every command and runs none. It refuses at once when
`KEEL_LIVE_STATE` is set, and everything it runs in the sandbox goes through
`demo/sandbox/run`. It renders nothing.

1. **Setup.** `demo/sandbox/setup` builds the sandbox, unless one is there.
2. **Seed and record, as one day.** Only on a sandbox with no kept take yet, because the day
   is played once, in order. It starts the sandbox's deck (`keel serve`), drain
   (`keel drain`) and Harbor (`demo/scenes/harbor gateway --fresh`), all under
   `demo/sandbox/run`, and stops each by the pid it started. It makes the user's four lines
   (`line-1.wav` to `line-4.wav` in `--voice`) mic-ready, then plays the day:
   - the morning seed, then scenes 1 to 3;
   - scene 4, which files the export card on the deck; it finds the card's id;
   - scene 5 once the card is at its plan gate, and scene 6 while it builds;
   - scenes 7 and 8 once it is at its outcome gate;
   - the breaks seed and scene 9, then the evening seed and scenes 10 and 11.

   A voice scene's answers are captured and swept before its take can be kept. A scene that
   is not live gets up to three takes; a live one gets one. A sandbox with some takes kept
   and others not is refused: finish it with `demo/scenes/record`, or record a fresh one
   with `--home`. A sandbox with all eleven kept is left as it is, unless a kept take is of
   another day than the seed's (below): that is refused, to be recorded again with `--home`.

Every seed writes the day's version (`DAY_VERSION` in `demo/seeding/day.py`, 2 since
c-807's parallel day) into `recordings/index.json` as `day`, and the recorder notes it on
each new take (a resweep keeps the take's own). `demo/record-day` reads the kept takes'
`day` and refuses a day kept on another version, so a film is never made over takes of an
older day.

## Tests

`tests/test_scenes.py` holds `demo/record-day`'s refusals (the live-state switch, a sandbox
recorded halfway, a day kept on an older seed, no lines given, a line missing) and a dry
run's whole command list, so no step outside the day can join it. Nothing there starts a
sandbox, a browser or a recording. The seeded day itself is `tests/test_sandbox.py`'s.
