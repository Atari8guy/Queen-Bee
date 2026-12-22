# Queen Bee for the Atari 8-bit and Apple II

A conversion of **Queen Bee**, Keith Budden's 1974 board game, for Atari 8-bit computers, with a port to the Apple II. Both are written in 6502 assembly and run on a stock 48K machine with no add-ons.

For 2 to 4 players, hot-seat (joystick on the Atari, keyboard on the Apple). Any of the seats can be played by the computer.

The Atari version is described first; see [Apple II version](#apple-ii-version) for the Apple.

## Running it

Download `QUEENBEE.XEX` and either:

- drag it into the [Altirra](https://www.virtualdub.org/altirra.html) emulator, or
- copy it to a DOS disk and binary-load it (`L` in DOS 2.0/2.5 or MyDOS; type its name at the SpartaDOS prompt).

Plug the joystick into port 1.

## Requirements

- **48K Atari** (400/800 with 48K, any XL/XE). It also fits a 40K machine, but not 32K.
- **GTIA chip.** The game screen uses GTIA mode 10 for its 9 colours. Every XL/XE has a GTIA, as do nearly all 400/800s; only very early 800s with the older CTIA show the colours wrongly.
- DOS 2.0/2.5, MyDOS or SpartaDOS. The program loads at `$2000`.

## How to play

The board is a honeycomb of hexagons. The bees sit on the corners where the lines meet, and move along the lines.

**Goal:** get your Queen into the hive in the centre. A Queen landing on any of the six corners of the centre hexagon wins. If every other player's Queen has been captured, the last player with a Queen also wins.

| Piece | Looks like | Moves |
|---|---|---|
| Queen | full-size, gold crown | exactly 1 step |
| Worker | small round bee | exactly 2 steps |
| Warrior | striped, antennae and stinger | exactly 3 steps |

- A bee must move its exact number of steps along the lines.
- It can't jump over any bee, and can't double back on itself.
- Landing on an enemy bee captures it, but not on your first turn.
- When a Queen is captured, that player is out. Their remaining bees stay on the board, frozen, and can still be captured.

### Controls

**Title screen**
- Stick up/down: number of players (2–4)
- Stick left/right: how many of them are computer players. Computers take the highest-numbered seats.
- Fire: start

**In the game**
- Stick: move the cursor (white corners) along the lines
- Fire on your own bee: select it (white bars). Fire on it again to deselect.
- Fire on a target point: move the selected bee there
- Fire on an empty point with nothing selected: pass

The Queen in the top-left corner shows whose turn it is. Moving buzzes, capturing buzzes lower, and a win plays a fanfare.

### Computer players

The computer scores every legal move and plays the best one. It always takes a winning move, captures an enemy Queen when it can, moves its Queen toward the hive, avoids leaving its Queen or the bee it moved open to capture, blocks an enemy Queen that could reach the hive next turn, and likes threatening enemy Queens. It looks one move ahead and thinks for under half a second.

## Building from source

Everything is in `src/`:

| File | What it is |
|---|---|
| `queenbee.asm` | top-level source; includes the two files below |
| `queenbee_main.asm` | game code, title screen, AI and sound (hand-written) |
| `qbdata.asm` | board bitmap and tables (generated, don't edit by hand) |
| `gen_board.py` | generates `qbdata.asm` from the board geometry |
| `asm6502.py` | small 6502 assembler used to build and test the game |
| `build_xex.py` | builds `QUEENBEE.XEX` with `asm6502.py` |
| `test_qb.py` | tests the game routines in a 6502 emulator |

**With MADS:**

```
cd src
mads queenbee.asm -o:QUEENBEE.XEX
```

The source follows MADS syntax (column-1 labels, `'ATASCII'` strings, `icl`, `run`), but the released XEX was built with the bundled assembler, and a MADS build hasn't been checked against it yet.

**With Python 3 (no other tools needed):**

```
cd src
python3 build_xex.py queenbee.asm QUEENBEE.XEX
```

**Changing the board or pieces:** the piece shapes (`BEE`, `CURSOR`, `SELECT`) and the board geometry are in `gen_board.py`. Run `python3 gen_board.py qbdata.asm` to regenerate the tables, then rebuild. The 9 screen colours are in the `COLTAB` table near the end of `queenbee_main.asm`.

## Tests

`test_qb.py` runs the game's routines in the [py65](https://github.com/mnaberez/py65) 6502 emulator (`pip install py65`). It checks:

- the move rules against a brute-force reference on 600 random boards
- setup, captures, the first-turn rule, Queen elimination and the hive win
- every byte of the drawn screen against a reference renderer
- the screen and title setup
- the computer's moves for legality, safety and good choices
- complete computer-vs-computer games for 2, 3 and 4 players

```
cd src
python3 test_qb.py
```

Joystick input, real-time timing and what the sound actually sounds like can't be tested this way; those need checking by playing it.

## Apple II version

`apple2/QUEENBEE.DSK` is a self-booting 140K disk image: no DOS is needed. Boot it in drive 1 of slot 6, on a real machine or in an emulator such as [AppleWin](https://github.com/AppleWin/AppleWin). The title screen appears in about 2 seconds.

**Requirements:** a 48K Apple II+, IIe, IIc or IIgs with a Disk II (or compatible) drive.

**Controls**

- Title screen: W/S sets the number of players, A/D how many are computers, SPACE or RETURN starts
- In the game: W/A/S/D moves the cursor along the lines (Q/E/Z/C move diagonally, but W/A/S/D alone reaches every point)
- SPACE or RETURN selects a bee, moves it, or passes on an empty point, exactly like fire on the Atari
- ESC goes back to the title screen

The board is white on black in hi-res, with a white honeycomb hive in the centre. The four armies are orange, blue, green and violet. Queens have a white crown, Workers are small, and Warriors are striped with a stinger. The rules, the computer players, the move buzz and the win fanfare are the same as on the Atari.

### Apple II files

Everything is in `apple2/`:

| File | What it is |
|---|---|
| `QUEENBEE.DSK` | the self-booting disk image |
| `qbapple.asm` | game source: Apple screen, keyboard and sound code, plus the game logic and AI copied unchanged from the Atari source (only the random tie-break comes from a software LFSR instead of POKEY) |
| `boot.asm` | boot loader: the Disk II ROM loads track 0, then it reads tracks 1-4 to `$4000` with its own 6-and-2 disk reader, modelled on DOS 3.3's |
| `aqbdata.asm` | hi-res board image and tables (generated, don't edit by hand) |
| `gen_apple.py` | generates `aqbdata.asm`, reusing the board geometry from `src/gen_board.py` |
| `build_dsk.py` | assembles the game and the boot loader and builds `QUEENBEE.DSK` |
| `test_apple.py` | tests in the py65 emulator, including booting the disk through a simulated Disk II |
| `a2render.py` | renders the hi-res screen to a picture, for previews |

**Building** (Python 3 only, uses `src/asm6502.py`):

```
cd apple2
python3 build_dsk.py
```

The sources also follow MADS syntax (`OPT H-` for raw binaries), but the disk layout comes from `build_dsk.py`.

### Apple II tests

`python3 test_apple.py` (needs `pip install py65`) checks:

- booting the `.dsk` through a simulated Disk II with standard 6-and-2 tracks, a timed data latch and stepper-motor head movement, from several starting positions on the disk
- setup, and the move rules against a brute-force reference
- every hi-res byte after redraws, cursor moves and the win screen
- the title keys, a whole move made with W/A/S/D and SPACE, and ESC
- complete computer-vs-computer games for 2, 3 and 4 players
- the speaker tone timing

The Apple II version hasn't been tried on a real Apple or in an emulator yet. The real Disk II boot ROM isn't emulated, only its documented behaviour (loading track 0 to `$0800`), and the colours and sounds still need checking on real hardware.

## Credits

- **Queen Bee** board game designed by Keith Budden (1974). This is an unofficial fan conversion, not affiliated with the designer or publisher.
- Rules reference: [Queen Bee on the Sagme Diaries blog](https://sagme.blogspot.com/2013/04/queen-bee.html).
- Atari conversion and Apple II port by Atari8guy.
