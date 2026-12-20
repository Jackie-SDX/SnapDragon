# Hero Fighter X save editor

[HFX repackaging guide](../hfx-repackaging/README.md) · [Sample text](saves/HeroFighterX-Level50.txt) · [Release notes](../hfx-repackaging/docs/Release-notes.md)

`hfxsave.py` reads the game’s raw Flash SharedObject files (`.sol`) and exported backups (`.hfxsave`). It converts either format to annotated UTF-8 text, checks edits and writes a new binary save. The editor works offline with the Python standard library. It was tested with Python 3.12.

## Edit a save in five steps

1. Keep the original export somewhere safe. Put **a copy** called `backup.hfxsave` beside `hfxsave.py`. Open a terminal in this `hfx-save-editor` folder. On Windows you can use `py -3` wherever the examples use `python3`.
2. Check the file and create `backup.txt`.

   ```sh
   python3 hfxsave.py verify backup.hfxsave
   python3 hfxsave.py decode backup.hfxsave
   ```

3. Edit `backup.txt` in a plain text editor and save it as UTF-8. For a first edit, find card ID 17 and change its comment from `500 owned` to `550 owned` if you are using the sample. Keep the baseline lines intact.
4. Preview the changes, then write the save. Read the proposed repairs before running the second command.

   ```sh
   python3 hfxsave.py encode backup.txt --dry-run
   python3 hfxsave.py encode backup.txt
   ```

5. With the original copy still present, the first new save is `backup(1).hfxsave`. Check the new file and compare progress before importing it through **Options → Import Save**.

   ```sh
   python3 hfxsave.py verify "backup(1).hfxsave"
   python3 hfxsave.py progress-diff backup.hfxsave "backup(1).hfxsave"
   ```

**Use the filenames printed by the editor.** If `backup.txt` already exists, decoding creates `backup(1).txt`. Encoding follows the same rule for binary files. Quotation marks protect parentheses and spaces in shell commands.

## Make edits by name

These examples are independent. Each starts from the same `backup.txt`. Combine options in one command for a single edited save, or decode the newest output before making a second round of changes.

```sh
python3 hfxsave.py encode backup.txt --set-hero Lucas=50 --set-hero Raye=25 --set-card 17=550
python3 hfxsave.py encode backup.txt --finish-tutorial
python3 hfxsave.py encode backup.txt --complete-through-act 3
python3 hfxsave.py stage-plan 5:battle:3
python3 hfxsave.py encode backup.txt --complete-through-battle 5:3
python3 hfxsave.py encode backup.txt --complete-through-stage 5:story:1
```

| Option | Effect |
| --- | --- |
| `--set-hero NAME=LEVEL` | Uses the name printed beside the hero in the text. Names ignore case. Repeat for different heroes. A level of 0 requests a lock, subject to the game’s starting and tutorial grants. |
| `--set-card ID=COUNT` | Sets the number owned. IDs run from 0 to 19. Counts must be nonnegative whole numbers. Repeat for different cards. |
| `--finish-tutorial` | Sets the intro and tutorial flags without requesting story advancement. Lucas is available from the start. Finishing the tutorial also grants Drew and Shawn. |
| `--complete-through-act N` | Advances through at least N story acts. Valid values are 0 to 7. Positive targets finish the tutorial too. A lower target leaves later progress in place. |
| `--complete-through-battle A:B` | Clears battle B of act A, including prerequisites, earlier acts and tutorial flags. |
| `--complete-through-stage A:MODE:R` | Clears round R and its dependencies. Use `stage-plan` first to see which rounds will change. |

Hero edits do not imply a story milestone. The game chooses many rewards from eligible heroes by star tier. The editor reports those opportunities and leaves the random choice to the game.

## Understand the text

### Heroes and cards

The arrays use a fixed order. Preserve the row labels and the lines beginning with `# HFX hero baseline` and `# HFX card baseline`. These lines store the original values used to distinguish deliberate edits from unchanged comments.

```text
50000,  # hero 1 (lucas): level 50
500,  # card id 17: 500 owned
```

The two lines above come from separate arrays. Edit either a number or its named comment on the original line. The editor applies the changed side. If both sides change and disagree, normal encoding keeps the higher valid value. Strict mode rejects the conflict. Explicit named options apply after the comments are read. Decode the new binary to refresh the annotations and baselines.

- **`pow_c`** stores level progress in thousandths. Level 50 is `50000`. Slots 1–22 correspond to heroes. Spare slots are reserved. Use `level 50` or `locked` in a named comment. For clarity use `--set-hero` for whole levels, since a newly typed small positive integer in an annotated row can be interpreted as a whole level. Existing raw XP remainders are preserved when left alone.
- **`pow_lc`** stores level caps. Encoding raises a finite cap if required by a level edit. A cap of 255 represents an uncapped hero. Changing the cap alone does not unlock a hero. High levels are preserved, with a warning at level 105 and above. Storage limits do not establish playable limits.
- **`cards_num`** stores card ownership. Changing a count leaves deck capacity alone.
- **`gem` and `ham`** must agree. Edit `gem` and review the proposed change to `ham` in a dry run. The game derives the displayed amount from `ham` on load.

### Story and Training

The save reserves 40 rows of 16 counters. Only the first seven rows represent playable story acts. Keep `act_reached` between 0 and 7. A count of 7 means all seven acts are complete.

| Column | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mode | tutorial | duel | mission | story | battle | tournament | vs | training |

Use one-based act and round numbers in commands. Mode names come from the table. Some acts have no rounds in a given mode. The editor checks the selected round against the game’s stage table.

In the raw matrix, 0 means locked and 1 means the first round is available. Clearing round N normally stores N + 1. For example, act 5 battle 3 uses row 4, column 4 and a value of 4. Completed earlier acts use 17 in every cell. A single 17 is insufficient to infer a whole completed act.

- By default, encoding fills prerequisites for recognized stage counters.
- `--infer-completed-acts` also treats a full row of sixteen 17s as a completed act. Reserved rows cannot raise the act count.
- `--no-progress-inference` disables automatic prerequisite inference. Explicit targets and consistency repairs still apply.
- `--infer-battle-progress` requests stricter checks of stage counters during inference. The legacy `--battle-column` option accepts only column 4 with a battle target or battle inference.

### Format and preservation

Keep quoted field names, array order and value types. Trailing commas and ordinary `#` comments are allowed. The text supports integers, floating-point values, strings, booleans, `null`, `undefined`, `date(epochMilliseconds)`, `bytes("base64")` and `array({named properties}, [indexed values])`. Dates and byte strings keep their underlying AMF3 types.

The editor restores numeric properties in sparse hero, cap and card arrays to their indexed slots. Missing trailing hero levels represent locked or spare slots. The optional fields `ann`, `iha`, `current_lang` and `music_on` can be absent. Leave unknown fields, account metadata and caches unchanged. Save files and decoded text may contain personal data.

A successful round trip preserves supported values. The byte layout can differ when the original uses shared references. The writer emits inline values. It rejects cyclic structures and unsupported AMF3 types, including XML, vectors, dictionaries and sealed or externalizable classes.

## Inspect, convert and recover

| Command or option | When to use it |
| --- | --- |
| `info backup.hfxsave` | Inspect field names, types and a brief value summary without writing anything. |
| `verify backup.hfxsave` | Check the structure, filename and decoded values after a binary round trip. An unsafe act count returns a failure status. Some consistency warnings are advisory. |
| `decode backup.hfxsave --stdout` | Print the text to the terminal. `--no-notes` omits the per-field notes. |
| `encode backup.txt --format sol` | Convert to a raw SharedObject. `--name` overrides its internal name. Keep `heroFighterX` for this game. |
| `encode backup.txt --format hfxsave` | Write a wrapped backup from either input format. Renaming a binary file alone leaves the container unchanged. |
| `encode backup.txt --strict` | Stop before writing if the file needs consistency repairs or contains conflicting edits. |
| `progress-diff BEFORE AFTER` | Compare selected progression fields, stage cells, hero levels, caps and card counts between two binary saves. |
| `--output PATH` | Choose a destination for decode or encode. An explicit binary extension can select the format. A conflicting `--format` is rejected. |
| `--overwrite` | Replace an existing destination after saving it as `.bak`, then `.bak.1` and so on. The input file remains protected. |

Without a format override, the editor uses the recognized output suffix, then the source header, then `.hfxsave`. Keep the header to preserve the original format. Encoding reads its own output back and checks the values before writing.

**Repairing a legacy Training save** follows the five-step workflow above. Leave the text unchanged. If verification reports an unsafe act count, normal encoding clamps it to the supported range. Check the dry run for other repairs. The corrected sample in this package needed only the change from 40 to 7. A zero-byte file or missing binary data requires a separate backup.

For the full command syntax and the bundled regression tests, run the following from the extracted `hfx-save-editor` directory. Keep the `saves` folder in place for the tests.

```sh
python3 hfxsave.py --help
python3 hfxsave.py encode --help
python3 test_hfxsave.py
```
