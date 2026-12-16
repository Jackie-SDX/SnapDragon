#!/usr/bin/env python3
"""Transform decompiled HFX sources: ANE type neutralization + save export/import feature."""
import re, sys, shutil, os

SRC = '/tmp/opencode/hfx/swfsrc'
DST = '/tmp/opencode/hfx/swfmod'

def split_strings(line):
    """Split line into segments: (is_code, text)."""
    segs = []
    cur = ''
    in_str = None  # '"' or "'"
    i = 0
    while i < len(line):
        ch = line[i]
        if in_str:
            if ch == '\\' and i + 1 < len(line):
                cur += line[i:i+2]
                i += 2
                continue
            if ch == in_str:
                segs.append((False, cur + ch))
                cur = ''
                in_str = None
                i += 1
                continue
            cur += ch
            i += 1
        else:
            if ch in ('"', "'"):
                if cur:
                    segs.append((True, cur))
                cur = ch
                in_str = ch
                i += 1
            else:
                cur += ch
                i += 1
    if cur:
        segs.append((in_str is None, cur))
    return segs

def replace_in_code(line, pattern, repl):
    """Apply regex replacement only outside string literals."""
    segs = split_strings(line)
    out = []
    for is_code, text in segs:
        out.append(re.sub(pattern, repl, text) if is_code else text)
    return ''.join(out)

def count_token_outside_strings(text, token_re):
    n = 0
    for line in text.split('\n'):
        for is_code, seg in split_strings(line):
            if is_code:
                n += len(re.findall(token_re, seg))
    return n

# ---------------------------------------------------------------- MainTimeline
mt_path = os.path.join(DST, 'scripts/HeroFighterX_fla/MainTimeline.as')
mt = open(mt_path, encoding='utf8').read()
orig_mt = mt

# E1: ANE instance declarations -> untyped
for decl in ['public var chartboost:Chartboost;', 'public var AdColony:AirAdColony;', 'public var socialUI:SocialUI;']:
    assert mt.count(decl) == 1, decl
    mt = mt.replace(decl, decl.split(':')[0] + ':*;')

# E2: closure parameter types -> untyped
n = mt.count('param2:CBLoadError')
assert n == 4, n
mt = mt.replace('param2:CBLoadError', 'param2:*')
assert mt.count('param2:CBClickError') == 1
mt = mt.replace('param2:CBClickError', 'param2:*')

# E3: `new ANEClass(...)` -> temp-var dynamic construction
cnt = [0]
def new_social(m):
    cnt[0] += 1
    ind = m.group(1)
    const = m.group(2)
    return (f'{ind}var _aneT{cnt[0]}:* = G.aneCls("com.adobe.ane.social.SocialUI");\n'
            f'{ind}this.socialUI = new _aneT{cnt[0]}(G.aneCls("com.adobe.ane.social.SocialServiceType").{const});')
mt, k1 = re.subn(r'([ \t]*)this\.socialUI = new SocialUI\(SocialServiceType\.(TWITTER|FACEBOOK|SINAWEIBO)\);', new_social, mt)
assert k1 == 3, k1
def new_ac(m):
    cnt[0] += 1
    ind = m.group(1)
    return (f'{ind}var _aneT{cnt[0]}:* = G.aneCls("com.jirbo.airadc.AirAdColony");\n'
            f'{ind}this.AdColony = new _aneT{cnt[0]}();')
mt, k2 = re.subn(r'([ \t]*)this\.AdColony = new AirAdColony\(\);', new_ac, mt)
assert k2 == 1, k2

# E4: static ANE class access -> dynamic lookup (order matters: GV* before bare)
GEN = [
    (r'Chartboost\.getInstance\(\)', 'G.aneCls("com.chartboost.plugin.air.Chartboost").getInstance()'),
    (r'(?<![A-Za-z0-9_$])Chartboost\.', 'G.aneCls("com.chartboost.plugin.air.Chartboost").'),
    (r'(?<![A-Za-z0-9_$])GVSocialServiceType\.', 'G.aneCls("com.milkmangames.nativeextensions.GVSocialServiceType").'),
    (r'(?<![A-Za-z0-9_$])SocialServiceType\.', 'G.aneCls("com.adobe.ane.social.SocialServiceType").'),
    (r'(?<![A-Za-z0-9_$])ChartboostEvent\.', 'G.aneCls("com.chartboost.plugin.air.ChartboostEvent").'),
    (r'(?<![A-Za-z0-9_$])CBLocation\.', 'G.aneCls("com.chartboost.plugin.air.CBLocation").'),
    (r'(?<![A-Za-z0-9_$])CoreMobile\.', 'G.aneCls("com.milkmangames.nativeextensions.CoreMobile").'),
    (r'(?<![A-Za-z0-9_$])GoViral\.', 'G.aneCls("com.milkmangames.nativeextensions.GoViral").'),
]
new_lines = []
for line in mt.split('\n'):
    for pat, repl in GEN:
        line = replace_in_code(line, pat, repl)
    new_lines.append(line)
mt = '\n'.join(new_lines)

# E6: export/import/restore buttons in OptionsRun (after announcement button block)
btn_block = '''         this.i = 160;
         while(this.i <= 162)
         {
            if(this.buttons_bm[this.i] as Bitmap == null)
            {
               this.AddButton(this.i,box_orange_short_button,26,this.TopTitleH() * 0.6 * 100 / this.stageH);
               this.temptext = this.GenTextA((this.buttons_bmp[this.i] as BitmapData).width * 0.85,(this.buttons_bmp[this.i] as BitmapData).height * 0.7,this.i == 160 ? "EXPORT SAVE" : (this.i == 161 ? "IMPORT SAVE" : "RESTORE LAST"),"Arial",16777215,null);
               this.matrix.identity();
               this.matrix.translate((this.buttons_bmp[this.i] as BitmapData).width * 0.5 - this.temptext.width / 2,(this.buttons_bmp[this.i] as BitmapData).height * 0.46 - this.temptext.height * 0.46);
               stage.quality = StageQuality.HIGH;
               (this.buttons_bmp[this.i] as BitmapData).draw(this.temptext,this.matrix);
               (this.buttons_on_bmp[this.i] as BitmapData).draw(this.temptext,this.matrix);
               this.buttons_x[this.i] = this.i == 160 ? this.stageW * 0.2 : (this.i == 161 ? this.stageW * 0.5 : this.stageW * 0.8);
               if(this.ui_texts[121] != null)
               {
                  this.tempi = (this.ui_texts[121] as TextField).y + (this.ui_texts[121] as TextField).height + this.stageH * 0.022 + this.TopTitleH() * 0.3;
               }
               else
               {
                  this.tempi = this.stageH * 0.80;
               }
               this.buttons_y[this.i] = this.tempi;
            }
            else
            {
               this.AddChildIfNotContains(this.buttons_bm[this.i] as Bitmap,123);
            }
            this.PosButton(this.i);
            if(this.alertmsg.length == 0)
            {
               if(this.CheckPressButton(this.i,false,1,true,null,true,G._sfx_click2,true))
               {
                  if(this.i == 160)
                  {
                     if(G.ExportSaveToClipboard() == "")
                     {
                        this.AddAlert("Export failed");
                     }
                     else
                     {
                        this.AddAlert("Save code copied to clipboard.\\nPaste it somewhere safe.");
                     }
                  }
                  else if(this.i == 161)
                  {
                     this.temps = G.ImportSaveFromClipboard();
                     if(this.temps == "ok")
                     {
                        this.AddAlert("Save imported!\\nThe game will restart now.");
                        G.ScheduleExit();
                     }
                     else if(this.temps == "noclip")
                     {
                        this.AddAlert("No HFXSAVE1 save code found in the clipboard.");
                     }
                     else if(this.temps == "baddata")
                     {
                        this.AddAlert("Clipboard data is not a valid HFX save.");
                     }
                     else
                     {
                        this.AddAlert("Save code is corrupted.");
                     }
                  }
                  else
                  {
                     this.temps = G.RestoreLastSnapshot();
                     if(this.temps == "ok")
                     {
                        this.AddAlert("Last snapshot restored!\\nThe game will restart now.");
                        G.ScheduleExit();
                     }
                     else if(this.temps == "none")
                     {
                        this.AddAlert("No snapshot yet. Snapshots are made when the game goes to the background.");
                     }
                     else
                     {
                        this.AddAlert("Snapshot data is corrupted.");
                     }
                  }
               }
            }
            ++this.i;
         }
'''
ann_anchor = '''         else
         {
            (this.buttons_bm[this.i] as Bitmap).visible = false;
         }
         this.i = 50;'''
assert mt.count(ann_anchor) == 1, f'announcement anchor count={mt.count(ann_anchor)}'
mt = mt.replace(ann_anchor, '''         else
         {
            (this.buttons_bm[this.i] as Bitmap).visible = false;
         }
''' + btn_block + '         this.i = 50;')

# strip explicit imports of ANE types that don't exist in the main SWF (uses are all replaced)
for imp in ['   import com.adobe.ane.social.SocialServiceType;\n',
            '   import com.adobe.ane.social.SocialUI;\n',
            '   import com.jirbo.airadc.AirAdColony;\n']:
    assert mt.count(imp) == 1, imp
    mt = mt.replace(imp, '')

# explicit imports for AIR-only types: FFDec wildcard imports don't expand to airglobal classes
AIR_EXPLICIT = {
    '   import flash.desktop.*;\n': '   import flash.desktop.NativeApplication;\n',
    '   import flash.display.*;\n': '   import flash.display.StageOrientation;\n',
    '   import flash.events.*;\n': '   import flash.events.StageOrientationEvent;\n',
    '   import flash.media.*;\n': '   import flash.media.AudioPlaybackMode;\n',
    '   import flash.text.*;\n': '   import flash.text.ReturnKeyLabel;\n   import flash.text.StageText;\n',
}
for imp, extra in AIR_EXPLICIT.items():
    assert mt.count(imp) == 1, imp
    mt = mt.replace(imp, imp + extra)

# E7: DEACTIVATE snapshot hook in frame1
f1_anchor = '         this.so = SharedObject.getLocal("heroFighterX");\n         Global.so = this.so;'
assert mt.count(f1_anchor) == 1
mt = mt.replace(f1_anchor, f1_anchor + '''
         NativeApplication.nativeApplication.addEventListener(Event.DEACTIVATE,function(param1:Event):void{G.SaveSnapshot();});''')

# sanity: no ANE type tokens left in code (outside strings)
for tok in [r'\bChartboost\b', r'\bChartboostEvent\b', r'\bCBLocation\b', r'\bCBLoadError\b',
            r'\bCBClickError\b', r'\bCoreMobile\b', r'\bGoViral\b', r'\bGVSocialServiceType\b',
            r'\bSocialServiceType\b', r'\bSocialUI\b', r'\bAirAdColony\b']:
    left = count_token_outside_strings(mt, tok)
    # imports contain these names but with ';' (no dot) -- imports are fine, but flag them
    if left:
        for i, line in enumerate(mt.split('\n'), 1):
            for is_code, seg in split_strings(line):
                if is_code and re.search(tok, seg):
                    print(f'LEFTOVER {tok} line {i}: {line.strip()[:130]}')

open(mt_path, 'w', encoding='utf8').write(mt)
print(f'MainTimeline.as: {len(orig_mt)} -> {len(mt)} bytes')

# ---------------------------------------------------------------- G.as (SaveIO)
g_path = os.path.join(DST, 'scripts/Data/G.as')
g = open(g_path, encoding='utf8').read()
orig_g = g

old_imports = '''   import Game.*;
   import flash.events.Event;
   import flash.media.Sound;
   import flash.media.SoundChannel;
   import flash.media.SoundTransform;
   import flash.text.TextField;
   import flash.text.TextFieldAutoSize;
   import flash.text.TextFormat;
   import flash.text.TextFormatAlign;
   import flash.utils.getDefinitionByName;'''
new_imports = '''   import Game.*;
   import flash.desktop.Clipboard;
   import flash.desktop.ClipboardFormats;
   import flash.desktop.NativeApplication;
   import flash.events.Event;
   import flash.events.TimerEvent;
   import flash.media.Sound;
   import flash.media.SoundChannel;
   import flash.media.SoundTransform;
   import flash.net.SharedObject;
   import flash.text.TextField;
   import flash.text.TextFieldAutoSize;
   import flash.text.TextFormat;
   import flash.text.TextFormatAlign;
   import flash.utils.ByteArray;
   import flash.utils.Timer;
   import flash.utils.getDefinitionByName;'''
assert g.count(old_imports) == 1
g = g.replace(old_imports, new_imports)

methods = '''
      private static var _aneMemo:Object = null;
      
      public static function aneCls(param1:String) : *
      {
         if(_aneMemo == null)
         {
            _aneMemo = {};
         }
         if(!(param1 in _aneMemo))
         {
            try
            {
               _aneMemo[param1] = getDefinitionByName(param1);
            }
            catch(_err:Error)
            {
               _aneMemo[param1] = null;
            }
         }
         return _aneMemo[param1];
      }
      
      private static var _exitTimer:Timer = null;
      
      public static function BuildSaveCode() : String
      {
         var _o:Object = null;
         var _k:String = null;
         var _so:SharedObject = null;
         var _so2:SharedObject = null;
         var _ba:ByteArray = null;
         _o = {};
         _so = Global.so;
         if(_so != null)
         {
            for(_k in _so.data)
            {
               _o[_k] = _so.data[_k];
            }
         }
         try
         {
            _so2 = SharedObject.getLocal("heroFighterX","/");
            for(_k in _so2.data)
            {
               if(!(_k in _o))
               {
                  _o[_k] = _so2.data[_k];
               }
            }
         }
         catch(_e:Error)
         {
         }
         _ba = new ByteArray();
         _ba.writeObject(_o);
         _ba.compress();
         return "HFXSAVE1:" + Base64Encode(_ba);
      }
      
      public static function Base64Encode(param1:ByteArray) : String
      {
         var _chars:String = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
         var _out:String = "";
         var _i:int = 0;
         var _len:int = 0;
         var _b1:int = 0;
         var _b2:int = 0;
         var _b3:int = 0;
         var _has2:Boolean = false;
         var _has3:Boolean = false;
         _len = param1.length;
         while(_i < _len)
         {
            _b1 = param1[_i] & 255;
            _i = _i + 1;
            _has2 = _i < _len;
            _b2 = 0;
            if(_has2)
            {
               _b2 = param1[_i] & 255;
               _i = _i + 1;
            }
            _has3 = _i < _len;
            _b3 = 0;
            if(_has3)
            {
               _b3 = param1[_i] & 255;
               _i = _i + 1;
            }
            _out = _out + _chars.charAt(_b1 >> 2);
            _out = _out + _chars.charAt((_b1 & 3) << 4 | _b2 >> 4);
            if(_has2)
            {
               _out = _out + _chars.charAt((_b2 & 15) << 2 | _b3 >> 6);
            }
            else
            {
               _out = _out + "=";
            }
            if(_has3)
            {
               _out = _out + _chars.charAt(_b3 & 63);
            }
            else
            {
               _out = _out + "=";
            }
         }
         return _out;
      }
      
      public static function Base64Decode(param1:String) : ByteArray
      {
         var _rev:Object = null;
         var _chars:String = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
         var _out:ByteArray = null;
         var _buf:int = 0;
         var _bits:int = 0;
         var _j:int = 0;
         var _k:int = 0;
         var _c:String = null;
         var _v:* = undefined;
         _rev = {};
         while(_j < 64)
         {
            _rev[_chars.charAt(_j)] = _j;
            _j = _j + 1;
         }
         _out = new ByteArray();
         while(_k < param1.length)
         {
            _c = param1.charAt(_k);
            _k = _k + 1;
            if(_c == "=" || _c == "\\n" || _c == "\\r" || _c == " ")
            {
               continue;
            }
            _v = _rev[_c];
            if(_v === undefined)
            {
               throw new Error("bad base64 char");
            }
            _buf = _buf << 6 | int(_v);
            _bits = _bits + 6;
            if(_bits >= 8)
            {
               _bits = _bits - 8;
               _out.writeByte(_buf >> _bits & 255);
               _buf = _buf & (1 << _bits) - 1;
            }
         }
         _out.position = 0;
         return _out;
      }
      
      public static function DecodeSaveCode(param1:String) : Object
      {
         var _ba:ByteArray = null;
         var _o:Object = null;
         try
         {
            _ba = Base64Decode(param1.substr(9));
            _ba.uncompress();
            _ba.position = 0;
            _o = _ba.readObject();
         }
         catch(_e:Error)
         {
            return null;
         }
         if(_o == null || _o is Array || _o is String || _o is Number || _o is Boolean)
         {
            return null;
         }
         return _o;
      }
      
      public static function ApplySaveObject(param1:Object) : Boolean
      {
         var _so:SharedObject = null;
         var _so2:SharedObject = null;
         var _k:String = null;
         var _keys:Array = null;
         try
         {
            _so = Global.so;
            if(_so == null)
            {
               return false;
            }
            _keys = [];
            for(_k in _so.data)
            {
               _keys.push(_k);
            }
            for each(_k in _keys)
            {
               delete _so.data[_k];
            }
            for(_k in param1)
            {
               _so.data[_k] = param1[_k];
            }
            _so.flush();
            _so2 = SharedObject.getLocal("heroFighterX","/");
            _so2.flush();
         }
         catch(_e:Error)
         {
            return false;
         }
         return true;
      }
      
      public static function SaveSnapshot() : void
      {
         var _snap:SharedObject = null;
         var _hist:Array = null;
         var _code:String = null;
         try
         {
            if(Global.so == null || _exitTimer != null)
            {
               return;
            }
            _snap = SharedObject.getLocal("heroFighterXSnap");
            _hist = _snap.data.history as Array;
            if(_hist == null)
            {
               _hist = [];
            }
            _code = BuildSaveCode();
            if(_hist.length > 0 && _hist[_hist.length - 1] == _code)
            {
               return;
            }
            _hist.push(_code);
            while(_hist.length > 5)
            {
               _hist.shift();
            }
            _snap.data.history = _hist;
            _snap.flush();
         }
         catch(_e:Error)
         {
         }
      }
      
      public static function ExportSaveToClipboard() : String
      {
         var _code:String = null;
         try
         {
            _code = BuildSaveCode();
            Clipboard.generalClipboard.setData(ClipboardFormats.TEXT_FORMAT,_code);
            return _code;
         }
         catch(_e:Error)
         {
            return "";
         }
      }
      
      public static function ImportSaveFromClipboard() : String
      {
         var _raw:String = null;
         var _obj:Object = null;
         var _n:int = 0;
         var _k:String = null;
         try
         {
            _raw = Clipboard.generalClipboard.getData(ClipboardFormats.TEXT_FORMAT) as String;
         }
         catch(_e:Error)
         {
         }
         if(_raw == null || _raw.indexOf("HFXSAVE1:") != 0)
         {
            return "noclip";
         }
         _obj = DecodeSaveCode(_raw);
         if(_obj == null)
         {
            return "bad";
         }
         _n = 0;
         for(_k in _obj)
         {
            _n = _n + 1;
         }
         if(_obj["act_reached"] == undefined && _obj["player_id"] == undefined && _n < 5)
         {
            return "baddata";
         }
         SaveSnapshot();
         if(ApplySaveObject(_obj))
         {
            return "ok";
         }
         return "bad";
      }
      
      public static function RestoreLastSnapshot() : String
      {
         var _snap:SharedObject = null;
         var _hist:Array = null;
         var _code:String = null;
         var _obj:Object = null;
         try
         {
            _snap = SharedObject.getLocal("heroFighterXSnap");
            _hist = _snap.data.history as Array;
            if(_hist == null || _hist.length == 0)
            {
               return "none";
            }
            _code = _hist[_hist.length - 1] as String;
            _obj = DecodeSaveCode(_code);
            if(_obj == null)
            {
               return "bad";
            }
            if(ApplySaveObject(_obj))
            {
               return "ok";
            }
            return "bad";
         }
         catch(_e:Error)
         {
            return "bad";
         }
      }
      
      public static function ScheduleExit() : void
      {
         if(_exitTimer != null)
         {
            return;
         }
         _exitTimer = new Timer(1400,1);
         _exitTimer.addEventListener(TimerEvent.TIMER_COMPLETE,ExitNow);
         _exitTimer.start();
      }
      
      private static function ExitNow(param1:Event) : void
      {
         NativeApplication.nativeApplication.exit();
      }
      
'''

# append before the final class/package closing braces
tail = '      }\n   }\n}'
g_stripped = g.rstrip('\n')
assert g_stripped.endswith(tail), repr(g[-30:])
idx = g_stripped.rfind(tail)
g = g_stripped[:idx] + '      }\n' + methods + '   }\n}\n'

open(g_path, 'w', encoding='utf8').write(g)
print(f'G.as: {len(orig_g)} -> {len(g)} bytes')

# ---------------------------------------------------------------- IAP.as (ANE neutralization)
iap_path = os.path.join(DST, 'scripts/_Android/IAP.as')
iap = open(iap_path, encoding='utf8').read()
orig_iap = iap
n = iap.count('param1:AndroidBillingEvent')
assert n == 6, n
iap = iap.replace('param1:AndroidBillingEvent', 'param1:*')
n = iap.count('param1:AndroidBillingErrorEvent')
assert n == 5, n
iap = iap.replace('param1:AndroidBillingErrorEvent', 'param1:*')
assert iap.count('_loc2_:AndroidItemDetails') == 1
iap = iap.replace('_loc2_:AndroidItemDetails', '_loc2_:*')
assert iap.count('_loc2_:AndroidPurchase') == 1
iap = iap.replace('_loc2_:AndroidPurchase', '_loc2_:*')
GEN_IAP = [
    (r'(?<![A-Za-z0-9_$])AndroidBillingErrorID\.', 'G.aneCls("com.milkmangames.nativeextensions.android.events.AndroidBillingErrorID").'),
    (r'(?<![A-Za-z0-9_$])AndroidBillingErrorEvent\.', 'G.aneCls("com.milkmangames.nativeextensions.android.events.AndroidBillingErrorEvent").'),
    (r'(?<![A-Za-z0-9_$])AndroidBillingEvent\.', 'G.aneCls("com.milkmangames.nativeextensions.android.events.AndroidBillingEvent").'),
    (r'(?<![A-Za-z0-9_$])AndroidIAB\.', 'G.aneCls("com.milkmangames.nativeextensions.android.AndroidIAB").'),
]
new_lines = []
for line in iap.split('\n'):
    for pat, repl in GEN_IAP:
        line = replace_in_code(line, pat, repl)
    new_lines.append(line)
iap = '\n'.join(new_lines)
# leftover check
for tok in ['AndroidIAB', 'AndroidBillingEvent', 'AndroidBillingErrorEvent', 'AndroidBillingErrorID', 'AndroidItemDetails', 'AndroidPurchase']:
    for i, line in enumerate(iap.split('\n'), 1):
        for is_code, seg in split_strings(line):
            if is_code and re.search(r'\b' + tok + r'\b', seg):
                print(f'IAP LEFTOVER {tok} line {i}: {line.strip()[:130]}')
open(iap_path, 'w', encoding='utf8').write(iap)
print(f'IAP.as: {len(orig_iap)} -> {len(iap)} bytes')

# ------------------------------------------------- LimbInfoFile/BgInfoFile filesystem imports
fs_imp_old = '   import flash.filesystem.*;\n'
fs_imp_new = ('   import flash.filesystem.File;\n'
              '   import flash.filesystem.FileMode;\n'
              '   import flash.filesystem.FileStream;\n')
for rel in ['scripts/Data/LimbInfoFile.as', 'scripts/Data/BgInfoFile.as']:
    p = os.path.join(DST, rel)
    s = open(p, encoding='utf8').read()
    assert s.count(fs_imp_old) == 1, rel
    s = s.replace(fs_imp_old, fs_imp_new)
    open(p, 'w', encoding='utf8').write(s)
    print(f'{rel}: filesystem imports made explicit')

print('OK')
