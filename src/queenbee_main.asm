; ==========================================================================
;  QUEEN BEE  -  Atari 8-bit (stock 48K), 6502 assembly
;  Hot-seat game for 2, 3 or 4 players. Joystick in port 1.
;
;  Controls
;    Stick       move cursor along the board lines
;    Fire        on your own bee: select it (fire again on it to deselect)
;                with a bee selected: fire on the target point to move
;                fire on an EMPTY point with nothing selected: pass
;    Menu        stick up/down = number of players, fire = start
;
;  Display: GRAPHICS 8 screen switched to GTIA mode 10 (80x192, 9 colours).
;  Needs the GTIA chip (all XL/XE machines and nearly all 800/400s).
;  Bees: player colour; dark stripes = steps (queen 1 + gold head,
;  worker 2, warrior 3). White corners = cursor, white bars = selected.
;  Assemble with MADS:  mads queenbee.asm -o:QUEENBEE.XEX
; ==========================================================================

; ---- OS locations ----------------------------------------------------------
SAVMSC  = $58          ; screen memory pointer (set by OS after GRAPHICS 8)
STICK0  = $0278        ; joystick 1 direction (15 = centre)
STRIG0  = $0284        ; joystick 1 trigger (0 = pressed)
CIOV    = $E456        ; CIO vector
ICCOM   = $0342        ; IOCB command      (IOCB 0 base; index with X = IOCB*16)
ICBAL   = $0344        ; IOCB buffer address low
ICBAH   = $0345        ; IOCB buffer address high
ICAX1   = $034A        ; IOCB aux1
ICAX2   = $034B        ; IOCB aux2
AUDC1   = $D201        ; POKEY channel 1 control
GPRIOR  = $026F        ; shadow of PRIOR (GTIA mode bits)
PCOLR0  = $02C0        ; colour shadows $2C0-$2C8 (mode 10 pixel values 0-8)
ATRACT  = $4D          ; attract-mode timer
CRSINH  = $02F0        ; 1 = hide text cursor
RTCLOK  = $14          ; jiffy counter (low byte)
OLDCHR  = $5D          ; character under the text cursor
OLDADR  = $5E          ; 2 bytes: address of the text cursor
AUDF1   = $D200        ; POKEY channel 1 frequency
AUDCTL  = $D208        ; POKEY audio control
RANDOM  = $D20A        ; POKEY random number

; ---- AI variables (page zero $80-$9F; BASIC is not running) ----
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
SNDI    = $BD          ; sound step
SVOX    = $BE          ; 1 = last move was a capture

ATK     = $3D00        ; 96 bytes: 1 = an enemy can land here next turn
MLSRC   = $3E00        ; candidate moves (max 128)
MLDST   = $3E80

; ---- zero page -------------------------------------------------------------
SCR     = $A0          ; 2 bytes: screen base address
ZS      = $A2          ; 2 bytes: source pointer (glyph / bitmap)
ZD      = $A4          ; 2 bytes: destination pointer (screen)
ZT      = $A6          ; 2 bytes: table pointer (cursor neighbour tables)
SRCV    = $A8          ; source vertex of a move
DSTV    = $A9          ; destination vertex of a move
STEPS   = $AA          ; number of steps of the moving bee
OKF     = $AB          ; result flag: 1 = legal
AV      = $AC          ; path search: intermediate vertex 'a'
VV      = $AD          ; overlay: vertex (96 = indicator, 97 = winner)
IDX     = $AE          ; overlay: piece index
OLDC    = $AF          ; previous cursor vertex
PLR     = $B0          ; current player 1..4
NP      = $B1          ; number of players 2..4
CUR     = $B2          ; cursor vertex
SEL     = $B3          ; selected vertex, $FF = none
WIN     = $B4          ; winner 1..4, 0 = none yet
TURNDN  = $B5          ; 1 = turn finished
CNT     = $B6          ; loop counter
LASTW   = $B7          ; setup: player being placed
CNT2    = $BC          ; outer loop counter
TMP     = $B8
TMP2    = $B9
OFFL    = $BA          ; screen offset for DRAWAT
OFFH    = $BB

; ---- RAM arrays (page 6) ---------------------------------------------------
OWN     = $0600        ; owner per vertex: 0 empty, 1..4 player
TYP     = $0660        ; type per vertex: 1 queen, 2 worker, 3 warrior
ALIVE   = $06C0        ; per player: 1 = queen still on board
FIRST   = $06C8        ; per player: 1 = has already made a turn

; ==========================================================================
            ORG $2000
START
            LDA #2
            STA NP
            LDA #1
            STA NC
; ---- title screen (GRAPHICS 0): choose players, fire to start -------------
MENU
            JSR TITLE
MWAIT
            LDA STICK0
            CMP #14                 ; up
            BNE MW_DN
            LDA NP
            CMP #4
            BEQ MW_REL
            INC NP
            JSR SHOWNP
MW_REL
            JSR WAITSTICK
            JMP MW_LOOP
MW_DN
            CMP #13                 ; down
            BNE MW_LT
            LDA NP
            CMP #2
            BEQ MW_REL
            DEC NP
            LDA NC
            CMP NP
            BCC MW_DN1
            BEQ MW_DN1
            LDA NP
            STA NC
MW_DN1
            JSR SHOWNP
            JMP MW_REL
MW_LT
            CMP #11                 ; left: fewer computers
            BNE MW_RT
            LDA NC
            BEQ MW_REL
            DEC NC
            JSR SHOWNP
            JMP MW_REL
MW_RT
            CMP #7                  ; right: more computers
            BNE MW_FIRE
            LDA NC
            CMP NP
            BEQ MW_REL
            INC NC
            JSR SHOWNP
            JMP MW_REL
MW_FIRE
            LDA STRIG0
            BNE MW_LOOP
            JSR WAITFIRE
            JSR OPENGR8             ; game screen
            JSR COPYBM
            JSR SETUP
            JMP GAME
MW_LOOP
            JSR DELAY
            JMP MWAIT

; ---- main game loop --------------------------------------------------------
GAME
            LDA WIN
            BNE GAMEOVER
            JSR NEXTP
            JSR ISCPU
            BCC GM_HUM
            JSR AITURN
            JMP GAME
GM_HUM
            JSR TURN
            JMP GAME
GAMEOVER
            JSR WINSCREEN
            JSR WAITFIRE
GO_WAIT
            LDA STRIG0
            BNE GO_WAIT
            JSR WAITFIRE
            JMP MENU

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

; one player's turn: returns when a move or a pass has been made
TURN
            LDA #0
            STA TURNDN
            LDA #$FF
            STA SEL
            JSR CURHOME             ; cursor on your queen (a computer turn leaves it off)
            JSR DRAWALL
TLOOP
            JSR DELAY
            LDA STICK0
            CMP #15
            BEQ TL_TRIG
            TAX
            LDA DIRMAP,X
            BMI TL_TRIG
            ASL
            TAX
            LDA CNTAB,X
            STA ZT
            LDA CNTAB+1,X
            STA ZT+1
            LDY CUR
            LDA (ZT),Y
            CMP #$FF
            BEQ TL_WAIT
            LDX CUR
            STX OLDC
            STA CUR
            LDA OLDC
            STA VV
            JSR CELLDRAW
            LDA CUR
            STA VV
            JSR CELLDRAW
TL_WAIT
            JSR DELAY
            LDA STICK0
            CMP #15
            BNE TL_WAIT
            JMP TLOOP
TL_TRIG
            LDA STRIG0
            BNE TLOOP
            JSR WAITFIRE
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

BEEP
            LDA #0
            STA AUDCTL
            LDA #120
            STA AUDF1
            LDA #$A8
            STA AUDC1
            LDA #6
            JSR WAITJ
            LDA #0
            STA AUDC1
            RTS

; bee buzz when a bee moves: a short warbling rising tone
; (lower and longer when it captures: SVOX = 1)
BUZZ
            LDA #0
            STA AUDCTL
            STA SNDI
BZ_LP
            LDA SNDI
            AND #1
            ASL
            ASL
            ASL                     ; 0 or 8: warble
            CLC
            ADC #50
            SEC
            SBC SNDI                ; slowly rising
            LDX SVOX
            BEQ BZ_F
            CLC
            ADC #60                 ; capture: lower
BZ_F
            STA AUDF1
            LDA #$A6
            STA AUDC1
            LDA #1
            JSR WAITJ
            INC SNDI
            LDA SNDI
            CMP #12
            BNE BZ_LP
            LDA #0
            STA AUDC1
            RTS

; winning fanfare: notes from TUNE (frequency, length in jiffies; 0 = end)
FANFARE
            LDA #0
            STA AUDCTL
            STA SNDI
FF_LP
            LDX SNDI
            LDA TUNE,X
            BEQ FF_END
            STA AUDF1
            LDA #$AA
            STA AUDC1
            LDA TUNE+1,X
            JSR WAITJ
            LDA #0                  ; short gap between notes
            STA AUDC1
            LDA #2
            JSR WAITJ
            INC SNDI
            INC SNDI
            JMP FF_LP
FF_END
            RTS

; C5 E5 G5 C6 . G5 C6 (pure tone, 64 kHz clock)
TUNE
            .byte 60,8, 47,8, 40,8, 29,16, 40,6, 29,28, 0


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
            LDA RANDOM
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

; wait A jiffies (1/60 s)
WAITJ
            CLC
            ADC RTCLOK
            STA TMP3
WJ_LP
            LDA #0
            STA ATRACT
            LDA RTCLOK
            CMP TMP3
            BNE WJ_LP
            RTS

; ---- drawing ---------------------------------------------------------------
; copy the 7680-byte board bitmap to the screen (30 pages)
COPYBM
            LDA #<BMAP
            STA ZS
            LDA #>BMAP
            STA ZS+1
            LDA SCR
            STA ZD
            LDA SCR+1
            STA ZD+1
            LDX #30
CB_PAGE
            LDY #0
CB_BYTE
            LDA (ZS),Y
            STA (ZD),Y
            INY
            BNE CB_BYTE
            INC ZS+1
            INC ZD+1
            DEX
            BNE CB_PAGE
            RTS

; draw glyph IDX at vertex VV (VV = 96: turn indicator, 97: hive centre)
PUTV
            LDX VV
            LDA VOFFL,X
            STA OFFL
            LDA VOFFH,X
            STA OFFH
; draw glyph IDX at screen offset OFFL/OFFH
DRAWAT
            LDA SCR
            CLC
            ADC OFFL
            STA ZD
            LDA SCR+1
            ADC OFFH
            STA ZD+1
            LDA IDX
            ASL
            TAX
            LDA PIECEPTR,X
            STA ZS
            LDA PIECEPTR+1,X
            STA ZS+1
; 10 rows; glyph rows are d0,d1,keep0,keep1: screen = screen AND keep OR data
OVERLAY
            LDA #10                 ; cell height
            STA CNT
OVR_ROW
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
            BCC OVR_S1
            INC ZS+1
OVR_S1
            LDA ZD
            CLC
            ADC #40
            STA ZD
            BCC OVR_D1
            INC ZD+1
OVR_D1
            DEC CNT
            BNE OVR_ROW
            RTS

; restore the 2x8 byte cell of vertex VV from the board bitmap
RESTORE
            LDX VV
            LDA SCR
            CLC
            ADC VOFFL,X
            STA ZD
            LDA SCR+1
            ADC VOFFH,X
            STA ZD+1
            LDA #<BMAP
            CLC
            ADC VOFFL,X
            STA ZS
            LDA #>BMAP
            ADC VOFFH,X
            STA ZS+1
            LDX #10                 ; cell height
RS_ROW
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
            LDA ZD
            CLC
            ADC #40
            STA ZD
            BCC RS_2
            INC ZD+1
RS_2
            DEX
            BNE RS_ROW
            RTS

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

; winner: final board, winner's queen on the hive and down both margins
WINSCREEN
            LDA #$FF
            STA CUR
            STA SEL
            LDA WIN
            STA PLR
            JSR DRAWALL
            LDA WIN
            JSR QIDX
            LDA #97
            STA VV
            JSR PUTV
            LDA #<201               ; row 5, byte 1
            STA OFFL
            LDA #>201
            STA OFFH
            LDA #15
            STA CNT2
WS_LOOP
            JSR DRAWAT              ; left margin
            LDA OFFL
            CLC
            ADC #37
            STA OFFL
            BCC WS_1
            INC OFFH
WS_1
            JSR DRAWAT              ; right margin (byte 38)
            LDA OFFL
            CLC
            ADC #<443               ; 480 - 37: next row of 12 scanlines
            STA OFFL
            LDA OFFH
            ADC #>443
            STA OFFH
            DEC CNT2
            BNE WS_LOOP
            JMP FANFARE

; ---- joystick and timing helpers ------------------------------------------
WAITFIRE                           ; wait until the trigger is released
            LDA STRIG0
            BEQ WAITFIRE
            RTS

WAITSTICK                          ; wait until the stick is centred
            LDA STICK0
            CMP #15
            BNE WAITSTICK
            RTS

DELAY
            LDA #0
            STA ATRACT              ; joystick play does not stop attract mode
            LDY #8
DL_O
            LDX #0
DL_I
            DEX
            BNE DL_I
            DEY
            BNE DL_O
            RTS

; ---- CIO: GRAPHICS 8+16 on IOCB 6, then GTIA mode 10 and colours ---------
OPENGR8
            LDX #$60
            LDA #12                 ; CLOSE #6 (in case it is open)
            STA ICCOM,X
            JSR CIOV
            LDX #$60
            LDA #3                  ; OPEN #6,12,8,"S:"
            STA ICCOM,X
            LDA #<SNAME
            STA ICBAL,X
            LDA #>SNAME
            STA ICBAH,X
            LDA #12                 ; AUX1: read+write, bit 4 clear = no text window
            STA ICAX1,X
            LDA #8                  ; AUX2: graphics mode 8
            STA ICAX2,X
            JSR CIOV
            LDA SAVMSC
            STA SCR
            LDA SAVMSC+1
            STA SCR+1
            LDA #$80                ; PRIOR bits 7-6 = 10: GTIA mode 10
            STA GPRIOR
            LDX #8
OG_COL
            LDA COLTAB,X
            STA PCOLR0,X
            DEX
            BPL OG_COL
            RTS

; colours for pixel values 0-8 (hue*16 + luminance) - change to taste
COLTAB
            .byte $36               ; 0 surround, border, honey rings (orange)
            .byte $46               ; 1 player 1 (red)
            .byte $88               ; 2 player 2 (blue)
            .byte $C8               ; 3 player 3 (green)
            .byte $00               ; 4 lines and stripes (black)
            .byte $1E               ; 5 hive and crowns (yellow)
            .byte $0E               ; 6 cursor / selection (white)
            .byte $68               ; 7 player 4 (purple)
            .byte $2A               ; 8 hex fill (tan)

; ---- title screen ----------------------------------------------------------
TITLE
            LDA #1
            STA CRSINH              ; no text cursor
            LDX #$60
            LDA #12                 ; CLOSE #6
            STA ICCOM,X
            JSR CIOV
            LDX #$60
            LDA #3                  ; OPEN #6,12,0,"S:"  (GRAPHICS 0)
            STA ICCOM,X
            LDA #<SNAME
            STA ICBAL,X
            LDA #>SNAME
            STA ICBAH,X
            LDA #12
            STA ICAX1,X
            LDA #0
            STA ICAX2,X
            JSR CIOV
            LDA #1
            STA CRSINH              ; the open resets it: hide the cursor again
            LDY #39                 ; blank the whole top row: the cursor sits at
            LDA #0                  ; the left margin (column 2), row 0 is unused
TL_BLK
            STA (SAVMSC),Y
            DEY
            BPL TL_BLK
            LDA #0
            STA GPRIOR              ; normal (non-GTIA) display
            LDA #$36
            STA PCOLR0+8            ; border orange
            LDA #$F2
            STA PCOLR0+6            ; background dark brown
            LDA #$1E
            STA PCOLR0+5            ; text bright (yellow tint)
            LDA SAVMSC
            STA SCR
            LDA SAVMSC+1
            STA SCR+1
            LDA #<TTEXT
            STA ZS
            LDA #>TTEXT
            STA ZS+1
; text records: row, column, ATASCII..., $9B ; list ends with $FF
TT_REC
            LDY #0
            LDA (ZS),Y
            CMP #$FF
            BEQ TT_DONE
            JSR ROWADR              ; ZD = SCR + row*40
            LDY #1
            LDA (ZS),Y
            CLC
            ADC ZD
            STA ZD
            BCC TT_1
            INC ZD+1
TT_1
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
            CMP #$9B
            BEQ TT_END
            JSR TOINT
            STA (ZD),Y
            INY
            BNE TT_CH
TT_END
            INY                     ; skip EOL
            TYA
            CLC
            ADC ZS
            STA ZS
            BCC TT_REC
            INC ZS+1
            JMP TT_REC
TT_DONE
            JMP SHOWNP

; ZD = SCR + A*40 (A = text row 0..23)
ROWADR
            STA TMP
            LDA SCR
            STA ZD
            LDA SCR+1
            STA ZD+1
            LDX TMP
            BEQ RA_RET
RA_LP
            LDA ZD
            CLC
            ADC #40
            STA ZD
            BCC RA_1
            INC ZD+1
RA_1
            DEX
            BNE RA_LP
RA_RET
            RTS

; ATASCII -> screen code
TOINT
            CMP #32
            BCS TI_1
            ADC #64
            RTS
TI_1
            CMP #96
            BCS TI_2
            SEC
            SBC #32
TI_2
            RTS

; show NP as an inverse digit at row 7, column 29
SHOWNP
            LDA #7
            JSR ROWADR
            LDA NP
            CLC
            ADC #$10+$80            ; screen code of digit, inverse
            LDY #29
            STA (ZD),Y
            LDA #8
            JSR ROWADR
            LDA NC
            CLC
            ADC #$10+$80
            LDY #29
            STA (ZD),Y
            RTS

TTEXT
            .byte 2,11
            .byte 'Q U E E N    B E E',$9B
            .byte 4,4
            .byte 'THE 1974 BOARD GAME BY KEITH BUDDEN',$9B
            .byte 7,8
            .byte 'NUMBER OF PLAYERS:',$9B
            .byte 8,8
            .byte 'COMPUTER PLAYERS:',$9B
            .byte 9,1
            .byte 'UP/DOWN: PLAYERS  LEFT/RIGHT: COMPUTER',$9B
            .byte 10,4
            .byte 'FIRE TO START (COMPUTER = LAST)',$9B
            .byte 12,2
            .byte 'GET YOUR QUEEN INTO THE HIVE TO WIN.',$9B
            .byte 14,2
            .byte 'QUEEN   GOLD CROWN       MOVES 1',$9B
            .byte 15,2
            .byte 'WORKER  SMALL BEE        MOVES 2',$9B
            .byte 16,2
            .byte 'WARRIOR STRIPED, STINGER MOVES 3',$9B
            .byte 18,3
            .byte 'MOVE ALONG THE LINES, EXACT COUNT.',$9B
            .byte 19,3
            .byte 'NO JUMPING BEES, NO DOUBLING BACK.',$9B
            .byte 20,3
            .byte 'LAND ON AN ENEMY BEE TO CAPTURE IT',$9B
            .byte 21,7
            .byte '(NOT ON YOUR FIRST TURN).',$9B
            .byte 22,4
            .byte 'FIRE ON AN EMPTY POINT TO PASS.',$9B
            .byte $FF

SNAME
            .byte $53,$3A,$9B       ; "S:" + EOL

            RUN START               ; XEX run address

; ---- data refs (board tables are generated into qbdata.asm) ---------------
; BMAP, NB0, NB1, NB2, VOFFL, VOFFH, CNTAB, CN0..CN7, DIRMAP, FORMC, FORMT,
; HIVEF, PIECEPTR, PT0..PT17 are defined in the generated section below.
