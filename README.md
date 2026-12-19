# Queen Bee for the Atari 8-bit

A conversion of **Queen Bee**, Keith Budden's 1974 board game, for Atari 8-bit computers. It is written in 6502 assembly and runs on a stock 48K machine with no add-ons.

For 2 to 4 players, hot-seat with one joystick. Any of the seats can be played by the computer.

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

## Credits

- **Queen Bee** board game designed by Keith Budden (1974). This is an unofficial fan conversion, not affiliated with the designer or publisher.
- Rules reference: [Queen Bee on the Sagme Diaries blog](https://sagme.blogspot.com/2013/04/queen-bee.html).
- Atari conversion by Atari8guy.
