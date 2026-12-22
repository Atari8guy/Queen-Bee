; ==========================================================================
;  QUEEN BEE  -  Apple II version (48K II+ and later), 6502 assembly
;  Hot-seat game for 2, 3 or 4 players; any seats can be the computer.
;
;  Keys
;    Title      W/S = number of players, A/D = computer players,
;               SPACE or RETURN = start
;    Game       W/A/S/D = move the cursor along the lines (Q/E/Z/C diagonals)
;               SPACE or RETURN on your own bee: select it (again: deselect)
;               with a bee selected: SPACE/RETURN on the target point to move
;               SPACE/RETURN on an EMPTY point with nothing selected: pass
;               ESC = back to the title screen
;
;  Display: hi-res page 1 (280x192). Bees: orange, blue, green, violet;
;  queen = white crown, worker = small, warrior = striped with stinger.
;  Loaded to $4000 by the boot loader (boot.asm) and started there.
;  Build:  mads qbapple.asm -o:QBAPPLE.BIN   (raw binary for $4000)
;  or:     python3 build_dsk.py               (self-booting QUEENBEE.DSK)
; ==========================================================================

            OPT H-                  ; MADS: raw binary, no Atari file headers

; ---- Apple II I/O ----------------------------------------------------------
KBD     = $C000        ; keyboard: bit 7 set = key waiting
KBDSTRB = $C010        ; clear the keyboard strobe
SPKR    = $C030        ; speaker: any access clicks it
TXTCLR  = $C050        ; graphics
TXTSET  = $C051        ; text
MIXCLR  = $C052        ; full screen (no text lines)
LOWSCR  = $C054        ; page 1
HIRES   = $C057        ; hi-res

; ---- computer player variables (zero page; nothing else runs) --------------
RS      = $80          ; REACH: start vertex
RV      = $81          ; REACH: steps
RA      = $82          ; REACH: first step
RB      = $83          ; REACH: second step
RI      = $84          ; REACH: loop indices
RJ      = $85
RK      = $86
HVEC    = $87          ; 2 bytes: REACH endpoint handler
AISRC   = $89          ; move being generated / evaluated
AIDST   = $8A
SCL     = $8B          ; 16-bit score of the move being evaluated
SCH     = $8C
BSL     = $8D          ; best score so far
BSH     = $8E
BESTS   = $8F          ; best move
BESTD   = $90
SVO1    = $91          ; saved board cells while a move is tried
SVT1    = $92
SVO2    = $93
SVT2    = $94
VICT    = $95          ; owner of a captured queen (0 = none)
EOWN    = $96          ; enemy being scanned
ETYP    = $97
HTHR    = $98          ; 1 = an enemy queen can reach the hive
QTHR    = $99          ; 1 = moved bee threatens an enemy queen
MT      = $9A          ; type of the moving bee
NMOV    = $9B          ; number of candidate moves
MI      = $9C          ; candidate index
NC      = $9D          ; number of computer players (the highest-numbered seats)
TMP3    = $9E
EVV     = $9F          ; EVAL: vertex being scanned

; ---- game variables ---------------------------------------------------------
ZS      = $A2          ; 2 bytes: source pointer (glyph / bitmap)
ZD      = $A4          ; 2 bytes: destination pointer (screen)
ZT      = $A6          ; 2 bytes: table pointer (cursor neighbour tables)
SRCV    = $A8          ; source vertex of a move
DSTV    = $A9          ; destination vertex of a move
STEPS   = $AA          ; number of steps of the moving bee
OKF     = $AB          ; result flag: 1 = legal
AV      = $AC          ; path search: intermediate vertex 'a'
VV      = $AD          ; drawing: vertex (96 = indicator, 97 = hive centre)
IDX     = $AE          ; drawing: glyph index
OLDC    = $AF          ; previous cursor vertex
PLR     = $B0          ; current player 1..4
NP      = $B1          ; number of players 2..4
CUR     = $B2          ; cursor vertex
SEL     = $B3          ; selected vertex, $FF = none
WIN     = $B4          ; winner 1..4, 0 = none yet
TURNDN  = $B5          ; 1 = turn finished
CNT     = $B6          ; loop counter
LASTW   = $B7          ; setup: player being placed
TMP     = $B8
TMP2    = $B9
CX      = $BA          ; drawing: byte column
CY      = $BB          ; drawing: top line
CNT2    = $BC          ; outer loop counter
SNDI    = $BD          ; sound step
SVOX    = $BE          ; 1 = last move was a capture
SEEDL   = $C0          ; random number generator state (16-bit LFSR)
SEEDH   = $C1
TP      = $C2          ; TONE: half-period loop count
TNL     = $C3          ; TONE: number of half cycles
TNH     = $C4
QUITF   = $C5          ; 1 = ESC pressed: back to the title
CURON   = $C6          ; 1 = cursor shown (it blinks while waiting for a key)
BLKL    = $C7          ; blink timer
BLKH    = $C8

; ---- RAM arrays (above the program, below $9600) ---------------------------
ATK     = $9000        ; 96 bytes: 1 = an enemy can land here next turn
MLSRC   = $9100        ; candidate moves (max 128)
MLDST   = $9180
OWN     = $9200        ; owner per vertex: 0 empty, 1..4 player
TYP     = $9260        ; type per vertex: 1 queen, 2 worker, 3 warrior
ALIVE   = $92C0        ; per player: 1 = queen still on board
FIRST   = $92C8        ; per player: 1 = has already made a turn

; ==========================================================================
            ORG $4000
START
            CLD
            LDX #$FF
            TXS
            LDA #$E1                ; LFSR seed (never zero)
            STA SEEDL
            LDA #$AC
            STA SEEDH
            LDA #2
            STA NP
            LDA #1
            STA NC
            STA CURON
; ---- title screen: choose players, SPACE/RETURN to start ------------------
MENU
            JSR TITLE
MWAIT
            JSR WAITKEY
            CMP #$57                ; W: more players
            BNE MW_S
            LDA NP
            CMP #4
            BEQ MWAIT
            INC NP
            JSR SHOWNP
            JMP MWAIT
MW_S
            CMP #$53                ; S: fewer players
            BNE MW_A
            LDA NP
            CMP #2
            BEQ MWAIT
            DEC NP
            LDA NC
            CMP NP
            BCC MW_S1
            BEQ MW_S1
            LDA NP
            STA NC
MW_S1
            JSR SHOWNP
            JMP MWAIT
MW_A
            CMP #$41                ; A: fewer computers
            BNE MW_D
            LDA NC
            BEQ MWAIT
            DEC NC
            JSR SHOWNP
            JMP MWAIT
MW_D
            CMP #$44                ; D: more computers
            BNE MW_GO
            LDA NC
            CMP NP
            BEQ MWAIT
            INC NC
            JSR SHOWNP
            JMP MWAIT
MW_GO
            CMP #$20                ; SPACE or RETURN: start
            BEQ MW_START
            CMP #$0D
            BEQ MW_START
            JMP MWAIT
MW_START
            JSR HGRON               ; game screen
            JSR SETUP
            LDA #0
            STA QUITF
            JMP GAME

; ---- main game loop --------------------------------------------------------
GAME
            LDA QUITF
            BEQ GM_1
            JMP MENU                ; ESC: back to the title
GM_1
            LDA WIN
            BNE GAMEOVER
            JSR NEXTP
            JSR ISCPU
            BCC GM_HUM
            JSR AITURN
            JSR CHKESC
            JMP GAME
GM_HUM
            JSR TURN
            JMP GAME
GAMEOVER
            JSR WINSCREEN
            JSR WAITKEY
            JMP MENU

; one human turn: returns when a move or a pass has been made (or ESC)
TURN
            LDA #0
            STA TURNDN
            LDA #$FF
            STA SEL
            JSR CURHOME             ; cursor on your queen (a computer turn leaves it off)
            LDA #1
            STA CURON
            JSR DRAWALL
TLOOP
            JSR TWAIT               ; wait for a key, blinking the cursor
            CMP #$1B                ; ESC
            BNE TL_K
            LDA #1
            STA QUITF
            STA TURNDN
            RTS
TL_K
            CMP #$20
            BEQ TL_FIRE
            CMP #$0D
            BEQ TL_FIRE
            LDX #7
TL_D
            CMP KEYS,X
            BEQ TL_MOVE
            DEX
            BPL TL_D
            JMP TLOOP
TL_MOVE
            TXA                     ; direction 0..7 -> neighbour table
            ASL
            TAX
            LDA CNTAB,X
            STA ZT
            LDA CNTAB+1,X
            STA ZT+1
            LDY CUR
            LDA (ZT),Y
            CMP #$FF
            BEQ TL_NO
            LDX CUR
            STX OLDC
            STA CUR
            LDA OLDC
            STA VV
            JSR CELLDRAW
            LDA CUR
            STA VV
            JSR CELLDRAW
TL_NO
            JMP TLOOP
TL_FIRE
            JSR ACTION
            LDA TURNDN
            BEQ TLOOP
            RTS

; put the cursor on the current player's queen (start of every human turn)
CURHOME
            LDX #95
CH_LP
            LDA OWN,X
            CMP PLR
            BNE CH_N
            LDA TYP,X
            CMP #1
            BEQ CH_SET
CH_N
            DEX
            BPL CH_LP
            LDA CUR                 ; no queen found: keep a valid cursor
            CMP #96
            BCC CH_R
            LDX #0
CH_SET
            STX CUR
CH_R
            RTS

; wait for a key during a turn, blinking the cursor about 4 times a second
TWAIT
            LDA #0
            STA BLKL
            STA BLKH
TW_LP
            JSR RND
            LDA KBD
            BMI TW_KEY
            INC BLKL
            BNE TW_LP
            INC BLKH
            LDA BLKH
            CMP #12
            BCC TW_LP
            LDA #0
            STA BLKH
            LDA CURON               ; toggle the cursor
            EOR #1
            STA CURON
            LDA CUR
            STA VV
            JSR CELLDRAW
            JMP TW_LP
TW_KEY
            LDA CURON               ; key pressed: make sure the cursor is shown
            BNE TW_GET
            LDA #1
            STA CURON
            LDA CUR
            STA VV
            JSR CELLDRAW
TW_GET
            JMP WAITKEY

; cursor keys for directions 0..7 (E, NE, N, NW, W, SW, S, SE)
KEYS
            .byte $44,$45,$57,$51,$41,$5A,$53,$43   ; D E W Q A Z S C

; ---- keyboard ----------------------------------------------------------------
; wait for a key; A = key in upper case. Stirs the random numbers while waiting.
WAITKEY
            JSR RND
            LDA KBD
            BPL WAITKEY
            BIT KBDSTRB
            AND #$7F
            CMP #$61                ; lower case -> upper case
            BCC WK_R
            CMP #$7B
            BCS WK_R
            AND #$DF
WK_R
            RTS

; during computer turns: ESC sets QUITF (other keys are ignored)
CHKESC
            LDA KBD
            BPL CE_R
            BIT KBDSTRB
            AND #$7F
            CMP #$1B
            BNE CE_R
            LDA #1
            STA QUITF
CE_R
            RTS

; ---- random numbers: 16-bit Galois LFSR, A = new low byte --------------------
RND
            LSR SEEDH
            ROR SEEDL
            BCC RN_1
            LDA SEEDH
            EOR #$B4
            STA SEEDH
RN_1
            LDA SEEDL
            RTS

; ==========================================================================
;  GAME LOGIC AND COMPUTER PLAYER
;  (identical to the Atari version's queenbee_main.asm, except that EVAL
;   takes its random tie-break from RND instead of POKEY)
; ==========================================================================
; advance PLR to the next player still alive
NEXTP
            INC PLR
            LDA PLR
            CMP NP
            BEQ NP_CHK
            BCC NP_CHK
            LDA #1
            STA PLR
NP_CHK
            LDX PLR
            LDA ALIVE,X
            BEQ NEXTP
            RTS


; fire pressed at cursor
ACTION
            LDA SEL
            CMP #$FF
            BNE AC_HAS
            LDX CUR
            LDA OWN,X
            CMP PLR
            BNE AC_NOT
            LDA CUR
            STA SEL
            JMP AC_REDRAW
AC_NOT
            LDA OWN,X
            BNE AC_RET              ; enemy bee: nothing happens
            LDA #1                  ; empty point: pass
            STA TURNDN
AC_RET
            RTS
AC_REDRAW
            JSR DRAWALL
            RTS
AC_HAS
            LDA CUR
            CMP SEL
            BNE AC_CHK2
            LDA #$FF                ; same bee again: deselect
            STA SEL
            JMP AC_REDRAW
AC_CHK2
            LDX CUR
            LDA OWN,X
            CMP PLR
            BNE AC_TRY
            LDA CUR                 ; own bee: switch selection
            STA SEL
            JMP AC_REDRAW
AC_TRY
            LDA SEL
            STA SRCV
            LDA CUR
            STA DSTV
            JSR MOVE
            LDA OKF
            BEQ AC_BAD
            LDA #1
            STA TURNDN
            LDA #$FF
            STA SEL
            RTS
AC_BAD
            JSR BEEP
            RTS


; ---- setup -----------------------------------------------------------------
; clears board, places every player's 8 bees, cursor on player 1's queen
SETUP
            LDA #0
            LDX #95
SU_CLR
            STA OWN,X
            STA TYP,X
            DEX
            BPL SU_CLR
            LDA #0
            LDX #4
SU_CLR2
            STA ALIVE,X
            STA FIRST,X
            DEX
            BPL SU_CLR2
            LDX #1
SU_AL
            LDA #1
            STA ALIVE,X
            CPX NP
            BEQ SU_ALD
            INX
            JMP SU_AL
SU_ALD
            LDA #1
            STA LASTW
SU_PL
            LDA NP                  ; base = (NP-2)*32 + (LASTW-1)*8
            SEC
            SBC #2
            ASL
            ASL
            ASL
            ASL
            ASL
            STA TMP
            LDA LASTW
            SEC
            SBC #1
            ASL
            ASL
            ASL
            CLC
            ADC TMP
            STA TMP2
            LDA #0
            STA CNT
SU_K
            LDA CNT
            CLC
            ADC TMP2
            TAY
            LDA FORMC,Y
            TAX                     ; X = vertex
            LDY CNT
            LDA FORMT,Y
            STA TMP                 ; type
            LDA LASTW
            STA OWN,X
            LDA TMP
            STA TYP,X
            INC CNT
            LDA CNT
            CMP #8
            BNE SU_K
            INC LASTW
            LDA NP
            CMP LASTW
            BCS SU_PL
            LDA NP                  ; cursor on player 1's queen
            SEC
            SBC #2
            ASL
            ASL
            ASL
            ASL
            ASL
            TAY
            LDA FORMC,Y
            STA CUR
            LDA #0
            STA PLR
            STA WIN
            LDA #$FF
            STA SEL
            RTS

; ---- path search: S (SRCV) to T (DSTV) in STEPS steps ----------------------
; Rules: no immediate reversal; intermediate points must be empty.
; OKF = 1 when a path exists. Target occupancy is checked by MOVE.
PATHCHK
            LDA #0
            STA OKF
            LDA STEPS
            CMP #1
            BNE PC_2
            JMP P1
PC_2
            CMP #2
            BNE PC_3
            JMP P2
PC_3
            JMP P3

P1                                 ; one step: target is a neighbour of S
            LDX SRCV
            LDA NB0,X
            CMP DSTV
            BEQ P1_OK
            LDA NB1,X
            CMP DSTV
            BEQ P1_OK
            LDA NB2,X
            CMP DSTV
            BEQ P1_OK
            RTS
P1_OK
            LDA #1
            STA OKF
            RTS

P2                                 ; two steps: S -> a -> T
            LDX SRCV
            LDA NB0,X
            JSR T2
            LDX SRCV
            LDA NB1,X
            JSR T2
            LDX SRCV
            LDA NB2,X
            JSR T2
            RTS
T2                                 ; A = candidate a
            CMP #$FF
            BEQ T2R
            TAX
            LDA OWN,X
            BNE T2R                 ; a must be empty
            JSR ADJ                 ; T adjacent to a ?
            BCC T2R
            LDA #1
            STA OKF
T2R
            RTS

P3                                 ; three steps: S -> a -> b -> T
            LDX SRCV
            LDA NB0,X
            JSR T3A
            LDX SRCV
            LDA NB1,X
            JSR T3A
            LDX SRCV
            LDA NB2,X
            JSR T3A
            RTS
T3A                                ; A = candidate a
            CMP #$FF
            BEQ T3AR
            STA AV
            TAX
            LDA OWN,X
            BNE T3AR                ; a must be empty
            LDX AV
            LDA NB0,X
            JSR T3B
            LDX AV
            LDA NB1,X
            JSR T3B
            LDX AV
            LDA NB2,X
            JSR T3B
T3AR
            RTS
T3B                                ; A = candidate b
            CMP #$FF
            BEQ T3BR
            CMP SRCV                ; b must not be S (reversal)
            BEQ T3BR
            TAX
            LDA OWN,X
            BNE T3BR                ; b must be empty
            LDA DSTV
            CMP AV                  ; T must not be a (reversal)
            BEQ T3BR
            JSR ADJ                 ; T adjacent to b ?
            BCC T3BR
            LDA #1
            STA OKF
T3BR
            RTS

; in: X = vertex v. out: carry set if DSTV is a neighbour of v
ADJ
            LDA DSTV
            CMP NB0,X
            BEQ ADJ_Y
            CMP NB1,X
            BEQ ADJ_Y
            CMP NB2,X
            BEQ ADJ_Y
            CLC
            RTS
ADJ_Y
            SEC
            RTS

; ---- move: SRCV -> DSTV for player PLR; OKF = 1 on success -----------------
MOVE
            LDA #0
            STA OKF
            LDX DSTV
            LDA OWN,X
            BEQ MV_CHK
            LDX PLR                 ; capturing needs one earlier turn
            LDA FIRST,X
            BNE MV_CHK
            JMP MV_FAIL
MV_CHK
            LDX SRCV
            LDA TYP,X
            STA STEPS
            JSR PATHCHK
            LDA OKF
            BNE MV_GO
            JMP MV_FAIL
MV_GO
            LDA #0
            STA SVOX
            LDX DSTV
            LDA OWN,X
            BEQ MV_SND
            INC SVOX
MV_SND
            JSR BUZZ
            LDX DSTV
            LDA OWN,X
            BEQ MV_PLACE
            LDA TYP,X
            CMP #1
            BNE MV_PLACE
            LDA OWN,X               ; captured a queen: that player is out
            TAY
            LDA #0
            STA ALIVE,Y
MV_PLACE
            LDX SRCV
            LDA TYP,X
            STA TMP                 ; moving bee's type
            LDX DSTV
            LDA PLR
            STA OWN,X
            LDA TMP
            STA TYP,X
            LDX SRCV
            LDA #0
            STA OWN,X
            STA TYP,X
            LDX PLR
            LDA #1
            STA FIRST,X
            LDX DSTV                ; queen on a hive point wins
            LDA TYP,X
            CMP #1
            BNE MV_COUNT
            LDA HIVEF,X
            BEQ MV_COUNT
            LDA PLR
            STA WIN
MV_COUNT
            LDA #0
            STA TMP
            STA TMP2
            LDX #1
MV_CN
            LDA ALIVE,X
            BEQ MV_CN2
            INC TMP
            STX TMP2
MV_CN2
            INX
            CPX #5
            BNE MV_CN
            LDA TMP
            CMP #1
            BNE MV_OK
            LDA TMP2                ; last player standing wins
            STA WIN
MV_OK
            LDA #1
            STA OKF
            RTS
MV_FAIL
            LDA #0
            STA OKF
            RTS


; ==========================================================================
;  COMPUTER PLAYER
; ==========================================================================
; carry set if PLR is a computer (seats NP-NC+1 .. NP)
ISCPU
            LDA NP
            SEC
            SBC NC                  ; A = last human seat
            CMP PLR                 ; carry clear if A < PLR -> computer
            BCC IC_YES
            CLC
            RTS
IC_YES
            SEC
            RTS

; A = neighbour Y (0..2) of vertex X
GETNB
            CPY #0
            BNE GN_1
            LDA NB0,X
            RTS
GN_1
            CPY #1
            BNE GN_2
            LDA NB1,X
            RTS
GN_2
            LDA NB2,X
            RTS

CALLH
            JMP (HVEC)

; every endpoint of a RV-step walk from RS (no doubling back, no jumping bees)
; calls (HVEC) with A = endpoint. The handler may use any register.
REACH
            LDA #0
            STA RI
RC_I
            LDX RS
            LDY RI
            JSR GETNB
            CMP #$FF
            BEQ RC_INX
            STA RA
            LDX RV
            CPX #1
            BNE RC_A2
            JSR CALLH               ; one step: endpoint a
            JMP RC_INX
RC_A2
            TAX
            LDA OWN,X
            BNE RC_INX              ; a must be empty
            LDA #0
            STA RJ
RC_J
            LDX RA
            LDY RJ
            JSR GETNB
            CMP #$FF
            BEQ RC_JNX
            CMP RS
            BEQ RC_JNX              ; no doubling back
            STA RB
            LDX RV
            CPX #2
            BNE RC_B3
            JSR CALLH               ; two steps: endpoint b
            JMP RC_JNX
RC_B3
            TAX
            LDA OWN,X
            BNE RC_JNX              ; b must be empty
            LDA #0
            STA RK
RC_K
            LDX RB
            LDY RK
            JSR GETNB
            CMP #$FF
            BEQ RC_KNX
            CMP RA
            BEQ RC_KNX
            JSR CALLH               ; three steps: endpoint c
RC_KNX
            INC RK
            LDA RK
            CMP #3
            BNE RC_K
RC_JNX
            INC RJ
            LDA RJ
            CMP #3
            BNE RC_J
RC_INX
            INC RI
            LDA RI
            CMP #3
            BNE RC_I
            RTS

; handler: candidate move AISRC -> A
GENH
            TAX
            LDA OWN,X
            CMP PLR
            BEQ GH_RET              ; never onto own bee
            CMP #0
            BEQ GH_ADD
            LDY PLR
            LDA FIRST,Y
            BEQ GH_RET              ; no capture on first turn
GH_ADD
            LDY NMOV
            BMI GH_RET              ; list full (128)
            TXA
            STA MLDST,Y
            LDA AISRC
            STA MLSRC,Y
            INC NMOV
GH_RET
            RTS

; handler: enemy EOWN (type ETYP) can land on A
ATKH
            TAX
            LDA OWN,X
            CMP EOWN
            BEQ AH_RET
            LDA #1
            STA ATK,X
            LDA ETYP
            CMP #1
            BNE AH_RET
            LDA HIVEF,X
            BEQ AH_RET
            LDA #1
            STA HTHR
AH_RET
            RTS

; handler: the moved bee could take an enemy queen on A
THRH
            TAX
            LDA OWN,X
            BEQ TH_RET
            CMP PLR
            BEQ TH_RET
            LDA TYP,X
            CMP #1
            BNE TH_RET
            LDA #1
            STA QTHR
TH_RET
            RTS

; score helpers (16-bit, base $4000)
SADD
            CLC
            ADC SCL
            STA SCL
            BCC SA_R
            INC SCH
SA_R
            RTS
SSUB
            STA TMP3
            LDA SCL
            SEC
            SBC TMP3
            STA SCL
            BCS SS_R
            DEC SCH
SS_R
            RTS

; score move AISRC -> AIDST into SCH:SCL
EVAL
            LDA #$40
            STA SCH
            JSR RND
            AND #7                  ; small random tie-break
            STA SCL
            LDX AISRC
            LDA OWN,X
            STA SVO1
            LDA TYP,X
            STA SVT1
            STA MT
            LDX AIDST
            LDA OWN,X
            STA SVO2
            LDA TYP,X
            STA SVT2
            LDA MT                  ; queen into the hive: winning move
            CMP #1
            BNE EV_CAP
            LDA HIVEF,X
            BEQ EV_CAP
            LDA #$7F
            STA SCH
            LDA #$FF
            STA SCL
            RTS
EV_CAP
            LDA #0
            STA VICT
            LDA SVO2
            BEQ EV_PROG
            LDA SVT2
            CMP #1
            BNE EV_C2
            LDA SVO2
            STA VICT
            LDA #120                ; captures a queen
            JSR SADD
            JMP EV_PROG
EV_C2
            CMP #2
            BNE EV_C3
            LDA #10                 ; captures a worker
            JSR SADD
            JMP EV_PROG
EV_C3
            LDA #14                 ; captures a warrior
            JSR SADD
EV_PROG
            LDX AISRC               ; progress toward the hive
            LDA DIST,X
            LDX AIDST
            CMP DIST,X
            BEQ EV_APPLY
            BCC EV_AWAY
            LDA MT
            CMP #1
            BNE EV_P1
            LDA #12                 ; queen closer
            JSR SADD
            JMP EV_APPLY
EV_P1
            LDA #2
            JSR SADD
            JMP EV_APPLY
EV_AWAY
            LDA MT
            CMP #1
            BNE EV_P2
            LDA #12                 ; queen further away
            JSR SSUB
            JMP EV_APPLY
EV_P2
            LDA #2
            JSR SSUB
EV_APPLY
            LDX AIDST               ; try the move on the board
            LDA PLR
            STA OWN,X
            LDA MT
            STA TYP,X
            LDX AISRC
            LDA #0
            STA OWN,X
            STA TYP,X
            LDX VICT
            BEQ EV_SCAN
            STA ALIVE,X             ; captured queen: that player stops moving
EV_SCAN
            LDA #0                  ; where can the enemies land next turn?
            STA HTHR
            LDX #95
EV_CLR
            STA ATK,X
            DEX
            BPL EV_CLR
            LDA #<ATKH
            STA HVEC
            LDA #>ATKH
            STA HVEC+1
            LDA #0
            STA EVV
EV_EN
            LDX EVV
            LDA OWN,X
            BEQ EV_ENX
            CMP PLR
            BEQ EV_ENX
            TAY
            LDA ALIVE,Y
            BEQ EV_ENX              ; eliminated players' bees are frozen
            STY EOWN
            LDA TYP,X
            STA ETYP
            STA RV
            STX RS
            JSR REACH
EV_ENX
            INC EVV
            LDA EVV
            CMP #96
            BNE EV_EN
            LDX #95                 ; own queen in danger?
EV_Q
            LDA OWN,X
            CMP PLR
            BNE EV_QN
            LDA TYP,X
            CMP #1
            BNE EV_QN
            LDA ATK,X
            BEQ EV_QN
            LDA #150
            JSR SSUB
EV_QN
            DEX
            BPL EV_Q
            LDA MT                  ; moved bee in danger?
            CMP #1
            BEQ EV_HT
            LDX AIDST
            LDA ATK,X
            BEQ EV_HT
            LDA MT
            ASL
            ASL
            CLC
            ADC MT                  ; 5 x value
            JSR SSUB
EV_HT
            LDA HTHR
            BEQ EV_TH
            LDA #90                 ; an enemy queen could reach the hive
            JSR SSUB
EV_TH
            LDA #0                  ; does the moved bee threaten an enemy queen?
            STA QTHR
            LDA #<THRH
            STA HVEC
            LDA #>THRH
            STA HVEC+1
            LDA AIDST
            STA RS
            LDA MT
            STA RV
            JSR REACH
            LDA QTHR
            BEQ EV_UNDO
            LDA #20
            JSR SADD
EV_UNDO
            LDX AISRC
            LDA SVO1
            STA OWN,X
            LDA SVT1
            STA TYP,X
            LDX AIDST
            LDA SVO2
            STA OWN,X
            LDA SVT2
            STA TYP,X
            LDX VICT
            BEQ EV_RET
            LDA #1
            STA ALIVE,X
EV_RET
            RTS

; choose a move for PLR: BESTS/BESTD, carry clear if there is none
AICHOOSE
            LDA #0
            STA NMOV
            LDA #<GENH
            STA HVEC
            LDA #>GENH
            STA HVEC+1
            LDA #0
            STA AISRC
AC_GEN
            LDX AISRC
            LDA OWN,X
            CMP PLR
            BNE AC_GNX
            LDA TYP,X
            STA RV
            STX RS
            JSR REACH
AC_GNX
            INC AISRC
            LDA AISRC
            CMP #96
            BNE AC_GEN
            LDA NMOV
            BNE AC_HAVE
            CLC
            RTS
AC_HAVE
            LDA #0
            STA BSL
            STA BSH
            STA MI
AC_EV
            LDX MI
            LDA MLSRC,X
            STA AISRC
            LDA MLDST,X
            STA AIDST
            JSR EVAL
            LDA SCH                 ; better than the best so far?
            CMP BSH
            BCC AC_EVN
            BNE AC_TAKE
            LDA SCL
            CMP BSL
            BCC AC_EVN
            BEQ AC_EVN
AC_TAKE
            LDA SCL
            STA BSL
            LDA SCH
            STA BSH
            LDA AISRC
            STA BESTS
            LDA AIDST
            STA BESTD
AC_EVN
            INC MI
            LDA MI
            CMP NMOV
            BNE AC_EV
            SEC
            RTS

; computer turn: think, show the bee, then move it
AITURN
            LDA #$FF
            STA SEL
            STA CUR
            JSR DRAWALL
            JSR AICHOOSE
            BCS AT_MOVE
            LDA #30                 ; no legal move: pass
            JMP WAITJ
AT_MOVE
            LDA BESTS
            STA SEL
            STA CUR
            JSR DRAWALL
            LDA #30
            JSR WAITJ
            LDA BESTD
            STA CUR
            JSR DRAWALL
            LDA #25
            JSR WAITJ
            LDA BESTS
            STA SRCV
            LDA BESTD
            STA DSTV
            JSR MOVE
            LDA #$FF
            STA SEL
            STA CUR
            JMP DRAWALL


; redraw one vertex cell: board, bee, selection bars, cursor corners
CELLDRAW
            JSR RESTORE
            LDX VV
            LDA OWN,X
            BEQ CD_SEL
            STA TMP
            ASL
            CLC
            ADC TMP                 ; owner*3
            CLC
            ADC TYP,X
            SEC
            SBC #4                  ; (owner-1)*3 + type-1
            STA IDX
            JSR PUTV
CD_SEL
            LDA SEL
            CMP VV
            BNE CD_CUR
            LDA #13
            STA IDX
            JSR PUTV
CD_CUR
            LDA CUR
            CMP VV
            BNE CD_RET
            LDA CURON               ; blink phase: cursor hidden
            BEQ CD_RET
            LDA #12
            STA IDX
            JSR PUTV
CD_RET
            RTS

; redraw all 96 vertex cells, then the turn indicator (queen of PLR)
DRAWALL
            LDA #0
            STA VV
DA_LOOP
            JSR CELLDRAW
            INC VV
            LDA VV
            CMP #96
            BNE DA_LOOP
            LDA PLR
            BEQ DA_RET
            JSR QIDX
            LDA #96
            STA VV
            JMP PUTV
DA_RET
            RTS

; IDX = queen glyph of player A (1..4)
QIDX
            STA TMP
            ASL
            CLC
            ADC TMP
            SEC
            SBC #3
            STA IDX
            RTS


; ==========================================================================
;  SOUND (speaker)
; ==========================================================================
; square wave: TP = half-period loop count (9 cycles each), TNH:TNL half cycles
TONE
            LDA TNL
            ORA TNH
            BEQ TN_R
TN_LP
            LDA SPKR                ; click
            LDY TP
TN_D
            DEY
            NOP
            NOP
            BNE TN_D
            LDA TNL
            BNE TN_1
            DEC TNH
TN_1
            DEC TNL
            LDA TNL
            ORA TNH
            BNE TN_LP
TN_R
            RTS

; buzz step X: P, N low, N high from BZP/BZNL/BZNH
TONEX
            LDA BZP,X
            STA TP
            LDA BZNL,X
            STA TNL
            LDA BZNH,X
            STA TNH
            JMP TONE

BEEP
            LDA BEEPT
            STA TP
            LDA BEEPT+1
            STA TNL
            LDA BEEPT+2
            STA TNH
            JMP TONE

; bee buzz when a bee moves: 12 short warbling steps (lower for a capture)
BUZZ
            LDA #0
            STA SNDI
BZ_LP
            LDA SNDI
            LDX SVOX
            BEQ BZ_F
            CLC
            ADC #12                 ; capture: the lower table
BZ_F
            TAX
            JSR TONEX
            INC SNDI
            LDA SNDI
            CMP #12
            BNE BZ_LP
            RTS

; winning fanfare: TUNE = (P, N low, N high) per note, 0 = end
FANFARE
            LDA #0
            STA SNDI
FF_LP
            LDX SNDI
            LDA TUNE,X
            BEQ FF_END
            STA TP
            LDA TUNE+1,X
            STA TNL
            LDA TUNE+2,X
            STA TNH
            JSR TONE
            LDA #2                  ; short gap between notes
            JSR WAITJ
            LDA SNDI
            CLC
            ADC #3
            STA SNDI
            JMP FF_LP
FF_END
            RTS

; wait A sixtieths of a second (about 17,000 cycles each)
WAITJ
            TAX
            BEQ WJ_R
WJ_F
            LDY #13
WJ_O
            TXA
            PHA
            LDX #0
WJ_I
            DEX
            BNE WJ_I
            PLA
            TAX
            DEY
            BNE WJ_O
            DEX
            BNE WJ_F
WJ_R
            RTS

; ==========================================================================
;  DRAWING (hi-res page 1, rows through YLO/YHI)
; ==========================================================================
; switch to the game screen: copy the board, then show hi-res page 1
HGRON
            JSR COPYBM
            LDA TXTCLR
            LDA MIXCLR
            LDA LOWSCR
            LDA HIRES
            RTS

; copy the 40x192 board image to the screen
COPYBM
            LDA #<BMAP
            STA ZS
            LDA #>BMAP
            STA ZS+1
            LDX #0
CB_ROW
            LDA YLO,X
            STA ZD
            LDA YHI,X
            STA ZD+1
            LDY #39
CB_B
            LDA (ZS),Y
            STA (ZD),Y
            DEY
            BPL CB_B
            LDA ZS
            CLC
            ADC #40
            STA ZS
            BCC CB_1
            INC ZS+1
CB_1
            INX
            CPX #192
            BNE CB_ROW
            RTS

; draw glyph IDX at vertex VV (96: turn indicator, 97: hive centre)
PUTV
            LDX VV
            LDA VX,X
            STA CX
            LDA VY,X
            STA CY
; draw glyph IDX with its top-left byte at column CX, line CY
DRAWAT
            LDA IDX
            ASL
            TAX
            LDA PIECEPTR,X
            STA ZS
            LDA PIECEPTR+1,X
            STA ZS+1
; 10 lines; glyph lines are d0,d1,keep0,keep1: screen = screen AND keep OR data
OVERLAY
            LDA #10
            STA CNT
            LDX CY
OVR_ROW
            LDA YLO,X
            CLC
            ADC CX
            STA ZD
            LDA YHI,X
            ADC #0
            STA ZD+1
            LDY #0
            LDA (ZD),Y
            LDY #2
            AND (ZS),Y
            LDY #0
            ORA (ZS),Y
            STA (ZD),Y
            LDY #1
            LDA (ZD),Y
            LDY #3
            AND (ZS),Y
            LDY #1
            ORA (ZS),Y
            STA (ZD),Y
            LDA ZS
            CLC
            ADC #4
            STA ZS
            BCC OVR_1
            INC ZS+1
OVR_1
            INX
            DEC CNT
            BNE OVR_ROW
            RTS

; restore the 2x10 byte cell of vertex VV from the board image
RESTORE
            LDX VV
            LDA #<BMAP
            CLC
            ADC VOFFL,X
            STA ZS
            LDA #>BMAP
            ADC VOFFH,X
            STA ZS+1
            LDA VY,X
            STA TMP
            LDA VX,X
            STA TMP2
            LDA #10
            STA CNT
RS_ROW
            LDX TMP
            LDA YLO,X
            CLC
            ADC TMP2
            STA ZD
            LDA YHI,X
            ADC #0
            STA ZD+1
            LDY #0
            LDA (ZS),Y
            STA (ZD),Y
            INY
            LDA (ZS),Y
            STA (ZD),Y
            LDA ZS
            CLC
            ADC #40
            STA ZS
            BCC RS_1
            INC ZS+1
RS_1
            INC TMP
            DEC CNT
            BNE RS_ROW
            RTS

; winner: final board, winner's queen on the hive and down both margins
WINSCREEN
            LDA #$FF
            STA CUR
            STA SEL
            LDA WIN
            STA PLR
            JSR DRAWALL
            LDA WIN
            CLC
            ADC #13                 ; glyphs 14-17: queens for the odd hive column
            STA IDX
            LDA #97
            STA VV
            JSR PUTV
            LDA WIN
            JSR QIDX
            LDA #5
            STA TMP3                ; first line
            LDA #15
            STA CNT2
WS_LOOP
            LDA #0                  ; left margin
            STA CX
            LDA TMP3
            STA CY
            JSR DRAWAT
            LDA #38                 ; right margin
            STA CX
            LDA TMP3
            STA CY
            JSR DRAWAT
            LDA TMP3
            CLC
            ADC #12
            STA TMP3
            DEC CNT2
            BNE WS_LOOP
            JMP FANFARE

; ==========================================================================
;  TITLE SCREEN (40-column text page 1)
; ==========================================================================
TITLE
            LDA TXTSET
            LDA LOWSCR
            LDA #0                  ; clear $0400-$07FF to spaces
            STA ZD
            LDA #$04
            STA ZD+1
            LDX #4
            LDA #$A0
            LDY #0
TC_LP
            STA (ZD),Y
            INY
            BNE TC_LP
            INC ZD+1
            DEX
            BNE TC_LP
            LDA #<TTEXT
            STA ZS
            LDA #>TTEXT
            STA ZS+1
; text records: row, column, ASCII..., 0 ; the list ends with $FF
TT_REC
            LDY #0
            LDA (ZS),Y
            CMP #$FF
            BEQ TT_DONE
            TAX
            INY
            LDA TXTL,X
            CLC
            ADC (ZS),Y
            STA ZD
            LDA TXTH,X
            ADC #0
            STA ZD+1
            LDA ZS                  ; ZS -> first character
            CLC
            ADC #2
            STA ZS
            BCC TT_2
            INC ZS+1
TT_2
            LDY #0
TT_CH
            LDA (ZS),Y
            BEQ TT_END
            ORA #$80                ; normal (not inverse) character
            STA (ZD),Y
            INY
            BNE TT_CH
TT_END
            INY                     ; skip the 0
            TYA
            CLC
            ADC ZS
            STA ZS
            BCC TT_REC
            INC ZS+1
            JMP TT_REC
TT_DONE
            JMP SHOWNP

; show NP and NC as inverse digits at column 29 of rows 7 and 8
SHOWNP
            LDX #7
            LDA TXTL,X
            STA ZD
            LDA TXTH,X
            STA ZD+1
            LDA NP
            ORA #$30                ; inverse digit
            LDY #29
            STA (ZD),Y
            LDX #8
            LDA TXTL,X
            STA ZD
            LDA TXTH,X
            STA ZD+1
            LDA NC
            ORA #$30
            STA (ZD),Y
            RTS

TTEXT
            .byte 2,11
            .byte 'Q U E E N    B E E',0
            .byte 4,2
            .byte 'THE 1974 BOARD GAME BY KEITH BUDDEN',0
            .byte 7,8
            .byte 'NUMBER OF PLAYERS:',0
            .byte 8,8
            .byte 'COMPUTER PLAYERS:',0
            .byte 10,1
            .byte 'W/S: PLAYERS    A/D: COMPUTER PLAYERS',0
            .byte 11,2
            .byte 'SPACE TO START (COMPUTERS PLAY LAST)',0
            .byte 13,2
            .byte 'GET YOUR QUEEN INTO THE HIVE TO WIN.',0
            .byte 15,2
            .byte 'QUEEN   WHITE CROWN      MOVES 1',0
            .byte 16,2
            .byte 'WORKER  SMALL BEE        MOVES 2',0
            .byte 17,2
            .byte 'WARRIOR STRIPED, STINGER MOVES 3',0
            .byte 19,3
            .byte 'MOVE ALONG THE LINES, EXACT COUNT.',0
            .byte 20,3
            .byte 'NO JUMPING BEES, NO DOUBLING BACK.',0
            .byte 21,3
            .byte 'LAND ON AN ENEMY BEE TO CAPTURE IT',0
            .byte 22,2
            .byte '(NOT ON YOUR FIRST TURN). ESC QUITS.',0
            .byte 23,2
            .byte 'WASD MOVE, SPACE SELECT/MOVE OR PASS',0
            .byte $FF

; ---- board tables, glyphs, sound tables, board image (generated) ----------
            icl 'aqbdata.asm'
