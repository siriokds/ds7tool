# ds7tool.py

SC-DOS filesystem manager for Sega SF-7000 disk images.  Lets you list,
copy, delete and inspect files directly inside a disk image without going
through the emulator, in both interactive and command-line (batch/script)
mode.

Requires Python 3.7+.  No external dependencies.

---

## Supported formats

| Extension | Format                     |
|-----------|----------------------------|
| `.ds7`    | DS7 — GearSF7000 native    |
| `.sf7`    | Flat raw — Sega SF-7000    |
| `.dsk`    | Flat raw or EDSK (Amstrad) |

The format is detected automatically on open.

---

## Invocation

```
python ds7tool.py                             interactive shell, no disk
python ds7tool.py disk.ds7                    interactive shell, disk mounted
python ds7tool.py disk.ds7 <command> [args]   single command (batch)
python ds7tool.py --createdisk new.ds7        create new empty disk image
python ds7tool.py --convert src.ds7 dst.sf7   convert image format
python ds7tool.py -h                          command list
python ds7tool.py -h2                         command list with examples
```

After every write operation the disk image is saved automatically, both in
interactive and batch mode.

---

## Special flags (command line only)

### `--createdisk <file.ext>`

Creates a new disk image file with an empty SC-DOS filesystem.
The resulting disk is a **data disk** (no `SYS:` boot header).
Fails if the file already exists.

```
python ds7tool.py --createdisk new.ds7
python ds7tool.py --createdisk new.sf7
python ds7tool.py --createdisk new.dsk
```

### `--convert <source> <destination>`

Converts a disk image from one format to another.
The destination format is determined by the file extension.

```
python ds7tool.py --convert game.ds7 game.sf7
python ds7tool.py --convert game.dsk game.ds7
```

---

## Commands

### Inspection

| Command          | Description                                                        |
|------------------|--------------------------------------------------------------------|
| `dir [pattern]`  | List files. Wildcard pattern: `*.BAS`, `GAME.*`. Shows the volume label at the top if the disk is bootable. |
| `info`           | Format, geometry, file count, free/used space                      |
| `boot`           | `SYS:` signature, label, hex dump of the boot sector              |
| `fat [hex]`      | Annotated FAT table; `hex` for raw hex dump                        |
| `map`            | Visual cluster map                                                 |

### File transfer

| Command                    | Description                                              |
|----------------------------|----------------------------------------------------------|
| `put <host> [name] [-a N]` | Copy a file from the host PC to the disk. The disk name is forced to uppercase. `-a 0` BAS, `-a 1` ASCII, `-a 2` HEX (auto-detected from extension if omitted). |
| `get <name> [dest]`        | Extract a file from the disk to the host PC              |

### Directory management

| Command                    | Description                                              |
|----------------------------|----------------------------------------------------------|
| `del <name>`               | Delete a file                                            |
| `rename <old> <new>`       | Rename a file                                            |
| `copyas <src> <dst> [-o]`  | Copy a file on the disk to a new name. In interactive mode prompts for confirmation if the destination already exists; in batch mode `-o` / `--overwrite` is required. |

### File content

| Command       | Description                     |
|---------------|---------------------------------|
| `type <name>` | Print file content as ASCII text |
| `hex <name>`  | Hex dump of file content         |

### Maintenance

| Command               | Description                                                        |
|-----------------------|--------------------------------------------------------------------|
| `fsck [-f]`           | Find orphan clusters (marked used in the FAT but not reachable from any file). `-f` frees them. |
| `changelabel "label"` | Set the disk volume label (boot disks only, max 28 chars). Pass `""` to clear. |
| `init`                | Wipe the directory and FAT on the mounted disk                     |
| `convert <output>`    | Convert the currently mounted disk to a different format           |

### Interactive shell only

| Command       | Description                  |
|---------------|------------------------------|
| `open <file>` | Mount a disk image           |
| `help`        | Command list                 |
| `help2`       | Command list with examples   |
| `exit`        | Quit the shell               |

---

## Examples

### Create a disk and populate it (batch script)

```bat
python ds7tool.py --createdisk DISK/mygame.ds7
python ds7tool.py DISK/mygame.ds7 put build/loader.bas  LOADER.BAS
python ds7tool.py DISK/mygame.ds7 put build/level1.hex  LEVEL1.HEX  -a 2
python ds7tool.py DISK/mygame.ds7 changelabel "My Game v1.0"
python ds7tool.py DISK/mygame.ds7 dir
```

### Extract files from an existing image

```bat
python ds7tool.py DISK/original.ds7 get LOADER.BAS ./extracted/
python ds7tool.py DISK/original.ds7 get LEVEL1.HEX  ./extracted/
```

### Convert EDSK / DSK to DS7

```bat
python ds7tool.py --convert DISK/game.dsk DISK/game.ds7
```

### Check and repair the FAT

```bat
python ds7tool.py DISK/game.ds7 fsck        # report only
python ds7tool.py DISK/game.ds7 fsck -f     # repair
```

### Interactive session

```
python ds7tool.py DISK/game.ds7

[game.ds7]> dir
[game.ds7]> get LOADER.BAS ./
[game.ds7]> put new.bas NEW.BAS
[game.ds7]> copyas LOADER.BAS BACKUP.BAS
[game.ds7]> fsck
[game.ds7]> exit
```
