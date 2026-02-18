
# SEGA SC-3000 + SF-7000 Documentation
(Reformatted from original Mavati documentation)

---

## INTRODUCTION

The SC-3000 is the computer version of the SG-1000 including:
- Keyboard
- Serial printer interface

The SF-7000 extension includes:
- 64 KB RAM
- 8 KB IPL ROM
- 3" Floppy Disk Drive
- Centronics parallel port
- RS-232C serial port

---

# HARDWARE

## Memory Map

Power-on:
0000–3FFF  → IPL ROM  
4000–FFFF  → RAM  

After boot:
0000–FFFF → RAM  

ROM/RAM switching is controlled via PPI PC6.

---

## Port Map — SC-3000

### PPI (8255)

| Port | Address | Mode | Function |
|------|----------|------|----------|
| PA   | &HDC | Input | Keyboard |
| PB   | &HDD | Input | Keyboard / Printer / Cassette |
| PC   | &HDE | Output | Keyboard scan / Printer / Cassette |
| CTRL | &HDF | — | Control register |

### VDP (TMS9918A)

| Address | Function |
|----------|----------|
| &HBE | VDP Data |
| &HBF | VDP Command |

### PSG (SN76489)

| Address | Function |
|----------|----------|
| &H7F | PSG |

---

## Port Map — SF-7000

### PPI (8255A)

| Port | Address | Mode | Function |
|------|----------|------|----------|
| PA | &HE4 | Input | FDC / Printer status |
| PB | &HE5 | Output | Centronics data |
| PC | &HE6 | Output | FDC / Printer control |
| CTRL | &HE7 | — | Control register |

### FDC (765AC)

| Address | Function |
|----------|----------|
| &HE0 | Status |
| &HE1 | Data |

### USART (8251)

| Address | Function |
|----------|----------|
| &HE8 | Data |
| &HE9 | Command |

---

# DISK FORMAT

The surface of each disks is divided into 40 tracks numbered from 0 to 39 counting from the outer-most track. 
The surface is further divided into 16 equi-angular sectors, and the cross section of a sector and a track
is simply called a "sector". Sectors are numbered from 1 thru 16 and each sector can contain 256 bytes
of data. Note that a track consists of 16 sectors.
Also a group of 4 sectors is called a cluster which is the unit utilised in file management.
Thus, since one surface of a disk holds 40 tracks each consisting of 16 x 256-byte sectors, the total
amount of data recordable on one disk side is: 
256 bytes x 16 sectors x 40 tracks = 163 840 bytes
Since a space must be reserved on each side of one disk for file management purposes, the user
available space is diminished by the amound of that space.
The available space is further diminished in disks such as system disk that already contains some
system programs (e.g. DISK BASIC).

Summary:

40 tracks (0–39)  
16 sectors per track (1–16)  
256 bytes per sector  
4 sectors = 1 cluster  
---

## Disk Structure

Example of "SEGA Disc Basic 1.0p" disk:

| Track | Sector | Content |
|--------|---------|----------|
| 0 | 1 | Disk info / IPL |
| 0 | 2–16 | Reserved |
| 1–? | 1–16 | System area |
| ?–19 | 1–16 | User area |
| 20 | 1–12 | Directory - 3072 bytes / 192 directory entries (16 bytes per entry) |
| 20 | 13 | FAT 1 (256 bytes - used 160 bytes, other bytes zeroed) |
| 20 | 14 | FAT 2 (256 bytes - used 160 bytes, other bytes zeroed - unused) |
| 20 | 15 | FAT 3 (256 bytes - used 160 bytes, other bytes zeroed - unused) |
| 20 | 16 | FAT 4 (256 bytes - used 160 bytes, other bytes zeroed - unused) |
| 21–39 | 1–16 | User area (~77 KB) |


### System Disk Structure
A system disk contains the filename IPL in the first sector on track 0, 
which is loaded on a disk system boot into memory with the address starting from FF00 up to FFFF.
Sectors 1 thru 12 of track 20 contains the directory and so does 13 thru 16 contain 
the FAT (File Allocation Table, a table containing location and order of files), 
each occupying 160 bytes. In fact only sector 13 is utilized for storage of the FAT.
---

## The Disk capacity (per side / floppy 3 inches):

| Track | Cluster | Sectors | Byte Num |
|-------|---------|---------|----------|
|  ---  |   ---   |     1   |     256  |
|  ---  |    1    |     4   |    1024  |
|    1  |    4    |    16   |    4096  |
|   40  |   160   |   640   |  163840  |

256 × 16 × 40 = 163,840 bytes
---

# DIRECTORY

Located at Track 20, Sectors 1–12.

Directory entry (16 bytes):

| Offset | Length | Description |
|--------|---------|----------|
|  0 | 8 | Filename |
|  8 | 1 | '.' (dot) |
|  9 | 3 | Extension |
| 12 | 1 | Attribute |
| 13 | 1 | First cluster |
| 14 | 2 | Unused |


Attributes:
00 = Non-ASCII  
01 = ASCII  
02 = HEX  
80/81/82 = Read-only variants  

Example:

```
|Address| Name                   |Dot |   Ext.   |Clust.|Attr|Unused | Ascii            |
|-------|------------------------|----|----------|------|----|-------|------------------|
| 14000 |45 53 43 2D 54 42 4C 20 | 2E | 42 41 53 |  2A  | 00 | 00 00 | ESC-TBL .BAS*... |
| 14010 |53 45 43 2D 44 55 4D 50 | 2E | 42 41 53 |  2D  | 00 | 00 00 | SEC-DUMP.BAS-... | 
| 14020 |44 45 4D 4F 20 23 31 20 | 2E | 42 41 53 |  2F  | 00 | 00 00 | DEMO #1 .BAS/... |
| 14030 |44 45 4D 4F 20 23 32 20 | 2E | 42 41 53 |  3B  | 00 | 00 00 | DEMO #2 .BAS;... |
| 14040 |41 44 44 52 45 53 53 20 | 2E | 42 41 53 |  44  | 00 | 00 00 | ADDRESS .BASd... |
| 14050 |4D 55 4C 54 49 46 49 4C | 2E | 42 41 53 |  48  | 00 | 00 00 | MULTIFIL.BASH... |
| 14060 |46 55 5A 49 20 20 20 20 | 2E | 42 41 53 |  49  | 00 | 00 00 | FUZI    .BASI... |

# FAT

| Track | Sector | Content |
|--------|---------|----------|
| 20 | 13 | FAT 1 (256 bytes - used 160 bytes, other bytes zeroed |
| 20 | 14 | FAT 2 (256 bytes - used 160 bytes, other bytes zeroed - unused |
| 20 | 15 | FAT 3 (256 bytes - used 160 bytes, other bytes zeroed - unused |
| 20 | 16 | FAT 4 (256 bytes - used 160 bytes, other bytes zeroed - unused |

Located at Track 20 Sector 13  
Length: 160 bytes  

Values:

|FAT data|Meaning|
|--------|-------|
|00–9F|Clusters in use, having succeeding clusters the value is the number of the cluster succeeding to it.|
|C1–C4|The last clusters in use, the lower 4-bits indicates the number of sectors the cluster is using|
|FE|Reserved, can't be used for files (IPL, system programs, directory, etc...)|
|FF|Unused/Free clusters|

A FAT entry >= C1 indicates the end of a cluster chain.

Total clusters: 160

Example:

```
|Address|                     Data                        |
|-------|-------------------------------------------------|
| 14C00 | FE FE FE FE FE FE FE FE FE FE FE FE FE FE FE FE | 
| 14C10 | FE FE FE FE FE FE FE FE FE FE FE FE FE FE FE FE | 
| 14C20 | FE FE FE FE FE FE FE FE FE FE 2B 2C C4 2E C1 30 | 
| 14C30 | 31 32 33 34 35 36 37 38 39 3A C2 3C 3D 3E 3F 40 | 
| 14C40 | 41 42 43 C3 45 46 47 C3 C2 4A 4B 4C 4D 4E 4F 54 | 
| 14C50 | FE FE FE FE 55 56 57 58 59 5A 5B 5C 5D 5E C2 FF | 
| 14C60 | FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF | 
| 14C70 | FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF | 
| 14C80 | FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF | 
| 14C90 | FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF FF |
```

### DIRECTORY/FAT Example

====================================================================
DIRECTORY / FAT WORKED EXAMPLE
File: ESC-TBL.BAS
====================================================================

1) DIRECTORY ENTRY (Track 20 - Directory Area)

Raw 16-byte entry:

45 53 43 2D 54 42 4C 20  2E  42 41 53  2A  00  00 00

Field decoding:

Filename (8) : 45 53 43 2D 54 42 4C 20  -> "ESC-TBL "
Dot (1)      : 2E                       -> "."
Extension (3): 42 41 53                 -> "BAS"
Attribute    : 00                       -> Non-ASCII (tokenized BASIC)
StartCluster : 2A
Unused       : 00 00

Decoded file name:
ESC-TBL.BAS


--------------------------------------------------------------------
2) FAT CHAIN RECONSTRUCTION (Track 20 Sector 13)
--------------------------------------------------------------------

FAT[2A] = 2B
FAT[2B] = 2C
FAT[2C] = C4

Meaning:

2A -> 2B
2B -> 2C
2C -> C4 (last cluster)

C1–C4 indicate the last cluster.
Lower 4 bits = number of sectors used in the last cluster.

C4 -> last cluster, 4 sectors used.

Cluster chain:

2A -> 2B -> 2C -> END

Total clusters used: 3


--------------------------------------------------------------------
3) FILE SIZE CALCULATION
--------------------------------------------------------------------

1 cluster = 4 sectors
1 sector  = 256 bytes

1 cluster = 4 × 256 = 1024 bytes

Total size:

3 clusters × 1024 bytes = 3072 bytes


--------------------------------------------------------------------
4) PHYSICAL DISK LOCATION
--------------------------------------------------------------------

Disk geometry:
- 16 sectors per track
- Data area starts at Track 1 Sector 1
- Cluster size = 4 sectors

Cluster number:
2A (hex) = 42 (decimal)

Sector offset from start of data area:

42 × 4 = 168 sectors

Convert to track/sector:

168 / 16 = 10 tracks + remainder 8 sectors

Track offset  = 10
Sector offset = 8

Real physical location:

Track = 1 + 10 = 11
Sector = 8 + 1 = 9   (sector numbering starts from 1)

Cluster 2A occupies:
Track 11 Sector 9–12

Cluster 2B occupies:
Track 11 Sector 13–16

Cluster 2C occupies:
Track 12 Sector 1–4


--------------------------------------------------------------------
FINAL SUMMARY
--------------------------------------------------------------------

Filename        : ESC-TBL.BAS
Attribute       : 00 (tokenized BASIC)
Start cluster   : 2A
Cluster chain   : 2A -> 2B -> 2C -> END
Clusters used   : 3
File size       : 3072 bytes

Physical layout :
T11 S9–16
T12 S1–4

Total sectors used: 12


====================================================================
GENERAL FORMULAS (IMPLEMENTATION READY)
====================================================================

Disk constants:

SECTORS_PER_TRACK   = 16
BYTES_PER_SECTOR    = 256
SECTORS_PER_CLUSTER = 4
BYTES_PER_CLUSTER   = 1024
DATA_START_TRACK    = 1
DATA_START_SECTOR   = 1


--------------------------------------------------------------------
1) FAT CHAIN WALK (PSEUDOCODE)
--------------------------------------------------------------------

cluster = start_cluster
size_clusters = 0

while cluster < 0xC0:
    next = FAT[cluster]
    size_clusters += 1
    cluster = next

# last cluster
last_marker = FAT[cluster_index]
sectors_used_last = last_marker & 0x0F

total_size_bytes =
    (size_clusters - 1) * BYTES_PER_CLUSTER +
    (sectors_used_last * BYTES_PER_SECTOR)


--------------------------------------------------------------------
2) CLUSTER -> PHYSICAL POSITION
--------------------------------------------------------------------

cluster_number = cluster (0-based)

sector_offset =
    cluster_number * SECTORS_PER_CLUSTER

track_offset  =
    sector_offset / SECTORS_PER_TRACK

sector_offset_in_track =
    sector_offset % SECTORS_PER_TRACK

physical_track =
    DATA_START_TRACK + track_offset

physical_sector =
    DATA_START_SECTOR + sector_offset_in_track


--------------------------------------------------------------------
3) ABSOLUTE LBA (OPTIONAL)
--------------------------------------------------------------------

absolute_lba =
    (physical_track * SECTORS_PER_TRACK) +
    (physical_sector - 1)


--------------------------------------------------------------------
4) QUICK REFERENCE
--------------------------------------------------------------------

File size (bytes):
    clusters_used * 1024
    (adjust last cluster using low nibble of C1–C4 marker)

Cluster start position:
    cluster * 4 sectors
    16 sectors per track
    data area begins at Track 1 Sector 1

====================================================================
---

### SYSTEM DISK BOOT SEQUENCE


====================================================================
SF-7000 BOOT SEQUENCE EXPLANATION
====================================================================

1) POWER-ON STATE

At reset the SF-7000 enables the 8 KB IPL ROM.

The IPL ROM is mapped in the address range:

    0000h – 3FFFh

The ROM is mirrored (8 KB repeated twice to fill 16 KB).

Important behavior:

- Reads from 0000–3FFF return IPL ROM contents.
- Writes to 0000–3FFF go to RAM (RAM is physically present).
- Therefore RAM is writable even while IPL is visible for reads.


--------------------------------------------------------------------
2) FIRST STAGE: IPL EXECUTION
--------------------------------------------------------------------

After reset the Z80 starts execution at 0000h.
This is inside the IPL ROM.

The IPL performs minimal hardware initialization and then:

- Reads Track 0 Sector 1 from disk.
- Loads that 256-byte sector into memory at:

      FF00h – FFFFh

This sector must contain:

      FF00h–FF03h : "SYS:" signature
      FF04h–FF1Fh : filename (displayed at boot)
      FF20h–FFFFh : disk loader code

After loading the sector, the IPL executes:

      JP FF20h

Execution now continues inside the loader that was
just loaded from disk.


--------------------------------------------------------------------
3) SECOND STAGE: DISK LOADER (FROM DISK)
--------------------------------------------------------------------

The loader is located at FF20h in RAM.

Even though the IPL ROM is still visible at 0000–3FFF,
the RAM underneath is writable.

The loader now:

- Uses BIOS disk routines (still available in IPL ROM).
- Reads additional sectors from disk.
- Loads the main system program (e.g. DISK BASIC)
  starting at address 0000h in RAM.

Key detail:

While IPL ROM is visible for reads at 0000–3FFF,
any write performed by the loader goes to RAM.

So the system program is safely written into RAM
even though the IPL appears mapped.


--------------------------------------------------------------------
4) FINAL STAGE: DISABLE IPL AND TRANSFER CONTROL
--------------------------------------------------------------------

Once the system program has been fully loaded into RAM,
the loader disables the IPL ROM.

This is done via PPI control (Port E7h bit controlling
ROM/RAM selection).

After disabling IPL:

- Address range 0000–3FFF now reads from RAM.
- The RAM content that was previously written is now visible.

Finally the loader executes:

      JP 0000h

The system program now runs entirely from RAM.

IPL ROM is no longer active.


--------------------------------------------------------------------
SUMMARY
--------------------------------------------------------------------

Power-on:
    IPL ROM visible at 0000–3FFF (read-only)
    RAM writable underneath

Stage 1:
    IPL loads first sector to FF00h
    Jump to FF20h

Stage 2:
    Loader reads system program
    Writes it to RAM at 0000h

Stage 3:
    Disable IPL ROM
    Jump to 0000h
    System runs fully from RAM


====================================================================
ARCHITECTURAL NOTE
====================================================================

The key trick of the SF-7000 design:

    ROM is visible for reads
    RAM is always active for writes

This allows the loader to overwrite the future execution
area before disabling the ROM.

It is a classic ROM shadowing / RAM overlay technique.
====================================================================


1. Load Track 0 Sector 1 into FF00–FFFF  
2. Check bytes: 53 59 53 3A ("SYS:")  
3. Display filename  
4. Jump to FF20  

Example of loader:

```
        ORG     0FF20H
        CALL    8               ; track 0
        JP      C,0             ; error then boot
        LD      DE,0            ; load start address
        LD      BC,0101h        ; start sector=1 track=1
        LD      HL,1009h        ; end sector=10h track=9

LOOP:
        CALL    10h
        JP      C,0
        PUSH    HL
        OR      A
        SBC     HL,BC
        POP     HL
        JR      Z,EXIT
        INC     D
        INC     B
        LD      A,B
        CP      11h
        JR      NZ,LOOP
        LD      B,1
        INC     C
        JR      LOOP

EXIT:
        LD      A,3             ; Motor off
        OUT     (E7h),A
        LD      A,%00001101     ; 0x0D = disable IPL, 0x0C enable IPL
        OUT     (E7h),A         ; 0-3FFF means RAM#1
        JP      0
```


---


====================================================================
SF-7000 BOOT SEQUENCE (ARCHITECTURE-ACCURATE)
====================================================================

1) POWER-ON STATE
--------------------------------------------------------------------

After reset the 8 KB IPL ROM is enabled.

Memory mapping:

    0000h – 3FFFh  → IPL ROM (8 KB mirrored to 16 KB)
    4000h – FFFFh  → RAM

Important behavior:

- Reads from 0000–3FFF return IPL ROM contents.
- Writes to 0000–3FFF go to RAM.
- RAM is physically present even while IPL is visible.

This is a ROM shadow / RAM overlay mechanism.


--------------------------------------------------------------------
2) FIRST STAGE: IPL LOADS BOOT SECTOR
--------------------------------------------------------------------

The Z80 starts execution at 0000h (inside IPL ROM).

The IPL performs minimal initialization and then:

- Reads Track 0 Sector 1 from disk.
- Loads that sector (256 bytes) into RAM at:

      FF00h – FFFFh

This sector must contain:

      FF00h–FF03h : "SYS:" signature
      FF04h–FF1Fh : title string (displayed at boot)
      FF20h–FFFFh : disk loader code


--------------------------------------------------------------------
3) BOOTABLE DISK CHECK
--------------------------------------------------------------------

After loading the sector, IPL verifies:

      Memory[FF00h–FF03h] == "SYS:"

If the signature is NOT present:

    - IPL displays an error message
      (e.g. "Insert System Disk")
    - Control does not transfer to FF20h
    - The system waits for a valid disk

If the signature IS present:

    - IPL prints to screen the full 32-byte block:

          FF00h – FF1Fh

      This includes:
          "SYS:" + title string

    - Control is transferred to the disk loader:

          JP FF20h


--------------------------------------------------------------------
4) SECOND STAGE: DISK LOADER (EXECUTED FROM RAM)
--------------------------------------------------------------------

Execution now continues at FF20h.

The loader code resides in RAM (loaded from disk),
not inside the IPL ROM.

The loader:

- Uses IPL disk routines (still accessible in ROM).
- Reads additional sectors from disk.
- Loads the main system program into RAM.
- Chooses the memory layout and final execution address.

Important detail:

Even though IPL ROM is visible at 0000–3FFF for reads,
all writes performed by the loader go to RAM.

Therefore the loader can safely write the future
execution area underneath the active IPL ROM.


--------------------------------------------------------------------
5) FINAL STAGE: DISABLE IPL AND TRANSFER CONTROL
--------------------------------------------------------------------

Once the system program has been fully loaded into RAM,
the loader disables the IPL ROM using PPI control.

After IPL is disabled:

    0000h – 3FFFh now read from RAM
    (the RAM that was previously written underneath the ROM)

At this point the loader transfers control to the entry
point of the loaded program.

IMPORTANT:

There is no architectural requirement to jump to 0000h.

The final jump depends entirely on the loader design.

Examples:

Disk BASIC style:
    JP 0000h
    (main program loaded at 0000h)

CP/M style:
    JP BIOS_ENTRY
    (BIOS loaded in upper memory)

Custom loader:
    JP <any valid entry point>

The SF-7000 hardware only requires that IPL be disabled
before execution continues from RAM.
The destination address is determined by the loader logic.


--------------------------------------------------------------------
SUMMARY FLOW
--------------------------------------------------------------------

Power-on
    ↓
IPL active at 0000h
    ↓
Load Track 0 Sector 1 → FF00h
    ↓
Check "SYS:" signature
    ↓
If invalid → show error / wait
If valid   → display title (FF00h–FF1Fh)
    ↓
JP FF20h (execute disk loader from RAM)
    ↓
Loader reads system program into RAM
    ↓
Loader disables IPL ROM
    ↓
Loader jumps to chosen entry point
    ↓
System runs entirely from RAM


====================================================================
ARCHITECTURAL NOTE
====================================================================

The SF-7000 boot mechanism relies on:

    ROM visible for reads
    RAM always active for writes

This allows the loader to overwrite the future
execution area before removing the IPL ROM.

It is a classic two-stage boot architecture
with ROM shadowing and late ROM removal.
====================================================================

---