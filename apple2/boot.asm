; ==========================================================================
;  QUEEN BEE - Apple II boot loader (no DOS)
;
;  The Disk II boot ROM reads physical sector 0 of track 0 to $0800. The
;  first byte of that sector tells the ROM how many sectors of track 0 to
;  load: here 16, so all of track 0 lands at $0800-$17FF. The ROM then jumps
;  to $0801 with X = slot * 16.
;
;  This loader then reads tracks 1-4 (64 sectors) to $4000-$7FFF and starts
;  the game at $4000. Physical sector s of track t goes to page
;  $40 + (t-1)*16 + s. build_dsk.py writes the .dsk to match.
;
;  The read routines follow Apple DOS 3.3's RWTS (address field D5 AA 96,
;  4-and-4 encoded; data field D5 AA AD, 342 6-and-2 nibbles + checksum).
; ==========================================================================

            OPT H-                  ; MADS: raw binary, no Atari file headers

FIRSTPG = $40          ; first page to load
ENDPG   = $80          ; load up to (not including) this page

; zero page
BSLOT   = $F0          ; slot * 16
CURHT   = $F1          ; current half-track
TGT     = $F2          ; target half-track
TRK     = $F3          ; track being read
PAGE    = $F4          ; page for physical sector 0 of this track
TODO    = $F5          ; sectors still to read on this track
NSEC    = $F6          ; sectors wanted on this track
RIDX    = $F7          ; read index
BUF     = $F8          ; 2 bytes: destination of POSTNIB
ATMP    = $FA
PREVPH  = $FB          ; stepper phase that is on
AFLD    = $FC          ; 4 bytes: volume, track, sector, checksum

; buffers (inside the 4K the ROM loaded; their initial contents don't matter)
DONE    = $1480        ; 16 flags: sector already read
DNIBL   = $1500        ; 256-byte nibble -> 6-bit value table (built at start)
NBUF1   = $1600        ; 256 high 6-bit values
NBUF2   = $1700        ; 86 packed low 2-bit values

; Disk II soft switches (index with X = slot*16)
PHOFF   = $C080        ; + phase*2: stepper phase off
PHON    = $C081        ; + phase*2: stepper phase on
MOTOFF  = $C088
Q6L     = $C08C        ; read data latch

            ORG $0800
            .byte 16                ; ROM: load 16 sectors of track 0

BOOT
            STX BSLOT
            LDX #63                 ; build the nibble decode table
BT_TAB
            LDA TRANS,X
            TAY
            TXA
            STA DNIBL,Y
            DEX
            BPL BT_TAB
            LDA #0
            STA CURHT               ; the ROM left the head on track 0
            STA PREVPH
            LDA #1
            STA TRK
            LDA #FIRSTPG
            STA PAGE

TRKLP
            JSR SEEK
            LDA #ENDPG              ; sectors wanted = min(16, pages left)
            SEC
            SBC PAGE
            CMP #16
            BCC TK_1
            LDA #16
TK_1
            STA TODO
            STA NSEC
            LDX #15
            LDA #0
TK_CLR
            STA DONE,X
            DEX
            BPL TK_CLR
SECLP
            JSR RDADDR
            BCS SECLP
            LDX AFLD+2              ; physical sector number
            CPX NSEC
            BCS SECLP               ; not needed
            LDA DONE,X
            BNE SECLP               ; already have it
            TXA
            CLC
            ADC PAGE
            STA BUF+1
            LDA #0
            STA BUF
            JSR RDDATA
            BCS SECLP
            JSR POSTNIB
            LDX AFLD+2
            LDA #1
            STA DONE,X
            DEC TODO
            BNE SECLP
            LDA PAGE                ; next track
            CLC
            ADC #16
            STA PAGE
            INC TRK
            LDA PAGE
            CMP #ENDPG
            BCC TRKLP
            LDX BSLOT
            LDA MOTOFF,X            ; motor off
            JMP $4000               ; start the game

; ---- move the head to track TRK (one half-track at a time) ----------------
SEEK
            LDA TRK
            ASL
            STA TGT
SK_LP
            LDA CURHT
            CMP TGT
            BEQ SK_END
            BCC SK_UP
            DEC CURHT
            JMP SK_PH
SK_UP
            INC CURHT
SK_PH
            LDA CURHT               ; new phase on
            AND #3
            ASL
            ORA BSLOT
            TAX
            LDA PHON,X
            LDA #20
            JSR MSWAIT
            LDA PREVPH              ; previous phase off
            ASL
            ORA BSLOT
            TAX
            LDA PHOFF,X
            LDA CURHT
            AND #3
            STA PREVPH
            JMP SK_LP
SK_END
            LDA #20                 ; let the head settle
            JSR MSWAIT
            LDA PREVPH
            ASL
            ORA BSLOT
            TAX
            LDA PHOFF,X
            RTS

; wait A milliseconds (about 1,000 cycles each)
MSWAIT
            TAY
MS_O
            LDX #200
MS_I
            DEX
            BNE MS_I
            DEY
            BNE MS_O
            RTS

; ---- read the next address field: carry clear if good and on track TRK ----
RDADDR
            LDX BSLOT
RA_1
            LDA Q6L,X
            BPL RA_1
RA_D5
            CMP #$D5
            BNE RA_1
RA_2
            LDA Q6L,X
            BPL RA_2
            CMP #$AA
            BNE RA_D5
RA_3
            LDA Q6L,X
            BPL RA_3
            CMP #$96
            BNE RA_D5
            LDY #0
RA_4
            LDA Q6L,X               ; 4-and-4: odd bits first
            BPL RA_4
            SEC
            ROL
            STA ATMP
RA_5
            LDA Q6L,X
            BPL RA_5
            AND ATMP
            STA AFLD,Y
            INY
            CPY #4
            BNE RA_4
            LDA AFLD                ; checksum = volume ^ track ^ sector
            EOR AFLD+1
            EOR AFLD+2
            EOR AFLD+3
            BNE RA_BAD
            LDA AFLD+1
            CMP TRK
            BNE RA_BAD
            CLC
            RTS
RA_BAD
            SEC
            RTS

; ---- read the data field that follows: carry clear if good ---------------
RDDATA
            LDX BSLOT
            LDY #$20
RSYNC
            DEY
            BEQ RDERR
RD1
            LDA Q6L,X
            BPL RD1
RSYNC1
            EOR #$D5
            BNE RSYNC
            NOP
RD2
            LDA Q6L,X
            BPL RD2
            CMP #$AA
            BNE RSYNC1
            LDY #$56
RD3
            LDA Q6L,X
            BPL RD3
            CMP #$AD
            BNE RSYNC1
            LDA #0
RDATA1
            DEY
            STY RIDX
RD4
            LDY Q6L,X
            BPL RD4
            EOR DNIBL,Y
            LDY RIDX
            STA NBUF2,Y
            BNE RDATA1
RDATA2
            STY RIDX
RD5
            LDY Q6L,X
            BPL RD5
            EOR DNIBL,Y
            LDY RIDX
            STA NBUF1,Y
            INY
            BNE RDATA2
RD6
            LDY Q6L,X
            BPL RD6
            CMP DNIBL,Y             ; checksum
            BNE RDERR
RD7
            LDA Q6L,X
            BPL RD7
            CMP #$DE
            BNE RDERR
            NOP
RD8
            LDA Q6L,X
            BPL RD8
            CMP #$AA
            BNE RDERR
            CLC
            RTS
RDERR
            SEC
            RTS

; ---- combine NBUF1/NBUF2 into the 256-byte page at (BUF) ------------------
POSTNIB
            LDY #0
PN1
            LDX #$56
PN2
            DEX
            BMI PN1
            LDA NBUF1,Y
            LSR NBUF2,X
            ROL
            LSR NBUF2,X
            ROL
            STA (BUF),Y
            INY
            BNE PN2
            RTS

; 6-bit value -> disk nibble (the standard 6-and-2 table)
TRANS
            .byte $96,$97,$9A,$9B,$9D,$9E,$9F,$A6,$A7,$AB,$AC,$AD,$AE,$AF,$B2,$B3
            .byte $B4,$B5,$B6,$B7,$B9,$BA,$BB,$BC,$BD,$BE,$BF,$CB,$CD,$CE,$CF,$D3
            .byte $D6,$D7,$D9,$DA,$DB,$DC,$DD,$DE,$DF,$E5,$E6,$E7,$E9,$EA,$EB,$EC
            .byte $ED,$EE,$EF,$F2,$F3,$F4,$F5,$F6,$F7,$F9,$FA,$FB,$FC,$FD,$FE,$FF
