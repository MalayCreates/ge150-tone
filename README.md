# ge150-tone

Type a song or a band. Your Mooer GE150 Pro switches to a matching tone and saves it to the preset
(A, B, C or D) you are on.

```
$ ./tone
Song or band: Comfortably Numb solo
```

Claude picks the amp, cab, pedals and settings from what is known about the original rig. The result is
an approximation: expect to fine-tune it for your guitar and pickups.

**Status:** works on a real GE150 Pro. New tones get an estimated loudness; `match` evens them out by
measuring. `match` itself has so far only been tested against a simulated pedal.

## Setup

Needs Linux, Python 3.9+, and [Claude Code](https://claude.com/claude-code) installed and logged in
(each lookup counts towards your Claude usage). There are no Python packages to install.

Allow your user to open the pedal, once:

```
sudo cp 70-ge150pro.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
```

Then unplug the pedal's USB cable and plug it back in.

## Use

| Command | |
|---|---|
| `./tone` | keep asking for songs |
| `./tone Metallica` | one tone, then exit |
| `./tone match` | make the preset you are on as loud as your reference tone |
| `./tone match set` | make the preset you are on the reference |
| `./tone undo` | put back what the last change replaced; repeat to go further back |

Close Mooer's editor first: only one program can use the pedal at a time.

### Matching loudness

`match` listens to the pedal over USB while you strum, shifts the preset's EQ up or down, then asks you to
strum again to check. The first preset you use it on becomes the reference. Push the rocker pedal toe-down
and play the same chords equally hard each time. If the loudness does not follow, the preset is put back.
No recording is kept. It needs `ffmpeg` and `pactl` (PipeWire or PulseAudio).

## Your presets

Each tone **overwrites the preset you are on**. Before its first change the app saves all 200 presets to
`~/.local/share/ge150-tone/original-presets.json`, and it records every preset it replaces for `undo`.
Expression pedal settings are kept. Every save is read back from the pedal to check it.

The app can only send five commands: connect, read all, read current, select and store.

## Tests

```
python3 -m unittest discover tests
```

## Credits

The USB protocol and model catalog come from Klaus Hofrichter's
[ge150pro-editor](https://github.com/klaushofrichter/ge150pro-editor) (MIT), which is also a good way to
fine-tune a tone. Unofficial: not affiliated with or endorsed by Mooer.
