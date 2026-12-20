package hfxbackup {
    import flash.net.ObjectEncoding;
    import flash.utils.ByteArray;

    /**
     * Pure save-file format logic — no AIR / UI dependencies, so it can be
     * unit-tested headlessly (see tests/HFXFormatTest.as, run under
     * Ruffle) and reused by HFXBackup's export/import handlers.
     *
     * Format:  "HFXSAVE1" (8 bytes) + AMF3-encoded object graph
     * (normally SharedObject.getLocal("heroFighterX").data).
     *
     * Import also accepts the game's raw SharedObject (.sol) container —
     * see importAny/importSol. The save editor can emit either container,
     * and a file named ".hfxsave" is not proof of its contents, so the
     * importer sniffs the bytes instead of trusting the name.
     *
     * Import runs a structural AMF3 pre-validation (wellFormed) before
     * ByteArray.readObject. Rationale: readObject's decoder failures
     * surface as *uncatchable* VM errors in Ruffle (core/src/avm2/error.rs:
     * "RustError ... cannot be caught by ActionScript code"), so a crafted
     * file would abort the import handler past every try/catch. wellFormed
     * mirrors the AMF3 grammar of flash-lso (the parser behind Ruffle's
     * readObject) with reference-table bounds checks, strict UTF-8 checks
     * and a nesting-depth cap, so only structurally sound payloads ever
     * reach readObject. On Adobe AIR readObject's errors are catchable
     * anyway; the try/catch below remains as the second line of defence.
     */
    public class HFXFormat {
        public static const MAGIC:String = "HFXSAVE1";

        /** Encode save data into a full .hfxsave payload. */
        public static function exportPayload(data:Object):ByteArray {
            var ba:ByteArray = new ByteArray();
            ba.objectEncoding = ObjectEncoding.AMF3;
            ba.writeUTFBytes(MAGIC);
            ba.writeObject(data);
            ba.position = 0;
            return ba;
        }

        /**
         * Decode a .hfxsave payload. Returns null when the bytes are not a
         * valid HFX save (bad magic, malformed AMF3, or a payload whose
         * root is not an object). Throws only from code we do not own.
         */
        public static function importPayload(ba:ByteArray):Object {
            if (ba == null || ba.length < 8) {
                return null;
            }
            ba.position = 0;
            if (ba.readUTFBytes(8) != MAGIC) {
                return null;
            }
            if (!wellFormed(ba)) {
                return null;
            }
            ba.position = 8;
            var data:*;
            try {
                data = ba.readObject();
            } catch (err:Error) {
                return null;
            }
            if (data == null || data is Array || data is String ||
                data is Number || data is int || data is uint ||
                data is Boolean) {
                return null;
            }
            return data;
        }

        /**
         * Decode a save in EITHER supported container: our "HFXSAVE1"
         * wrapper or the game's raw SharedObject (.sol). Returns null when
         * the bytes are not a valid HFX save in either form.
         */
        public static function importAny(ba:ByteArray):Object {
            if (ba == null || ba.length < 2) {
                return null;
            }
            ba.position = 0;
            if (ba.length >= 8 && ba.readUTFBytes(8) == MAGIC) {
                ba.position = 0;
                return importPayload(ba);
            }
            ba.position = 0;
            if (ba.readUnsignedByte() == 0x00 &&
                ba.readUnsignedByte() == 0xBF) {
                ba.position = 0;
                return importSol(ba);
            }
            return null;
        }

        // Check the arrays indexed directly by the game. Full editor
        // validation and game-specific repairs remain in hfxsave.py.
        public static function isGameSave(data:Object):Boolean {
            if (data == null || !(data.act_reached is Number) ||
                data.act_reached !== int(data.act_reached) ||
                data.act_reached < 0 || data.act_reached > 40 ||
                !(data.pow_c is Array) ||
                !numbers(data.pow_c, Math.min(22, data.pow_c.length)) || !numbers(data.pow_lc, 22) ||
                !numbers(data.cards_num, 20) ||
                !(data.stages is Array) || data.stages.length < 40) {
                return false;
            }
            for (var i:int = 0; i < 40; i++) {
                if (!numbers(data.stages[i], 16)) {
                    return false;
                }
            }
            return true;
        }

        private static function numbers(values:*, n:int):Boolean {
            if (!(values is Array) || values.length < n) {
                return false;
            }
            for (var i:int = 0; i < n; i++) {
                if (!(values[i] is Number) || !isFinite(values[i])) {
                    return false;
                }
            }
            return true;
        }

        /**
         * Decode a raw .sol (LSO) file into its element map.
         *
         * Layout (mirrors the editor's decode_sol, which round-trips real
         * game saves byte-identically):
         *   00 BF | uint32 body+6 length | "TCSO" | 00 04 | 4 reserved zero
         *   bytes | uint16 name length | LSO name | 00 00 00 03
         *   then per element: U29 (byteLength<<1|1) | name | one AMF3 value
         *   | 0x00 separator.
         *
         * Every value is structurally pre-validated before readObject (same
         * uncatchable-Ruffle-error rationale as importPayload), with ONE
         * shared reference-table state across elements: a SOL is a single
         * AMF stream, so later elements may reference strings/objects
         * introduced by earlier ones. Returns null on any structural
         * problem — a rejected file must never reach the live save.
         */
        public static function importSol(ba:ByteArray):Object {
            if (ba == null || ba.length < 30) {
                return null;
            }
            var out:Object = {};
            try {
                ba.objectEncoding = ObjectEncoding.AMF3;
                ba.position = 0;
                if (ba.readUnsignedByte() != 0x00 ||
                    ba.readUnsignedByte() != 0xBF) {
                    return null;
                }
                if (ba.readUnsignedInt() != ba.length - 6) {
                    return null; // declared length must match the real file
                }
                if (ba.readUTFBytes(4) != "TCSO") {
                    return null;
                }
                if (ba.readUnsignedShort() != 4) {
                    return null; // 00 04: AMF3 container
                }
                if (ba.readUnsignedInt() != 0) {
                    return null; // reserved bytes
                }
                var nlen:int = ba.readUnsignedShort();
                if (ba.bytesAvailable < nlen + 4) {
                    return null;
                }
                ba.readUTFBytes(nlen); // LSO name: informational only
                if (ba.readUnsignedInt() != 3) {
                    return null; // 00 00 00 03 introduces the AMF3 body
                }
                var st:Object = {
                    nstr: 0, nobj: 0, ntrt: 0, depth: 0, ri: 0,
                    traits: new Array()
                };
                while (ba.bytesAvailable > 0) {
                    var nv:int = readU29(ba);
                    if (nv <= 0 || (nv & 1) == 0) {
                        return null; // inline, non-empty element name only
                    }
                    var nb:int = nv >> 1;
                    if (ba.bytesAvailable < nb) {
                        return null;
                    }
                    var key:String = ba.readUTFBytes(nb);
                    var pos:int = ba.position;
                    if (!walkValue(ba, st)) {
                        return null;
                    }
                    ba.position = pos;
                    out[key] = ba.readObject();
                    if (ba.bytesAvailable == 0) {
                        break; // tolerate a missing final separator
                    }
                    if (ba.readUnsignedByte() != 0x00) {
                        return null;
                    }
                }
            } catch (err:Error) {
                return null;
            }
            return out;
        }

        // ------------------------------------------------------------------
        // AMF3 structural validation
        //
        // Mirrors flash-lso/src/amf3/read.rs (the decoder behind Ruffle's
        // ByteArray.readObject) marker by marker, including its three
        // reference tables:
        //   - strings: every non-empty byte stream read through a string
        //     field (values, class aliases, member names, array keys,
        //     vector type names);
        //   - objects: every inline object/array/date/XML/ByteArray/
        //     vector/dictionary, assigned BEFORE its contents are parsed so
        //     self-references resolve;
        //   - traits: every inline class definition.
        // References are bounds-checked (stricter than flash-lso, which
        // tolerates dangling object references that would later fail
        // materialization). Depth is capped so crafted deeply-nested
        // payloads cannot exhaust the native stack inside readObject.
        // ------------------------------------------------------------------

        /** Maximum accepted nesting depth of the payload graph. */
        private static const MAX_DEPTH:int = 128;
        private static const LEN_ERR:int = -1;
        private static const LEN_REF:int = -2;

        /** True when one well-formed AMF3 element starts at ba.position. */
        private static function wellFormed(ba:ByteArray):Boolean {
            var st:Object = {
                nstr: 0, nobj: 0, ntrt: 0, depth: 0, ri: 0,
                traits: new Array()
            };
            return walkValue(ba, st) && ba.bytesAvailable == 0;
        }

        private static function need(ba:ByteArray, n:Number):Boolean {
            return Number(ba.bytesAvailable) >= n;
        }

        /** U29 exactly as flash-lso read_int (max 4 bytes); -1 at EOF. */
        private static function readU29(ba:ByteArray):int {
            var acc:int = 0;
            var v:int;
            for (var step:int = 0; step < 3; step++) {
                if (ba.bytesAvailable < 1) {
                    return -1;
                }
                v = ba.readUnsignedByte();
                acc = (acc << 7) | (v & 0x7F);
                if ((v & 0x80) == 0) {
                    return acc;
                }
            }
            if (ba.bytesAvailable < 1) {
                return -1;
            }
            // 4th byte contributes all 8 bits; 3*7+8 = 29 bits total, so
            // the result always fits a signed 32-bit int.
            v = ba.readUnsignedByte();
            return (acc << 8) | v;
        }

        /**
         * Read a length field (flash-lso read_length): U29 whose low bit
         * selects a table reference. Returns LEN_ERR on EOF or an
         * out-of-range reference, LEN_REF (index stored in st.ri) for a
         * valid reference, otherwise the inline size >= 0.
         * kind: 0 = string table, 1 = object table, 2 = trait table.
         */
        private static function readLen(ba:ByteArray, st:Object, kind:int):int {
            var v:int = readU29(ba);
            if (v < 0) {
                return LEN_ERR;
            }
            if ((v & 1) == 0) {
                var idx:int = v >> 1;
                var n:int = kind == 0 ? st.nstr
                            : kind == 1 ? st.nobj
                            : st.ntrt;
                if (idx >= n) {
                    return LEN_ERR;
                }
                st.ri = idx;
                return LEN_REF;
            }
            return v >> 1;
        }

        /** Consume `size` bytes as a (non-empty) string table entry. */
        private static function takeStr(ba:ByteArray, st:Object,
                                        size:int):Boolean {
            if (!need(ba, size)) {
                return false;
            }
            if (!readUtf8(ba, size)) {
                return false;
            }
            st.nstr++;
            return true;
        }

        /** Read one string field (value, alias, member name, key, type). */
        private static function walkStr(ba:ByteArray, st:Object):Boolean {
            var r:int = readLen(ba, st, 0);
            if (r == LEN_ERR) {
                return false;
            }
            if (r == LEN_REF || r == 0) {
                // reference already bounds-checked; empty strings are
                // never added to the table (flash-lso parse_byte_stream)
                return true;
            }
            return takeStr(ba, st, r);
        }

        /** Strict RFC 3629 UTF-8 over the next `len` bytes. */
        private static function readUtf8(ba:ByteArray, len:int):Boolean {
            var end:Number = Number(ba.position) + len;
            while (ba.position < end) {
                var c:int = ba.readUnsignedByte();
                if (c < 0x80) {
                    continue;
                }
                var extra:int;
                var lo:int;
                var hi:int;
                if (c >= 0xC2 && c <= 0xDF) {
                    extra = 1; lo = 0x80; hi = 0xBF;
                } else if (c == 0xE0) {
                    extra = 2; lo = 0xA0; hi = 0xBF;
                } else if (c >= 0xE1 && c <= 0xEC) {
                    extra = 2; lo = 0x80; hi = 0xBF;
                } else if (c == 0xED) {
                    extra = 2; lo = 0x80; hi = 0x9F;
                } else if (c >= 0xEE && c <= 0xEF) {
                    extra = 2; lo = 0x80; hi = 0xBF;
                } else if (c == 0xF0) {
                    extra = 3; lo = 0x90; hi = 0xBF;
                } else if (c >= 0xF1 && c <= 0xF3) {
                    extra = 3; lo = 0x80; hi = 0xBF;
                } else if (c == 0xF4) {
                    extra = 3; lo = 0x80; hi = 0x8F;
                } else {
                    return false; // bare continuation / overlong / >U+10FFFF
                }
                if (ba.position >= end) {
                    return false;
                }
                var c1:int = ba.readUnsignedByte();
                if (c1 < lo || c1 > hi) {
                    return false;
                }
                for (var i:int = 1; i < extra; i++) {
                    if (ba.position >= end) {
                        return false;
                    }
                    var cx:int = ba.readUnsignedByte();
                    if (cx < 0x80 || cx > 0xBF) {
                        return false;
                    }
                }
            }
            return true;
        }

        /** Walk one AMF3 element from ba.position. */
        private static function walkValue(ba:ByteArray, st:Object):Boolean {
            if (st.depth > MAX_DEPTH) {
                return false;
            }
            if (ba.bytesAvailable < 1) {
                return false;
            }
            var m:int = ba.readUnsignedByte();
            var r:int = 0;
            var i:int = 0;
            var ok:Boolean;
            switch (m) {
                case 0x00: // undefined
                case 0x01: // null
                case 0x02: // false
                case 0x03: // true
                    return true;
                case 0x04: // integer (U29, value unused here)
                    return readU29(ba) >= 0;
                case 0x05: // double
                    if (!need(ba, 8)) {
                        return false;
                    }
                    ba.position += 8;
                    return true;
                case 0x06: // string
                    return walkStr(ba, st);
                case 0x07: // XML (legacy)
                case 0x0B: // XML string
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, r)) {
                        return false;
                    }
                    return readUtf8(ba, r);
                case 0x08: // date (size field ignored, like flash-lso)
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, 8)) {
                        return false;
                    }
                    ba.position += 8;
                    return true;
                case 0x09: // array (strict or ECMA/associative)
                    return walkArray(ba, st);
                case 0x0A: // object
                    return walkObject(ba, st);
                case 0x0C: // ByteArray
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, r)) {
                        return false;
                    }
                    ba.position += r;
                    return true;
                case 0x0D: // Vector.<int>
                case 0x0E: // Vector.<uint>
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, Number(r) * 4 + 1)) {
                        return false;
                    }
                    ba.position += 1 + Number(r) * 4;
                    return true;
                case 0x0F: // Vector.<Number>
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, Number(r) * 8 + 1)) {
                        return false;
                    }
                    ba.position += 1 + Number(r) * 8;
                    return true;
                case 0x10: // Vector.<Object>
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, 1)) {
                        return false;
                    }
                    ba.position += 1; // fixed-length flag
                    if (!walkStr(ba, st)) { // element type name
                        return false;
                    }
                    for (i = 0; i < r; i++) {
                        st.depth++;
                        ok = walkValue(ba, st);
                        st.depth--;
                        if (!ok) {
                            return false;
                        }
                    }
                    return true;
                case 0x11: // Dictionary
                    r = readLen(ba, st, 1);
                    if (r == LEN_ERR) {
                        return false;
                    }
                    if (r == LEN_REF) {
                        return true;
                    }
                    st.nobj++;
                    if (!need(ba, 1 + Number(r) * 2)) {
                        return false;
                    }
                    ba.position += 1; // weak-keys flag
                    for (i = 0; i < r * 2; i++) {
                        st.depth++;
                        ok = walkValue(ba, st);
                        st.depth--;
                        if (!ok) {
                            return false;
                        }
                    }
                    return true;
                default:
                    return false; // unsupported marker (flash-lso errors)
            }
        }

        /** Array marker (0x09): reference-or-size, assoc section, dense. */
        private static function walkArray(ba:ByteArray, st:Object):Boolean {
            var r:int = readLen(ba, st, 1);
            if (r == LEN_ERR) {
                return false;
            }
            if (r == LEN_REF) {
                return true;
            }
            var count:int = r;
            st.nobj++;
            // flash-lso OOM guard: dense count cannot exceed input size
            if (Number(ba.bytesAvailable) < count) {
                return false;
            }
            var kr:int = readLen(ba, st, 0); // first associative key
            if (kr == LEN_ERR) {
                return false;
            }
            var ok:Boolean;
            var i:int;
            if (kr == LEN_REF || kr > 0) {
                // associative section: (key, value)* ended by an empty key
                for (;;) {
                    if (kr > 0 && !takeStr(ba, st, kr)) {
                        return false;
                    }
                    st.depth++;
                    ok = walkValue(ba, st);
                    st.depth--;
                    if (!ok) {
                        return false;
                    }
                    kr = readLen(ba, st, 0);
                    if (kr == LEN_ERR) {
                        return false;
                    }
                    if (kr == 0) {
                        break;
                    }
                }
            }
            for (i = 0; i < count; i++) {
                st.depth++;
                ok = walkValue(ba, st);
                st.depth--;
                if (!ok) {
                    return false;
                }
            }
            return true;
        }

        /**
         * Object marker (0x0A): one packed U29 header — bit0 inline
         * object, bit1 inline traits (else trait reference), bits2-3
         * encoding (bit0 external, bit1 dynamic), bits4+ sealed count.
         */
        private static function walkObject(ba:ByteArray, st:Object):Boolean {
            var h:int = readU29(ba);
            if (h < 0) {
                return false;
            }
            if ((h & 1) == 0) {
                return (h >> 1) < st.nobj; // object table reference
            }
            st.nobj++; // id assigned before parsing (self-references)
            var cls:int = h >> 1;
            var def:Object;
            var ti:int;
            var s:int;
            if ((cls & 1) == 0) {
                ti = cls >> 1; // trait table reference
                if (ti >= st.ntrt) {
                    return false;
                }
                def = st.traits[ti];
            } else {
                var cbody:int = cls >> 1;
                if (!walkStr(ba, st)) { // class alias
                    return false;
                }
                var enc:int = cbody & 3;
                var sealed:int = cbody >> 2;
                if ((enc & 1) != 0) {
                    // externalizable: flash-lso has no decoder registered
                    // for ByteArray.readObject, so this always errors
                    return false;
                }
                def = { sc: sealed, dyn: (enc & 2) != 0 };
                for (s = 0; s < sealed; s++) {
                    if (!walkStr(ba, st)) { // sealed member names
                        return false;
                    }
                }
                st.traits.push(def);
                st.ntrt++;
            }
            var i:int;
            var ok:Boolean;
            for (i = 0; i < def.sc; i++) {
                st.depth++;
                ok = walkValue(ba, st);
                st.depth--;
                if (!ok) {
                    return false;
                }
            }
            if (def.dyn) {
                for (;;) {
                    var nr:int = readLen(ba, st, 0); // dynamic member name
                    if (nr == LEN_ERR) {
                        return false;
                    }
                    if (nr == 0) {
                        break; // empty name terminates the section
                    }
                    if (nr > 0 && !takeStr(ba, st, nr)) {
                        return false;
                    }
                    st.depth++;
                    ok = walkValue(ba, st);
                    st.depth--;
                    if (!ok) {
                        return false;
                    }
                }
            }
            return true;
        }
    }
}
