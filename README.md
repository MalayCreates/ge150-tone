# ge150-tone

Type a song or a band. Your Mooer GE150 Pro switches to a matching tone and saves it to the preset
(A, B, C or D) you are on.

```
$ ./tone
Song or band: Comfortably Numb solo
```

Claude picks the amp, cab, pedals and settings from what is known about the original rig. The result is
an approximation: expect to fine-tune it for your guitar and pickups.

**Status:** works on a real GE150 Pro. Loudness is matched between tones by estimate, not by measurement,
so some may still need a touch of AMP MST.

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
| `./tone undo` | put back what the last tone replaced; repeat to go further back |

Close Mooer's editor first: only one program can use the pedal at a time.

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
