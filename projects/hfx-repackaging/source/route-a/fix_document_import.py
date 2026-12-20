#!/usr/bin/env python3
"""Build a test APK from the published Route A r11. Only classes.dex changes."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

import patch_apk


R11_SHA256 = "c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4"
AIR_UTILS = Path("smali/com/adobe/air/AIRFileUtils.smali")

# In r11 OpenFile, v2 is the mode, v7 is the input URI, v10 is null.
# A single-document grant authorizes that exact URI. Slashes and colons in
# an opaque document ID do not imply access to another document.
# Enter the existing descriptor-open block with the same URI (v14) and
# error return (p1) as AIR. Leave the tree, file and write paths alone.
READ_DOCUMENT = """\
    const-string v11, "r"
    invoke-virtual {v11, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v11
    if-eqz v11, :air_original
    const-string v11, "content://"
    invoke-virtual {v7, v11}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v11
    if-eqz v11, :air_original
    invoke-static {v7}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;
    move-result-object v14
    invoke-virtual {v14}, Landroid/net/Uri;->getEncodedPath()Ljava/lang/String;
    move-result-object v11
    if-eqz v11, :air_original
    const-string v12, "/document/"
    invoke-virtual {v11, v12}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v11
    if-eqz v11, :air_original
    move-object/from16 p1, v10
    goto/16 :cond_4

    :air_original
"""


def patch_open_file(source: str) -> str:
    start = source.index(".method public OpenFile(")
    end = source.index(".end method", start)
    method = source[start:end]
    entry = "    :try_start_0\n"
    target = "    :cond_4\n    iget-object v0, v1, Lcom/adobe/air/AIRFileUtils;->m_ctx:"
    if (
        method.count(entry) != 1
        or method.count(target) != 1
        or "->openFileDescriptor(" not in method.split(target)[1].split(":goto_7")[0]
        or ":air_original" in method
    ):
        raise ValueError("unexpected AIR OpenFile layout, expected r11 and Apktool 2.12.1")
    return source[:start] + method.replace(entry, entry + READ_DOCUMENT) + source[end:]


def verify_methods(original: Path, rebuilt: Path) -> None:
    """Check the disassembled methods, ignoring DEX field default serialization."""
    def methods(root):
        for path in (root / "smali").rglob("*.smali"):
            for match in re.finditer(r"^\.method (.*?)\n(.*?)^\.end method", path.read_text(), re.M | re.S):
                yield (path.relative_to(root), match[1]), hashlib.sha256(match[2].encode()).digest()

    before, after = dict(methods(original)), dict(methods(rebuilt))
    if before.keys() != after.keys():
        raise ValueError("DEX method set changed")
    changed = [key for key in before if before[key] != after[key]]
    if len(changed) != 1 or changed[0][0] != AIR_UTILS or not changed[0][1].startswith("public OpenFile("):
        raise ValueError(f"unexpected DEX method changes: {changed[:5]}")
    print(f"Verified {len(before)} methods. Only AIRFileUtils.OpenFile changed.")


def verify_contents(src: Path, result: Path) -> None:
    def payload(z):
        return {i.filename: i.compress_type for i in z.infolist()
                if not patch_apk._is_stale_signature(i.filename)}

    with zipfile.ZipFile(src) as a, zipfile.ZipFile(result) as b:
        if b.testzip() is not None:
            raise ValueError("APK CRC failure")
        entries = payload(a)
        if entries != payload(b):
            raise ValueError("APK members or compression methods changed")
        changed = {name for name in entries if a.read(name) != b.read(name)}
        if changed != {"classes.dex"}:
            raise ValueError(f"unexpected changed members: {changed}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--apktool", type=Path, required=True, help="Apktool 2.12.1 jar")
    parser.add_argument("--out-dir", type=Path, default=Path("build/document-import"))
    args = parser.parse_args()
    if hashlib.sha256(args.apk.read_bytes()).hexdigest() != R11_SHA256:
        parser.error("expected the unmodified HeroFighterX_RouteA-test-r11.apk")
    patch_apk.verify_tools()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    result = args.out_dir / "HeroFighterX_RouteA-r11-document-import.apk"
    tool = ["java", "-jar", args.apktool]
    with tempfile.TemporaryDirectory(dir=args.out_dir) as tmp:
        work = Path(tmp)
        decoded = work / "decoded"
        subprocess.run(tool + ["d", "-r", "--no-assets", args.apk, "-o", decoded], check=True)
        utils = decoded / AIR_UTILS
        original = utils.read_text()
        utils.write_text(patch_open_file(original))
        rebuilt = work / "rebuilt.apk"
        subprocess.run(tool + ["b", decoded, "-o", rebuilt], check=True)
        with zipfile.ZipFile(rebuilt) as z:
            dex = z.read("classes.dex")
        unsigned = work / "unsigned.apk"
        patch_apk.rebuild_zip(str(args.apk), "classes.dex", dex, str(unsigned))
        key = str(args.out_dir / "testkey.jks")
        patch_apk.ensure_keystore(key)
        signed = work / "signed.apk"
        print(patch_apk.align_and_sign(str(unsigned), str(signed), key))
        verify_contents(args.apk, signed)
        utils.write_text(original)
        check = work / "check"
        subprocess.run(tool + ["d", "-r", "--no-assets", signed, "-o", check], check=True)
        verify_methods(decoded, check)
        signed.replace(result)
    print(hashlib.sha256(result.read_bytes()).hexdigest(), result)


if __name__ == "__main__":
    main()
