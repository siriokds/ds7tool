#!/usr/bin/env python3
"""
ds7tool.py — SF-7000 SC-DOS disk manager
GearSF7000 emulator companion tool

Supports: .ds7  .sf7  .dsk (flat raw or EDSK)
Format is auto-detected from file magic/size.

───────────────────────────────────────────────
USAGE:
  python ds7tool.py                             Interactive shell (no disk; use 'open')
  python ds7tool.py disk.ds7                    Interactive shell with disk mounted
  python ds7tool.py disk.ds7 <cmd>...           Single command (batch-friendly)
  python ds7tool.py --convert <src> <dst>       Convert image format
  python ds7tool.py --createdisk <new.ext>      Create new empty data disk image
  python ds7tool.py -h / --help                 This help message
  python ds7tool.py -h2 / --help2               Help + examples for every command

EXAMPLES (batch):
  python ds7tool.py disk.ds7 dir
  python ds7tool.py disk.ds7 put game.bas GAME.BAS
  python ds7tool.py disk.ds7 get GAME.BAS ./extracted/
  python ds7tool.py --createdisk newdisk.ds7
  python ds7tool.py --convert disk.ds7 disk.sf7

COMMANDS:
  dir  [pattern]            List files  (wildcard: *.BAS)
  info                      Disk geometry + filesystem stats
  boot                      Boot sector details (SYS: check)
  fat  [hex]                FAT table (add 'hex' for raw hex dump)
  map                       Visual cluster map
  put  <host> [name] [-a N] Copy file to disk  (-a: 0=BAS 1=ASCII 2=HEX)
  get  <name> [outfile]     Extract file from disk
  del  <name>               Delete file
  rename <old> <new>        Rename file
  type <name>               Print file as text
  hex  <name>               Hex dump file
  fsck [-f]                 Check for orphan clusters  (-f: fix/free them)
  copyas <src> <dst> [-o]   Copy a file inside the disk to a new name
  changelabel "label"       Set volume label (boot disks only, max 28 chars)
  init                      Initialise empty SC-DOS filesystem
  convert <output>          Convert mounted disk to another format
  open <file>               Mount disk (interactive shell only)
  help / help2              Command help  (help2 shows examples)
  exit / quit               Exit shell
"""

import sys, os, re, struct, shlex
from pathlib import Path
from abc import ABC, abstractmethod

# Ensure Unicode output works on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HELP_EXTENDED = """\
COMMAND EXAMPLES
────────────────────────────────────────────────────────────────────────────────

  Interactive shell (mount a disk, then type commands):
    python ds7tool.py
    python ds7tool.py disk.ds7

  dir — list directory:
    python ds7tool.py disk.ds7 dir
    python ds7tool.py disk.ds7 dir "*.BAS"

  info — disk geometry and filesystem stats:
    python ds7tool.py disk.ds7 info

  boot — check boot sector (SYS: signature and title string):
    python ds7tool.py disk.ds7 boot

  fat — annotated FAT table:
    python ds7tool.py disk.ds7 fat
    python ds7tool.py disk.ds7 fat hex    (raw hex dump)

  map — visual cluster map:
    python ds7tool.py disk.ds7 map

  put — copy host file to disk (disk name forced uppercase):
    python ds7tool.py disk.ds7 put game.bas
    python ds7tool.py disk.ds7 put "C:\\projects\\game.bas"
    python ds7tool.py disk.ds7 put game.bas MYGAME.BAS
    python ds7tool.py disk.ds7 put game.bas MYGAME.BAS -a 0    (0=BAS 1=ASCII 2=HEX)

  get — extract file from disk:
    python ds7tool.py disk.ds7 get GAME.BAS
    python ds7tool.py disk.ds7 get GAME.BAS ./extracted/

  del — delete file:
    python ds7tool.py disk.ds7 del GAME.BAS

  rename — rename file on disk:
    python ds7tool.py disk.ds7 rename GAME.BAS NEWGAME.BAS

  type — print file as text:
    python ds7tool.py disk.ds7 type README.TXT

  hex — hex dump file:
    python ds7tool.py disk.ds7 hex GAME.BAS

  init — format empty SC-DOS filesystem:
    python ds7tool.py newdisk.ds7 init    (creates new image)
    python ds7tool.py disk.ds7 init       (erases existing disk)

  copyas — copy a file on the disk to a new name:
    python ds7tool.py disk.ds7 copyas GAME.BAS BACKUP.BAS
    python ds7tool.py disk.ds7 copyas GAME.BAS BACKUP.BAS -o   (overwrite if exists)
    (interactive shell prompts for overwrite; batch mode requires -o / --overwrite)

  changelabel — set the volume label of a boot disk:
    python ds7tool.py disk.ds7 changelabel "My Game Disk"
    python ds7tool.py disk.ds7 changelabel ""              (clear the label)
    Max 28 chars.  Only works on boot disks (SYS: signature present).
    The label is shown at the top of 'dir' output.

  fsck — find and optionally free orphan clusters:
    python ds7tool.py disk.ds7 fsck        (report only)
    python ds7tool.py disk.ds7 fsck -f     (report + free orphans)

  --createdisk — create a new empty data disk image (SC-DOS filesystem, no SYS:):
    python ds7tool.py --createdisk newdisk.ds7       DS7 format
    python ds7tool.py --createdisk newdisk.sf7       flat SF7 format
    python ds7tool.py --createdisk newdisk.dsk       flat DSK format
    Errors if the file already exists.  Use 'init' to wipe an existing disk.

  --convert — convert image format (format inferred from extension):
    python ds7tool.py --convert disk.ds7 disk.sf7       DS7  →  flat SF7
    python ds7tool.py --convert disk.sf7 disk.ds7       SF7  →  DS7
    python ds7tool.py --convert disk.dsk disk.ds7       DSK  →  DS7
    python ds7tool.py --convert disk.ds7 copy.ds7       DS7  →  DS7 clone

    Supported output formats: .ds7  .sf7  .dsk
    In the interactive shell use:  convert <output_path>
"""

# ── SC-DOS filesystem constants ────────────────────────────────────────────────
SECTOR_SIZE        = 256
SPT                = 16      # sectors per track (1-based: 1..16)
CLUSTER_SECTS      = 4
CLUSTER_SIZE       = CLUSTER_SECTS * SECTOR_SIZE   # 1024 B
TOTAL_CLUSTERS     = 160
DATA_TRACKS        = 40
DIR_TRACK          = 20
DIR_SEC_START      = 1       # 1-based
DIR_SECS           = 12
FAT_SEC            = 13      # 1-based, primary copy
NUM_FAT_COPIES     = 4
DIR_ENTRY_SIZE     = 16
MAX_DIR_ENTRIES    = DIR_SECS * SECTOR_SIZE // DIR_ENTRY_SIZE   # 192
MIRROR_TRACK       = 31
RESERVED_CLUSTERS  = 13      # clusters 0-12 = system area T0-T3
DIR_FAT_CLUSTERS   = {80, 81, 82, 83}   # T20 dir/FAT

FAT_FREE     = 0xFF
FAT_RESERVED = 0xFE
FAT_LAST_MIN = 0xC1
FAT_LAST_MAX = 0xC4
BOOT_SIG     = b"SYS:"
LABEL_OFFSET = 4          # byte offset of label inside boot sector
LABEL_SIZE   = 28         # bytes 0x04..0x1F  (32 - len("SYS:"))

ATTR_NAMES = {
    0x00:"BAS",     0x01:"ASCII",   0x02:"HEX",
    0x80:"BAS RO",  0x81:"ASC RO",  0x82:"HEX RO",
}


# ═══════════════════════════════════════════════════════════════════════════════
# STORAGE ABSTRACTION — common interface for all three formats
# ═══════════════════════════════════════════════════════════════════════════════

class DiskImage(ABC):
    """Abstract base: read/write 256-byte sectors by (track, sector_1based)."""

    def __init__(self):
        self.dirty    = False
        self.fmt_name = "?"
        self.n_tracks = DATA_TRACKS
        self.n_sides  = 1

    @abstractmethod
    def read_sector(self, track: int, sec1: int, side: int = 0) -> bytearray:
        ...

    @abstractmethod
    def write_sector(self, track: int, sec1: int, data: bytes, side: int = 0):
        ...

    @abstractmethod
    def save(self, path: Path): ...

    def geometry_str(self) -> str:
        return f"{self.n_tracks}T/{self.n_sides}S/16sec/256B"


# ── FLAT image: .sf7 and flat .dsk (163840 bytes) ────────────────────────────

class FlatImage(DiskImage):
    DISK_SIZE = DATA_TRACKS * SPT * SECTOR_SIZE   # 163840

    def __init__(self, data: bytearray):
        super().__init__()
        self.data     = data
        self.fmt_name = "SF7/flat"

    @classmethod
    def load(cls, path: Path) -> "FlatImage":
        raw = bytearray(path.read_bytes())
        if len(raw) != cls.DISK_SIZE:
            raise ValueError(f"Flat image must be {cls.DISK_SIZE} bytes, got {len(raw)}")
        return cls(raw)

    @classmethod
    def create_empty(cls) -> "FlatImage":
        return cls(bytearray([0xFF] * cls.DISK_SIZE))

    def _off(self, track, sec1):
        return (track * SPT + (sec1 - 1)) * SECTOR_SIZE

    def read_sector(self, track, sec1, side=0):
        o = self._off(track, sec1)
        return bytearray(self.data[o:o + SECTOR_SIZE])

    def write_sector(self, track, sec1, data, side=0):
        o = self._off(track, sec1)
        self.data[o:o + SECTOR_SIZE] = bytes(data)[:SECTOR_SIZE]
        self.dirty = True

    def save(self, path: Path):
        path.write_bytes(self.data)
        self.dirty = False


# ── EDSK image: extended .dsk (Amstrad/CPC format, used by SF-7000 dumps) ────

class EDSKImage(DiskImage):
    SIG_EXT = b"EXTENDED CPC DSK File\r\nDisk-Info\r\n"
    SIG_STD = b"MV - CPC"

    def __init__(self, raw: bytearray, track_offsets: dict, sec_offsets: dict):
        super().__init__()
        self.raw          = raw
        self._track_offs  = track_offsets   # (side,track) → byte offset of Track-Info block
        self._sec_offs    = sec_offsets     # (side,track,R) → byte offset of sector data
        self.fmt_name     = "EDSK"

    @classmethod
    def load(cls, path: Path) -> "EDSKImage":
        raw  = bytearray(path.read_bytes())
        hdr  = raw[:256]
        if hdr[:len(cls.SIG_EXT)] == cls.SIG_EXT:
            extended = True
        elif hdr[:len(cls.SIG_STD)] == cls.SIG_STD:
            extended = False
        else:
            raise ValueError("Not an EDSK file")

        tracks = hdr[0x30]
        sides  = hdr[0x31]

        track_offsets = {}
        sec_offsets   = {}

        if extended:
            # Size table at 0x34: one byte per track (value × 256 = track block size)
            size_table = hdr[0x34:0x34 + tracks * sides]
            cursor = 256
            for i, sz_byte in enumerate(size_table):
                if sz_byte == 0:
                    cursor += 0   # absent track
                    continue
                block_size = sz_byte * 256
                side  = i // tracks
                track = i % tracks
                track_offsets[(side, track)] = cursor
                tib   = raw[cursor:cursor+256]
                sc    = tib[0x15]
                data_cursor = cursor + 256
                for s in range(sc):
                    sib = tib[0x18 + s*8:0x18 + s*8 + 8]
                    R   = sib[2]
                    dlen = sib[6] | (sib[7] << 8)
                    if dlen == 0: dlen = 128 << sib[3]
                    sec_offsets[(side, track, R)] = (data_cursor, dlen)
                    data_cursor += dlen
                cursor += block_size
        else:
            track_size = hdr[0x32] | (hdr[0x33] << 8)
            cursor = 256
            for track in range(tracks):
                for side in range(sides):
                    track_offsets[(side, track)] = cursor
                    tib = raw[cursor:cursor+256]
                    sc  = tib[0x15]
                    data_cursor = cursor + 256
                    for s in range(sc):
                        sib  = tib[0x18 + s*8:0x18 + s*8 + 8]
                        R    = sib[2]
                        dlen = 128 << sib[3]
                        sec_offsets[(side, track, R)] = (data_cursor, dlen)
                        data_cursor += dlen
                    cursor += track_size

        img = cls(raw, track_offsets, sec_offsets)
        img.n_tracks = tracks
        img.n_sides  = sides
        return img

    def read_sector(self, track, sec1, side=0):
        key = (side, track, sec1)
        if key not in self._sec_offs:
            return bytearray(SECTOR_SIZE)
        off, dlen = self._sec_offs[key]
        return bytearray(self.raw[off:off + min(dlen, SECTOR_SIZE)])

    def write_sector(self, track, sec1, data, side=0):
        key = (side, track, sec1)
        if key not in self._sec_offs:
            raise KeyError(f"Sector T{track}:S{sec1} not in EDSK")
        off, dlen = self._sec_offs[key]
        self.raw[off:off + SECTOR_SIZE] = bytes(data)[:SECTOR_SIZE]
        self.dirty = True

    def save(self, path: Path):
        path.write_bytes(self.raw)
        self.dirty = False


# ── DS7 image ─────────────────────────────────────────────────────────────────

DS7_MAGIC = b"GEARSF7\x00"
DS7_DEFAULT_TRACKS = 43

class _DS7Track:
    __slots__ = ("present","sectors","gap3","gap4a","gap1","gap2","filler")
    def __init__(self, *, gap3=42, gap4a=60, gap1=0, gap2=22, filler=0xFF):
        self.present = True
        self.sectors : dict = {}   # R → (header_fields, data bytearray)
        self.gap3, self.gap4a, self.gap1, self.gap2, self.filler = \
            gap3, gap4a, gap1, gap2, filler

class DS7Image(DiskImage):
    def __init__(self):
        super().__init__()
        self.version   = 1
        self.encoding  = 0
        self.bitrate   = 250
        self.rpm       = 300
        self.track_map : dict = {}   # (side,track) → _DS7Track
        self.fmt_name  = "DS7"

    @classmethod
    def load(cls, path: Path) -> "DS7Image":
        raw = path.read_bytes()
        if len(raw) < 32 or raw[:8] != DS7_MAGIC:
            raise ValueError("Not a DS7 file")
        img = cls()
        img.version  = raw[8]
        img.n_tracks = raw[9]
        img.n_sides  = raw[10]
        img.encoding = raw[11]
        img.bitrate, = struct.unpack_from("<H", raw, 12)
        img.rpm,     = struct.unpack_from("<H", raw, 14)

        num_ent  = img.n_tracks * img.n_sides
        tt_base  = 32
        td_base  = tt_base + num_ent * 8
        cursor   = td_base

        for i in range(num_ent):
            off    = tt_base + i * 8
            pres   = raw[off]
            sc     = raw[off+1]
            t = _DS7Track(gap3=raw[off+2], gap4a=raw[off+3],
                          gap1=raw[off+4],  gap2=raw[off+5],
                          filler=raw[off+6])
            t.present = bool(pres)
            side  = i // img.n_tracks
            track = i %  img.n_tracks
            img.track_map[(side, track)] = t

            if pres and sc > 0:
                hdr_base = cursor
                data_ptr = cursor + sc * 12
                for s in range(sc):
                    h = hdr_base + s * 12
                    C,H,R,N,ST1,ST2,dam,_ = struct.unpack_from("BBBBBBBB", raw, h)
                    dlen, = struct.unpack_from("<H", raw, h+8)
                    data  = bytearray(raw[data_ptr:data_ptr+dlen])
                    t.sectors[R] = ((C,H,R,N,ST1,ST2,dam), data)
                    data_ptr += dlen
                cursor = data_ptr
        return img

    @classmethod
    def create_empty(cls) -> "DS7Image":
        img = cls()
        img.n_tracks = DS7_DEFAULT_TRACKS
        for track in range(DS7_DEFAULT_TRACKS):
            t = _DS7Track()
            if track < DATA_TRACKS:
                for r in range(1, SPT+1):
                    hdr  = (track, 0, r, 1, 0, 0, 0xFB)
                    data = bytearray([0xFF]*SECTOR_SIZE)
                    t.sectors[r] = (hdr, data)
            else:
                t.sectors = {}
            img.track_map[(0, track)] = t
        return img

    def read_sector(self, track, sec1, side=0):
        t = self.track_map.get((side, track))
        if not t: return bytearray(SECTOR_SIZE)
        entry = t.sectors.get(sec1)
        if not entry: return bytearray(SECTOR_SIZE)
        _, data = entry
        return bytearray(data[:SECTOR_SIZE])

    def write_sector(self, track, sec1, data, side=0):
        t = self.track_map.get((side, track))
        if not t: raise KeyError(f"DS7: track {track} not found")
        entry = t.sectors.get(sec1)
        if not entry: raise KeyError(f"DS7: T{track}:S{sec1} not found")
        hdr, buf = entry
        buf[:SECTOR_SIZE] = bytes(data)[:SECTOR_SIZE]
        self.dirty = True

    def save(self, path: Path):
        num_ent = self.n_tracks * self.n_sides
        hdr = (DS7_MAGIC +
               struct.pack("BBBBHH",
                   self.version, self.n_tracks, self.n_sides,
                   self.encoding, self.bitrate, self.rpm) +
               b"\x00"*16)
        table = b""
        tdata = b""
        for side in range(self.n_sides):
            for track in range(self.n_tracks):
                t = self.track_map.get((side, track))
                if t:
                    sc = len(t.sectors) if t.present else 0
                    table += struct.pack("BBBBBBBB",
                        1 if t.present else 0, sc,
                        t.gap3, t.gap4a, t.gap1, t.gap2, t.filler, 0)
                    if t.present and sc > 0:
                        ordered = sorted(t.sectors.values(), key=lambda e: e[0][2])
                        tdata += b"".join(
                            struct.pack("<BBBBBBBBHH",
                                h[0],h[1],h[2],h[3],h[4],h[5],h[6],0,
                                len(d),0)
                            for h,d in ordered)
                        tdata += b"".join(bytes(d) for _,d in ordered)
                else:
                    table += b"\x00"*8
        path.write_bytes(hdr + table + tdata)
        self.dirty = False


# ── Auto-detect ───────────────────────────────────────────────────────────────

def load_disk(path: Path) -> DiskImage:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    raw4  = path.read_bytes()[:8]

    if raw4[:8] == DS7_MAGIC:
        return DS7Image.load(path)
    if (raw4[:len(EDSKImage.SIG_EXT)] == EDSKImage.SIG_EXT[:len(raw4)] or
            raw4[:8] == EDSKImage.SIG_STD[:8]):
        return EDSKImage.load(path)
    if path.stat().st_size == FlatImage.DISK_SIZE:
        return FlatImage.load(path)
    raise ValueError(f"Unrecognised disk format: {path}")


def convert_disk(src_path: Path, dst_path: Path):
    """Convert a disk image to another format, copying all sectors."""
    src = load_disk(src_path)

    ext = dst_path.suffix.lower()
    if ext == ".ds7":
        dst = DS7Image.create_empty()
    elif ext in (".sf7", ".dsk"):
        dst = FlatImage.create_empty()
    else:
        raise ValueError(
            f"Unknown output format '{ext}' — use .ds7, .sf7, or .dsk")

    copied = 0
    for track in range(DATA_TRACKS):
        for sec1 in range(1, SPT + 1):
            data = src.read_sector(track, sec1)
            try:
                dst.write_sector(track, sec1, data)
                copied += 1
            except KeyError:
                pass   # absent sector in destination (shouldn't happen)

    dst.save(dst_path)
    print(f"  [OK] {src_path.name}  [{src.fmt_name}]")
    print(f"    →  {dst_path.name}  [{dst.fmt_name}]")
    print(f"       {copied} sectors copied  "
          f"({DATA_TRACKS} tracks × {SPT} sectors/track)")


# ═══════════════════════════════════════════════════════════════════════════════
# SC-DOS FILESYSTEM
# ═══════════════════════════════════════════════════════════════════════════════

class DirEntry:
    __slots__ = ("name","ext","cluster","attr","reserved","_slot")
    def __init__(self, raw: bytes = None, slot: int = 0):
        self._slot = slot
        if raw and len(raw) >= DIR_ENTRY_SIZE:
            self.name     = raw[0:8]
            self.ext      = raw[9:12]
            self.cluster  = raw[12]
            self.attr     = raw[13]
            self.reserved = raw[14:16]
        else:
            self.name = b"\xFF"*8; self.ext = b"\xFF"*3
            self.cluster = self.attr = 0xFF; self.reserved = b"\xFF\xFF"

    def is_unused(self):  return self.name[:1] == b"\xFF"
    def is_deleted(self): return self.name[:1] == b"\x00"
    def is_free(self):    return self.is_unused() or self.is_deleted()
    def is_valid(self):   return not self.is_free()
    def is_readonly(self):return bool(self.attr & 0x80)

    def filename(self) -> str:
        n = self.name.decode("ascii","replace").rstrip()
        e = self.ext.decode("ascii","replace").rstrip()
        return f"{n}.{e}" if e.strip() else n

    def type_str(self) -> str:
        base = ATTR_NAMES.get(self.attr & 0x7F,
                              f"0x{self.attr & 0x7F:02X}")
        return base

    def to_bytes(self) -> bytes:
        return (self.name[:8].ljust(8,b" ") + b"." +
                self.ext[:3].ljust(3,b" ") +
                bytes([self.cluster, self.attr]) + self.reserved[:2])


class SCDOSDisk:
    def __init__(self, img: DiskImage):
        self.img = img

    def _r(self, track, sec1): return self.img.read_sector(track, sec1)
    def _w(self, track, sec1, data): self.img.write_sector(track, sec1, data)

    # FAT
    def read_fat(self) -> bytearray:
        return bytearray(self._r(DIR_TRACK, FAT_SEC)[:TOTAL_CLUSTERS])

    def write_fat(self, fat: bytearray):
        buf = bytearray(SECTOR_SIZE)
        buf[:TOTAL_CLUSTERS] = fat[:TOTAL_CLUSTERS]
        for i in range(NUM_FAT_COPIES):
            self._w(DIR_TRACK, FAT_SEC + i, buf)

    # Directory
    def read_directory(self) -> list:
        entries = []
        for s in range(DIR_SECS):
            sec = self._r(DIR_TRACK, DIR_SEC_START + s)
            for off in range(0, SECTOR_SIZE, DIR_ENTRY_SIZE):
                slot = s*(SECTOR_SIZE//DIR_ENTRY_SIZE) + off//DIR_ENTRY_SIZE
                entries.append(DirEntry(sec[off:off+DIR_ENTRY_SIZE], slot=slot))
        return entries

    def write_directory(self, entries: list):
        bufs = [bytearray(SECTOR_SIZE) for _ in range(DIR_SECS)]
        for e in entries[:MAX_DIR_ENTRIES]:
            si  = e._slot // (SECTOR_SIZE // DIR_ENTRY_SIZE)
            off = (e._slot % (SECTOR_SIZE // DIR_ENTRY_SIZE)) * DIR_ENTRY_SIZE
            bufs[si][off:off+DIR_ENTRY_SIZE] = e.to_bytes()
        for s,b in enumerate(bufs):
            self._w(DIR_TRACK, DIR_SEC_START + s, b)

    # Cluster I/O
    def _cluster_ts(self, cluster):
        abs_s = cluster * CLUSTER_SECTS
        return abs_s // SPT, (abs_s % SPT) + 1

    def read_cluster(self, cluster) -> bytearray:
        track, sec1 = self._cluster_ts(cluster)
        return b"".join(self._r(track, sec1+s) for s in range(CLUSTER_SECTS))

    def write_cluster(self, cluster, data: bytes):
        track, sec1 = self._cluster_ts(cluster)
        for s in range(CLUSTER_SECTS):
            chunk = data[s*SECTOR_SIZE:(s+1)*SECTOR_SIZE]
            if len(chunk) < SECTOR_SIZE:
                chunk = chunk + bytes([0xE5]*(SECTOR_SIZE-len(chunk)))
            self._w(track, sec1+s, chunk)

    # FAT chain helpers
    def chain(self, start, fat) -> list:
        seen, c = [], start
        while 0 <= c < TOTAL_CLUSTERS:
            if c in seen: break
            seen.append(c)
            v = fat[c]
            if FAT_LAST_MIN <= v <= FAT_LAST_MAX: break
            if v in (FAT_FREE, FAT_RESERVED):     break
            c = v
        return seen

    def file_size(self, entry: DirEntry, fat: bytearray) -> int:
        ch = self.chain(entry.cluster, fat)
        if not ch: return 0
        last = fat[ch[-1]]
        sects = (last & 0x0F) if FAT_LAST_MIN <= last <= FAT_LAST_MAX else CLUSTER_SECTS
        return (len(ch)-1)*CLUSTER_SIZE + sects*SECTOR_SIZE

    def free_count(self, fat) -> int:
        return sum(1 for c in range(RESERVED_CLUSTERS, TOTAL_CLUSTERS)
                   if c not in DIR_FAT_CLUSTERS and fat[c] == FAT_FREE)

    def allocate(self, size, fat) -> list:
        need = max(1, (size + CLUSTER_SIZE - 1)//CLUSTER_SIZE)
        free = [c for c in range(RESERVED_CLUSTERS, TOTAL_CLUSTERS)
                if c not in DIR_FAT_CLUSTERS and fat[c] == FAT_FREE]
        if len(free) < need:
            raise RuntimeError(f"Disk full: need {need} clusters, {len(free)} free")
        return free[:need]

    def build_chain(self, clusters, size, fat):
        for i in range(len(clusters)-1):
            fat[clusters[i]] = clusters[i+1]
        last_b  = size - (len(clusters)-1)*CLUSTER_SIZE
        sects   = max(1, min(4, (last_b+SECTOR_SIZE-1)//SECTOR_SIZE))
        fat[clusters[-1]] = 0xC0 | sects

    def free_chain(self, start, fat):
        for c in self.chain(start, fat):
            fat[c] = FAT_FREE

    # Name helpers
    def _parse_name(self, filename: str):
        filename = filename.upper()
        n, _, e = filename.partition(".")
        return n[:8].ljust(8).encode("ascii"), e[:3].ljust(3).encode("ascii")

    def _find(self, entries, name_b, ext_b):
        return next((e for e in entries
                     if e.is_valid() and e.name==name_b and e.ext==ext_b), None)

    def _mirror(self):
        for s in range(1, SPT+1):
            self.img.write_sector(MIRROR_TRACK, s,
                                  self.img.read_sector(DIR_TRACK, s))

    def _auto_attr(self, name: str) -> int:
        ext = name.rsplit(".",1)[-1].upper() if "." in name else ""
        if ext in ("TXT","ASM","DOC","SUB","PRN","LIB","BAT","INI"): return 0x01
        if ext in ("COM","HEX","SYS","OBJ"):                         return 0x02
        return 0x00

    # ── format (init) ─────────────────────────────────────────────────────────
    def format(self):
        empty = bytearray(SECTOR_SIZE)
        for s in range(DIR_SECS):
            self._w(DIR_TRACK, DIR_SEC_START+s, empty)
        fat = bytearray([
            FAT_RESERVED if (c < RESERVED_CLUSTERS or c in DIR_FAT_CLUSTERS)
            else FAT_FREE
            for c in range(TOTAL_CLUSTERS)])
        self.write_fat(fat)
        self._mirror()

    # ══════════════════════════════════════════════════════════════════════════
    # COMMANDS
    # ══════════════════════════════════════════════════════════════════════════

    def _read_label(self) -> str:
        """Return the volume label string, or '' if disk is not bootable / label empty."""
        sec = self.img.read_sector(0, 1)
        if sec[:4] != BOOT_SIG:
            return ""
        return (sec[LABEL_OFFSET:LABEL_OFFSET + LABEL_SIZE]
                .rstrip(b"\x00\xff ").decode("ascii", "replace").strip())

    def cmd_dir(self, pattern: str = "*"):
        pat = re.compile(
            "^" + re.escape(pattern.upper()).replace(r"\*",".*").replace(r"\?",".") + "$")
        entries = self.read_directory()
        fat     = self.read_fat()
        files   = [e for e in entries if e.is_valid() and pat.match(e.filename())]

        print()
        label = self._read_label()
        if label:
            print(f"  Volume: {label}")
            print()
        print(f"  {'Name':<14} {'Size':>7}  {'Type':<8}  {'RO':>2}  {'Clst':>4}  Chain")
        print("  " + "─"*60)
        total_sz = 0
        for e in files:
            sz  = self.file_size(e, fat)
            ch  = self.chain(e.cluster, fat)
            ro  = "RO" if e.is_readonly() else ""
            ch_s = str(ch[0]) if len(ch)==1 else f"{ch[0]}→{ch[-1]}({len(ch)})"
            print(f"  {e.filename():<14} {sz:>7}  {e.type_str():<8}  {ro:>2}  "
                  f"{e.cluster:>4}  {ch_s}")
            total_sz += sz
        free = self.free_count(fat)
        print("  " + "─"*60)
        print(f"  {len(files)} file(s) — {total_sz:,} bytes used — {free} KB free\n")

    def cmd_info(self):
        img     = self.img
        entries = self.read_directory()
        fat     = self.read_fat()
        files   = [e for e in entries if e.is_valid()]
        free    = self.free_count(fat)
        boot    = self.img.read_sector(0, 1)
        is_boot = boot[:4] == BOOT_SIG
        title   = (boot[LABEL_OFFSET:LABEL_OFFSET+LABEL_SIZE]
                   .rstrip(b"\x00\xff ").decode("ascii","replace")
                   if is_boot else "")

        print()
        print(f"  Format    : {img.fmt_name}")
        print(f"  Geometry  : {img.geometry_str()}")
        enc = {0:"MFM",2:"FM"}.get(getattr(img,"encoding",0), "?")
        bps = getattr(img,"bitrate",250)
        rpm = getattr(img,"rpm",300)
        print(f"  Encoding  : {enc} @ {bps} kbps, {rpm} RPM")
        print()
        print(f"  Disk type : {'BOOT  — ' + title if is_boot else 'DATA (no SYS: signature)'}")
        print(f"  Files     : {len(files)}")
        print(f"  Free      : {free} KB ({free} clusters × 1 KB)")
        used = TOTAL_CLUSTERS - RESERVED_CLUSTERS - len(DIR_FAT_CLUSTERS) - free
        print(f"  Used      : {used} KB\n")

    def cmd_boot(self):
        sec = self.img.read_sector(0, 1)
        print()
        if sec[:4] == BOOT_SIG:
            title = sec[4:32].rstrip(b"\x00\xff").decode("ascii","replace")
            print(f"  BOOT DISK")
            print(f"  Signature : SYS:")
            print(f"  Title     : {title!r}")
            print(f"  Loader    : bytes [0x20..0xFF] → executed at FF20h")
        else:
            print(f"  DATA DISK (no SYS: signature)")
            print(f"  First 4 bytes: {sec[:4].hex(' ')}")
        print()
        print("  Track 0 Sector 1 raw:")
        _hexdump(sec)
        print()

    def cmd_fat(self, raw_hex=False):
        fat = self.read_fat()
        print()
        if raw_hex:
            _hexdump(bytes(fat), base=0)
        else:
            in_free_run = False
            for c in range(TOTAL_CLUSTERS):
                v = fat[c]
                if c < RESERVED_CLUSTERS: m = "reserved (system)"
                elif c in DIR_FAT_CLUSTERS: m = "reserved (dir/FAT)"
                elif v == FAT_FREE:       m = "free"
                elif FAT_LAST_MIN <= v <= FAT_LAST_MAX:
                    m = f"end-of-chain  ({v&0xF} sector(s) in last cluster)"
                elif v == FAT_RESERVED:   m = "reserved"
                else: m = f"→ cluster {v}"
                is_boring = (v == FAT_FREE and c >= RESERVED_CLUSTERS
                             and c not in DIR_FAT_CLUSTERS)
                if is_boring:
                    if not in_free_run: print("  ...")
                    in_free_run = True
                else:
                    in_free_run = False
                    print(f"  [{c:>3}]  0x{v:02X}  {m}")
        print()

    def cmd_map(self):
        fat = self.read_fat()
        print()
        print("  Legend: ## sys  -- dir/FAT  .. free  XX used")
        print(f"  {'':4}", end="")
        for col in range(16): print(f"{col:>2}", end=" ")
        print()
        print("  " + "─"*54)
        for row in range(0, TOTAL_CLUSTERS, 16):
            print(f"  {row:>3} |", end="")
            for c in range(row, min(row+16, TOTAL_CLUSTERS)):
                v = fat[c]
                if   c < RESERVED_CLUSTERS:    sym = "##"
                elif c in DIR_FAT_CLUSTERS:    sym = "--"
                elif v == FAT_FREE:            sym = ".."
                else:                          sym = "XX"
                print(sym, end=" ")
            print()
        free = self.free_count(fat)
        print(f"\n  {free} KB free of {TOTAL_CLUSTERS - RESERVED_CLUSTERS - len(DIR_FAT_CLUSTERS)} KB user space\n")

    def cmd_put(self, host_path: str, disk_name: str = None, attr: int = None):
        p = Path(host_path)
        if not p.exists(): raise FileNotFoundError(f"Host file not found: {host_path}")
        file_data = p.read_bytes()
        size      = len(file_data)

        if disk_name is None: disk_name = p.name
        disk_name = disk_name.upper()
        if attr is None: attr = self._auto_attr(disk_name)

        name_b, ext_b = self._parse_name(disk_name)
        entries = self.read_directory()
        fat     = self.read_fat()

        if self._find(entries, name_b, ext_b):
            raise FileExistsError(f"{disk_name} already exists (del it first)")

        slot_idx = next((i for i,e in enumerate(entries) if e.is_free()), None)
        if slot_idx is None: raise RuntimeError("Directory full")

        clusters = self.allocate(size, fat)
        self.build_chain(clusters, size, fat)
        self.write_fat(fat)

        offset = 0
        for c in clusters:
            self.write_cluster(c, file_data[offset:offset+CLUSTER_SIZE])
            offset += CLUSTER_SIZE

        e = DirEntry(slot=slot_idx)
        e.name = name_b; e.ext = ext_b
        e.cluster = clusters[0]; e.attr = attr
        e.reserved = b"\x00\x00"
        entries[slot_idx] = e
        self.write_directory(entries)
        self._mirror()

        chain_s = (str(clusters[0]) if len(clusters)==1
                   else f"{clusters[0]}→{clusters[-1]}")
        print(f"  [OK] {disk_name}  {size} bytes  "
              f"{len(clusters)} cluster(s) at {chain_s}")

    def cmd_get(self, disk_name: str, out_path: str = None):
        disk_name = disk_name.upper()
        entries = self.read_directory()
        fat     = self.read_fat()
        e = self._find(entries, *self._parse_name(disk_name))
        if e is None: raise FileNotFoundError(f"Not found: {disk_name}")
        data = bytearray()
        for c in self.chain(e.cluster, fat): data += self.read_cluster(c)
        data = data[:self.file_size(e, fat)]
        dest = out_path or disk_name
        Path(dest).write_bytes(data)
        print(f"  [OK] {disk_name}  →  {dest}  ({len(data)} bytes)")

    def cmd_del(self, disk_name: str):
        disk_name = disk_name.upper()
        entries = self.read_directory()
        fat     = self.read_fat()
        e = self._find(entries, *self._parse_name(disk_name))
        if e is None: raise FileNotFoundError(f"Not found: {disk_name}")
        self.free_chain(e.cluster, fat)
        self.write_fat(fat)
        e.name = b"\x00" + e.name[1:]
        self.write_directory(entries)
        self._mirror()
        print(f"  [OK] {disk_name} deleted")

    def cmd_rename(self, old: str, new: str):
        old = old.upper(); new = new.upper()
        on_b, oe_b = self._parse_name(old)
        nn_b, ne_b = self._parse_name(new)
        entries = self.read_directory()
        if self._find(entries, nn_b, ne_b):
            raise FileExistsError(f"{new} already exists")
        e = self._find(entries, on_b, oe_b)
        if e is None: raise FileNotFoundError(f"Not found: {old}")
        e.name = nn_b; e.ext = ne_b
        self.write_directory(entries)
        self._mirror()
        print(f"  [OK] {old} → {new}")

    def cmd_copyas(self, src_name: str, dst_name: str,
                   overwrite: bool = False, interactive: bool = True):
        src_name = src_name.upper()
        dst_name = dst_name.upper()

        if src_name == dst_name:
            raise ValueError(f"Source and destination must be different: {src_name}")

        entries = self.read_directory()
        fat     = self.read_fat()
        src_nb, src_eb = self._parse_name(src_name)
        dst_nb, dst_eb = self._parse_name(dst_name)

        src_e = self._find(entries, src_nb, src_eb)
        if src_e is None:
            raise FileNotFoundError(f"Not found: {src_name}")

        dst_e = self._find(entries, dst_nb, dst_eb)
        if dst_e is not None:
            if not overwrite:
                if interactive:
                    ans = input(f"  {dst_name} already exists. "
                                f"Overwrite? [y/N] ").strip().lower()
                    if ans != "y":
                        print("  Aborted.")
                        return
                else:
                    raise FileExistsError(
                        f"{dst_name} already exists (use -o / --overwrite)")
            # Free old clusters and mark entry as deleted
            self.free_chain(dst_e.cluster, fat)
            dst_e.name = b"\x00" + dst_e.name[1:]

        # Read source data
        src_chain = self.chain(src_e.cluster, fat)
        raw = bytearray()
        for c in src_chain:
            raw += self.read_cluster(c)
        size = self.file_size(src_e, fat)
        file_data = raw[:size]

        # Find a free slot (the deleted dst slot may be re-used)
        slot_idx = next((i for i, e in enumerate(entries) if e.is_free()), None)
        if slot_idx is None:
            raise RuntimeError("Directory full")

        # Allocate and write clusters for the copy
        clusters = self.allocate(size, fat)
        self.build_chain(clusters, size, fat)
        self.write_fat(fat)
        offset = 0
        for c in clusters:
            self.write_cluster(c, file_data[offset:offset + CLUSTER_SIZE])
            offset += CLUSTER_SIZE

        # Create destination directory entry (same attr as source)
        e = DirEntry(slot=slot_idx)
        e.name = dst_nb; e.ext = dst_eb
        e.cluster = clusters[0]; e.attr = src_e.attr
        e.reserved = b"\x00\x00"
        entries[slot_idx] = e
        self.write_directory(entries)
        self._mirror()

        chain_s = (str(clusters[0]) if len(clusters) == 1
                   else f"{clusters[0]}→{clusters[-1]}")
        print(f"  [OK] {src_name}  →  {dst_name}  "
              f"{size} bytes  {len(clusters)} cluster(s) at {chain_s}")

    def cmd_type(self, disk_name: str):
        disk_name = disk_name.upper()
        entries = self.read_directory()
        fat     = self.read_fat()
        e = self._find(entries, *self._parse_name(disk_name))
        if e is None: raise FileNotFoundError(f"Not found: {disk_name}")
        data = bytearray()
        for c in self.chain(e.cluster, fat): data += self.read_cluster(c)
        data = data[:self.file_size(e, fat)]
        print()
        print(data.decode("ascii","replace"))
        print()

    def cmd_hex(self, disk_name: str):
        disk_name = disk_name.upper()
        entries = self.read_directory()
        fat     = self.read_fat()
        e = self._find(entries, *self._parse_name(disk_name))
        if e is None: raise FileNotFoundError(f"Not found: {disk_name}")
        data = bytearray()
        for c in self.chain(e.cluster, fat): data += self.read_cluster(c)
        data = data[:self.file_size(e, fat)]
        print()
        _hexdump(data)
        print()

    def cmd_changelabel(self, label: str):
        if len(label) > LABEL_SIZE:
            raise ValueError(
                f"Label too long: {len(label)} chars (max {LABEL_SIZE})")
        sec = bytearray(self.img.read_sector(0, 1))
        if sec[:4] != BOOT_SIG:
            raise ValueError(
                "Not a boot disk (no SYS: signature) — use 'boot' to inspect, "
                "'init' to format")
        label_b = label.encode("ascii", errors="replace")
        # Pad with spaces to fill the field, then zero-terminate the remainder
        sec[LABEL_OFFSET:LABEL_OFFSET + LABEL_SIZE] = \
            label_b.ljust(LABEL_SIZE, b" ")
        self.img.write_sector(0, 1, sec)
        print(f"  [OK] Label: {label!r}")

    def cmd_init(self, confirm=True):
        if confirm:
            ans = input("  Erase all files? [y/N] ").strip().lower()
            if ans != "y": print("  Aborted."); return
        self.format()
        print("  [OK] Disk initialised with empty SC-DOS filesystem")

    def cmd_fsck(self, fix=False):
        fat     = self.read_fat()
        entries = self.read_directory()

        # Collect all clusters reachable from valid directory entries
        referenced = set()
        for e in entries:
            if e.is_valid():
                for c in self.chain(e.cluster, fat):
                    referenced.add(c)

        # Orphan: used in FAT, not a system/dir cluster, not referenced by any file
        orphans = []
        for c in range(TOTAL_CLUSTERS):
            if c < RESERVED_CLUSTERS:              continue
            if c in DIR_FAT_CLUSTERS:              continue
            v = fat[c]
            if v in (FAT_FREE, FAT_RESERVED):      continue
            if c not in referenced:
                orphans.append(c)

        print()
        if not orphans:
            print("  [OK] No orphan clusters found — FAT is consistent.")
            print()
            return

        # Group orphans into chains (find chain heads = not pointed to by any orphan)
        orphan_set  = set(orphans)
        pointed_to  = set()
        for c in orphans:
            v = fat[c]
            if 0 <= v < TOTAL_CLUSTERS:
                pointed_to.add(v)
        chain_heads = [c for c in orphans if c not in pointed_to]

        orphan_chains = []
        for head in chain_heads:
            ch, cur = [], head
            while cur in orphan_set:
                if cur in ch: break          # cycle guard
                ch.append(cur)
                v = fat[cur]
                if FAT_LAST_MIN <= v <= FAT_LAST_MAX: break
                if v not in orphan_set:      break
                cur = v
            orphan_chains.append(ch)

        print(f"  [!] {len(orphans)} orphan cluster(s) in {len(orphan_chains)} chain(s):")
        for ch in orphan_chains:
            size = len(ch) * CLUSTER_SIZE
            ch_s = (str(ch[0]) if len(ch) == 1
                    else f"{ch[0]}→{ch[-1]} ({len(ch)} clusters)")
            print(f"      {ch_s}  —  {size:,} bytes")

        if fix:
            for c in orphans:
                fat[c] = FAT_FREE
            self.write_fat(fat)
            self._mirror()
            print(f"\n  [OK] Freed {len(orphans)} cluster(s) "
                  f"({len(orphans)} KB recovered).")
        else:
            print(f"\n  Run 'fsck -f' to free these cluster(s).")
        print()


# ═══════════════════════════════════════════════════════════════════════════════
# UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

def _hexdump(data: bytes, base=0, width=16):
    for i in range(0, len(data), width):
        chunk = data[i:i+width]
        hex_  = " ".join(f"{b:02X}" for b in chunk)
        asc   = "".join(chr(b) if 0x20<=b<0x7F else "." for b in chunk)
        print(f"  {base+i:04X}  {hex_:<{width*3}}  {asc}")


MUTATING_CMDS = {"put","del","rename","copyas","changelabel","init","fsck",
                 "rm","erase","ren","mv"}

def _dispatch(disk: SCDOSDisk, args: list, path: Path,
              quiet=False, interactive=True) -> bool:
    """Execute command. Returns False to exit."""
    if not args: return True
    cmd = args[0].lower()

    if cmd in ("exit","quit","q"): return False
    elif cmd in ("dir","ls"):      disk.cmd_dir(args[1] if len(args)>1 else "*")
    elif cmd == "info":            disk.cmd_info()
    elif cmd == "boot":            disk.cmd_boot()
    elif cmd == "fat":
        disk.cmd_fat(raw_hex=len(args)>1 and args[1].lower()=="hex")
    elif cmd == "map":             disk.cmd_map()
    elif cmd in ("type","cat"):
        if len(args)<2: print("  Usage: type <name>"); return True
        disk.cmd_type(args[1])
    elif cmd in ("hex","hexdump"):
        if len(args)<2: print("  Usage: hex <name>"); return True
        disk.cmd_hex(args[1])
    elif cmd == "put":
        if len(args)<2: print("  Usage: put <host> [name] [-a ATTR]"); return True
        host=args[1]; dname=None; attr=None
        i=2
        while i < len(args):
            if args[i] in ("-a","--attr") and i+1<len(args):
                attr=int(args[i+1],0); i+=2
            else:
                dname=args[i]; i+=1
        disk.cmd_put(host, dname, attr)
    elif cmd == "get":
        if len(args)<2: print("  Usage: get <name> [outfile]"); return True
        disk.cmd_get(args[1], args[2] if len(args)>2 else None)
    elif cmd in ("del","rm","erase"):
        if len(args)<2: print("  Usage: del <name>"); return True
        disk.cmd_del(args[1])
    elif cmd in ("rename","ren","mv"):
        if len(args)<3: print("  Usage: rename <old> <new>"); return True
        disk.cmd_rename(args[1], args[2])
    elif cmd == "copyas":
        if len(args)<3: print("  Usage: copyas <src> <dst> [-o]"); return True
        overwrite = "-o" in args[3:] or "--overwrite" in args[3:]
        disk.cmd_copyas(args[1], args[2],
                        overwrite=overwrite, interactive=interactive)
    elif cmd == "changelabel":
        if len(args) < 2:
            print(f'  Usage: changelabel "Disk Label"  (max {LABEL_SIZE} chars)')
            return True
        disk.cmd_changelabel(args[1])
    elif cmd == "init":
        disk.cmd_init(confirm=True)
    elif cmd == "fsck":
        fix = len(args) > 1 and args[1] in ("-f", "--fix")
        disk.cmd_fsck(fix=fix)
    elif cmd == "convert":
        if len(args) < 2:
            print("  Usage: convert <output.[ds7|sf7|dsk]>"); return True
        try:
            convert_disk(path, Path(args[1]))
        except Exception as ex:
            print(f"  Error: {ex}")
    elif cmd in ("help","?","h"):
        print(__doc__)
    elif cmd in ("help2","h2"):
        print(__doc__); print(HELP_EXTENDED)
    else:
        print(f"  Unknown command '{cmd}'. Type 'help'.")
        return True

    # auto-save after mutations
    if cmd in MUTATING_CMDS and disk.img.dirty:
        disk.img.save(path)
        if not quiet:
            print(f"  (saved → {path.name})")

    return True


# ═══════════════════════════════════════════════════════════════════════════════
# INTERACTIVE SHELL
# ═══════════════════════════════════════════════════════════════════════════════

def interactive_shell(img: DiskImage, path: Path):
    disk  = SCDOSDisk(img)
    label = path.name
    try:
        import readline
        readline.parse_and_bind("tab: complete")
    except ImportError:
        pass

    fat   = disk.read_fat()
    free  = disk.free_count(fat)
    boot  = img.read_sector(0, 1)
    dtype = "BOOT" if boot[:4] == BOOT_SIG else "DATA"
    print(f"\n  ds7tool  |  {label}  [{img.fmt_name}]  {dtype}  {free} KB free")
    print("  Type 'help' for commands, 'exit' to quit.\n")

    while True:
        try:
            line = input(f"[{label}]> ").strip()
        except (EOFError, KeyboardInterrupt):
            print(); break
        if not line: continue
        try:
            args = shlex.split(line)
        except ValueError as ex:
            print(f"  Parse error: {ex}"); continue
        try:
            if not _dispatch(disk, args, path):
                break
        except Exception as ex:
            print(f"  Error: {ex}")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    # No args → interactive shell if stdin is a terminal, else show help
    if len(sys.argv) < 2:
        if sys.stdin.isatty():
            _interactive_no_disk()
        else:
            print(__doc__)
        return

    # Special flags — no disk path required
    if sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    if sys.argv[1] in ("-h2", "--help2"):
        print(__doc__)
        print(HELP_EXTENDED)
        return

    # Format conversion: ds7tool.py --convert <src> <dst>
    if sys.argv[1] == "--convert":
        if len(sys.argv) < 4:
            print("  Usage: ds7tool.py --convert <input> <output>")
            print("  Supported formats: .ds7  .sf7  .dsk")
            sys.exit(1)
        try:
            convert_disk(Path(sys.argv[2]), Path(sys.argv[3]))
        except Exception as ex:
            print(f"  Error: {ex}")
            sys.exit(1)
        return

    # Create new empty data disk: ds7tool.py --createdisk newdisk.ext
    if sys.argv[1] == "--createdisk":
        if len(sys.argv) < 3:
            print("  Usage: ds7tool.py --createdisk <new_disk.ext>")
            print("  Supported formats: .ds7  .sf7  .dsk")
            sys.exit(1)
        dst = Path(sys.argv[2])
        if dst.exists():
            print(f"  Error: {dst} already exists — will not overwrite")
            print("  Use 'init' on a mounted disk to reinitialise it.")
            sys.exit(1)
        ext = dst.suffix.lower()
        if ext == ".ds7":
            img = DS7Image.create_empty()
        elif ext in (".sf7", ".dsk"):
            img = FlatImage.create_empty()
        else:
            print(f"  Error: unknown extension '{ext}' — use .ds7, .sf7, or .dsk")
            sys.exit(1)
        disk = SCDOSDisk(img)
        disk.format()
        img.save(dst)
        fat  = disk.read_fat()
        free = disk.free_count(fat)
        print(f"  [OK] Created {dst}  [{img.fmt_name}]  data disk  {free} KB free")
        return

    path = Path(sys.argv[1])
    args = sys.argv[2:]

    # Create new disk: ds7tool.py newfile.ds7 init
    if args and args[0].lower() == "init" and not path.exists():
        ext = path.suffix.lower()
        if ext == ".ds7":
            img = DS7Image.create_empty()
        else:
            img = FlatImage.create_empty()
        disk = SCDOSDisk(img)
        disk.format()
        img.save(path)
        fat  = disk.read_fat()
        free = disk.free_count(fat)
        print(f"  [OK] Created {path}  ({img.fmt_name}, {free} KB free)")
        return

    try:
        img = load_disk(path)
    except Exception as ex:
        print(f"  Error: {ex}")
        sys.exit(1)

    if not args:
        # No command → interactive shell with disk mounted
        interactive_shell(img, path)
    else:
        # Command-line / batch mode
        disk = SCDOSDisk(img)
        try:
            _dispatch(disk, args, path, quiet=False, interactive=False)
        except Exception as ex:
            print(f"  Error: {ex}")
            sys.exit(1)


def _interactive_no_disk():
    """Interactive shell that starts without a disk; 'open' command mounts one."""
    try:
        import readline
        readline.parse_and_bind("tab: complete")
    except ImportError:
        pass

    print("\n  ds7tool  |  no disk mounted")
    print("  open <file>   mount a disk image (.ds7 / .sf7 / .dsk)")
    print("  help          full command list")
    print("  exit          quit\n")

    img = None; path = None; disk = None

    while True:
        prompt = f"[{path.name}]> " if path else "[no disk]> "
        try:
            line = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print(); break
        if not line: continue
        try:
            args = shlex.split(line)
        except ValueError as ex:
            print(f"  Parse error: {ex}"); continue

        cmd = args[0].lower()
        if cmd in ("exit","quit","q"):
            break
        elif cmd == "open":
            if len(args) < 2:
                print("  Usage: open <disk.ds7|.sf7|.dsk>"); continue
            p = Path(args[1])
            try:
                img  = load_disk(p)
                path = p
                disk = SCDOSDisk(img)
                fat  = disk.read_fat()
                free = disk.free_count(fat)
                boot = img.read_sector(0, 1)
                dtype = "BOOT" if boot[:4] == BOOT_SIG else "DATA"
                print(f"  Mounted {p.name}  [{img.fmt_name}]  {dtype}  {free} KB free")
            except Exception as ex:
                print(f"  Error: {ex}")
        elif disk is None:
            print("  No disk mounted. Use: open <file>")
        else:
            try:
                if not _dispatch(disk, args, path):
                    break
            except Exception as ex:
                print(f"  Error: {ex}")


if __name__ == "__main__":
    main()
