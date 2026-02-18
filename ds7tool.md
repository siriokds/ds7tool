# ds7tool.py

Gestore del filesystem SC-DOS per immagini disco del Sega SF-7000.
Permette di elencare, copiare, cancellare e ispezionare file direttamente
sull'immagine senza passare per l'emulatore, sia in modalità interattiva
che da riga di comando (batch/script).

Richiede Python 3.7+.  Nessuna dipendenza esterna.

---

## Formati supportati

| Estensione | Formato                    |
|------------|----------------------------|
| `.ds7`     | DS7 — nativo GearSF7000    |
| `.sf7`     | Raw flat — Sega SF-7000    |
| `.dsk`     | Raw flat o EDSK (Amstrad)  |

Il formato viene rilevato automaticamente all'apertura.

---

## Avvio

```
python ds7tool.py                             shell interattiva, nessun disco
python ds7tool.py disk.ds7                    shell interattiva, disco montato
python ds7tool.py disk.ds7 <comando> [args]   singolo comando (batch)
python ds7tool.py --createdisk nuovo.ds7      crea nuovo disco vuoto
python ds7tool.py --convert src.ds7 dst.sf7   converte formato
python ds7tool.py -h                          help comandi
python ds7tool.py -h2                         help con esempi
```

In modalità interattiva il disco viene salvato automaticamente dopo ogni
operazione di scrittura.  In modalità batch lo stesso salvataggio avviene
al termine del singolo comando.

---

## Flag speciali (solo riga di comando)

### `--createdisk <file.ext>`

Crea un nuovo file immagine con filesystem SC-DOS vuoto.
Il disco risultante è un **disco dati** (nessun header `SYS:`).
Termina con errore se il file esiste già.

```
python ds7tool.py --createdisk nuovo.ds7
python ds7tool.py --createdisk nuovo.sf7
python ds7tool.py --createdisk nuovo.dsk
```

### `--convert <sorgente> <destinazione>`

Converte un'immagine da un formato a un altro.
Il formato di destinazione viene scelto dall'estensione.

```
python ds7tool.py --convert game.ds7 game.sf7
python ds7tool.py --convert game.dsk game.ds7
```

---

## Comandi

### Ispezione

| Comando          | Descrizione                                                        |
|------------------|--------------------------------------------------------------------|
| `dir [pattern]`  | Elenca i file. Pattern wildcard: `*.BAS`, `GAME.*`. Se il disco è avviabile mostra la label in cima. |
| `info`           | Formato, geometria, numero file, spazio libero/usato               |
| `boot`           | Firma `SYS:`, label, dump hex del boot sector                      |
| `fat [hex]`      | FAT annotata; con `hex` dump grezzo                                |
| `map`            | Mappa visiva dei cluster                                           |

### Trasferimento file

| Comando                    | Descrizione                                              |
|----------------------------|----------------------------------------------------------|
| `put <host> [nome] [-a N]` | Copia un file dal PC al disco. Il nome disco è forzato maiuscolo. `-a 0` BAS, `-a 1` ASCII, `-a 2` HEX (auto se omesso). |
| `get <nome> [dest]`        | Estrae un file dal disco sul PC                          |

### Gestione directory

| Comando                    | Descrizione                                              |
|----------------------------|----------------------------------------------------------|
| `del <nome>`               | Cancella un file                                         |
| `rename <vecchio> <nuovo>` | Rinomina un file                                         |
| `copyas <src> <dst> [-o]`  | Copia un file sul disco con un nuovo nome. In modalità interattiva chiede conferma se la destinazione esiste; in batch serve `-o` per sovrascrivere. |

### Visualizzazione contenuto

| Comando       | Descrizione                          |
|---------------|--------------------------------------|
| `type <nome>` | Stampa il contenuto come testo ASCII |
| `hex <nome>`  | Dump esadecimale del contenuto       |

### Manutenzione

| Comando               | Descrizione                                                        |
|-----------------------|--------------------------------------------------------------------|
| `fsck [-f]`           | Cerca cluster orfani (usati nella FAT ma non raggiunti da nessun file). Con `-f` li libera. |
| `changelabel "label"` | Imposta l'etichetta del disco (solo dischi avviabili, max 28 caratteri). Stringa vuota `""` per cancellare. |
| `init`                | Azzera directory e FAT sul disco corrente                          |
| `convert <uscita>`    | Converte il disco montato in un altro formato                      |

### Shell interattiva

| Comando       | Descrizione                             |
|---------------|-----------------------------------------|
| `open <file>` | Monta un'immagine disco                 |
| `help`        | Elenco comandi                          |
| `help2`       | Elenco comandi con esempi               |
| `exit`        | Esce dalla shell                        |

---

## Esempi

### Creare un disco e popolarlo (script batch)

```bat
python ds7tool.py --createdisk DISK/mygame.ds7
python ds7tool.py DISK/mygame.ds7 put build/loader.bas  LOADER.BAS
python ds7tool.py DISK/mygame.ds7 put build/level1.hex  LEVEL1.HEX  -a 2
python ds7tool.py DISK/mygame.ds7 changelabel "My Game v1.0"
python ds7tool.py DISK/mygame.ds7 dir
```

### Estrarre file da un'immagine esistente

```bat
python ds7tool.py DISK/original.ds7 get LOADER.BAS ./estratti/
python ds7tool.py DISK/original.ds7 get LEVEL1.HEX  ./estratti/
```

### Convertire da EDSK/DSK a DS7

```bat
python ds7tool.py --convert DISK/game.dsk DISK/game.ds7
```

### Verificare e riparare la FAT

```bat
python ds7tool.py DISK/game.ds7 fsck        # solo report
python ds7tool.py DISK/game.ds7 fsck -f     # ripara
```

### Sessione interattiva

```
python ds7tool.py DISK/game.ds7

[game.ds7]> dir
[game.ds7]> get LOADER.BAS ./
[game.ds7]> put nuovo.bas NUOVO.BAS
[game.ds7]> copyas LOADER.BAS LOADER2.BAS
[game.ds7]> fsck
[game.ds7]> exit
```
