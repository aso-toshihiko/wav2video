#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
notevideo のウェブ版（ブラウザで使う画面）。本体は同じフォルダの notevideo.py と keyvideo.py。

起動:
  streamlit run notevideo_web.py

ブラウザで音楽ファイルを選び、文字・書体・色・背景を決めて「動画を作る」を押すと、
音声を再エンコードせずに 画面比率を選んで mp4 を作り、ダウンロードできる。
画面の上で「音符だけ」と「鍵盤（ベース・コード・主旋律）」を選べる。鍵盤のほうは keyvideo.py を使う。
"""
import json
import os
import pickle
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import streamlit as st

import keyvideo as kv
import notevideo as nv

AUDIO_TYPES = ["wav", "m4a", "mp3", "flac", "ogg", "opus", "aac", "mka", "mp4"]
IMAGE_TYPES = ["png", "jpg", "jpeg", "webp", "bmp"]
VIDEO_TYPES = ["mp4", "mov", "m4v", "webm", "mkv"]
OWN_FONT = "__own__"

T = {
    "ja": dict(
        lang="言語 / Language",
        lead="音楽ファイルに、曲に合わせて動く映像を付けて mp4 にします。音声は再エンコードせず、元のデータをそのまま入れます。",
        audio="音楽ファイル",
        sec_text="文字", title="タイトル（音符の上。空なら無し）", text="下の文字（例: by あなたの名前。空なら無し）",
        font="書体", own_font="自分のフォントファイルを使う", font_file="フォントファイル (ttf / otf)",
        font_hint="選んだ書体に無い文字（日本語や記号など）があるときは、自動で Noto Sans JP で描きます。",
        title_size="タイトルの大きさ", font_size="下の文字の大きさ",
        title_color="タイトルの色", text_color="下の文字の色",
        outline="文字の縁取りの太さ（0 = なし）", outline_color="縁取りの色",
        outline_hint="文字と背景の色が混ざって、縁が別の色に見えるとき（例: 茶色の背景にシアンの文字が緑っぽくなる）は、縁取りを 4〜8 にすると防げます。",
        sec_shape="動くもの", shape="形", shape_note="八分音符", shape_char="好きな文字",
        symbol="動かす文字（例: ★ ♥ ♪ A）", symbol_font="その文字の書体",
        colors="色（高い音が弱いとき → 強いとき）", c1="弱い", c2="やや弱い", c3="やや強い", c4="強い",
        one_color="色を変えない（1 色にする）", color="色",
        swing="振れ幅（度）", scale="大きさの範囲（静かなとき 〜 大きな音のとき）", note_y="高さ（小さいほど上）",
        bass_pedals="ベースのペダルを表示する", pedal_color="光っているペダルの色",
        bass_hint="画面の下に 2 オクターブの足鍵盤を描き、ベースの音のペダルを光らせます。高さが定まらないところは光りません。下の文字は少し上がり、作るのに時間が余分にかかります。",
        sec_bg="背景", bg_kind="背景の種類", bg_color="単色", bg_image="画像", bg_video="映像",
        bg_pick="背景色", bg_image_file="背景の画像", bg_video_file="背景の映像（曲より短ければ繰り返します。映像の音は使いません）",
        bg_fit="背景写真の合わせ方", bg_fit_fill="画面いっぱい", bg_fit_height="縦に合わせる", bg_fit_width="横に合わせる",
        bg_fit_help="写真の縦横比を保ちます。はみ出す部分は中央を基準に切り、余白にはタイトルの文字色を使います。",
        bg_dim="背景を暗くする",
        sec_other="その他", fps="フレームレート", lead_ms="画面を音より先行させる（ミリ秒）",
        hf_lo="色を決める「高い音」の下限 (Hz)",
        preview="できあがりの見た目（大きさ・色・傾きは曲に合わせて変わります）",
        go="動画を作る", need_audio="まず音楽ファイルを選んでください。",
        need_bg="背景のファイルを選んでください。", need_font="フォントファイルを選んでください。",
        analyzing="音を解析しています…",
        detecting_tempo="曲全体からテンポを検出しています…", tempo="テンポ {bpm:.1f} BPM",
        frames="描画中 {i} / {n} コマ", done="できました。音声データは元のファイルと一致しています（再エンコードなし）。",
        mismatch="書き出しましたが、音声データが元と一致しませんでした。",
        download="mp4 をダウンロード", details="詳細", error="作れませんでした: ",
        mode="作る動画", mode_note="音符だけ", mode_keys="鍵盤（ベース・コード・主旋律）",
        sec_keys="鍵盤", sep="音源分離を使う（時間がかかります）",
        sep_hint="歌・ベース・伴奏に分けてから読みます。コードとベースの精度が上がり、主旋律（赤い鍵）も出ます。Demucs が要ります（入れ方は README）。分けた音と解析の結果は保存され、同じ曲では次から使い回します。",
        model="分離のモデル", demucs_py="Demucs を入れた Python の場所",
        keys_hint="コードは推定で、外れることがあります。音符の高さとベースのペダルの設定は、鍵盤では使いません。",
        keys_no_bgvideo="鍵盤では、背景に映像は使えません（単色か画像にしてください）。",
        separating="音を分けています…（曲の長さの 1〜2 倍ほどかかります。前に分けた曲なら、すぐ終わります）",
        note_front="音符を鍵盤の前に出す（外すと鍵盤の後ろで揺れる）",
        reset="設定を初期値に戻す", saved_note="設定は変えるたびに自動で保存し、次に開いたときも使います。",
        prev_file="前回のファイルを使います: {name}",
        estimating="ベースとコードを読んでいます…",
        key_checking_cache="保存済みの解析結果を確認中",
        key_reading_audio="元の音声を解析中",
        key_reading_stems="分離した伴奏とベースを解析中",
        key_tracking_bass="ベースの音程を検出中",
        key_reading_chords="コードを推定中",
        key_matching_repeats="繰り返し区間の音を調整中",
        key_tracking_melody="主旋律の音程を検出中",
        drawing_keys="鍵盤の絵を用意しています…",
        no_demucs="「音源分離を使う」がオンですが、この場所の Python に Demucs が入っていません: {py}　　場所を直すか、Demucs を入れるか（README）、チェックを外してください。",
        will_make="「動画を作る」を押すと、この内容で作ります:", made_with="この動画の内容:",
        s_note="音符だけ", s_keys="鍵盤", s_sep_on="音源分離あり（{model}）", s_sep_off="音源分離なし（主旋律の赤い鍵は出ません）",
        s_fps="{fps} コマ/秒",
        running="作っています（経過 {t}）", running_with="作っている内容:",
        running_hint="作っている間に左の設定を変えても、いま作っている動画には反映されません（止まりもしません）。"
                     "設定を変えて作り直すときは、「止める」を押してから、もう一度「動画を作る」を押してください。"
                     "このページを閉じたり読み込み直したりすると、止めるボタンは出なくなりますが、裏では最後まで作り続けます。",
        stop="止める", stopped="止めました。作りかけの動画は消しました。分け終わっていた音と、読み終わっていた解析の結果は残っていて、次に使い回します。",
        starting="準備しています…", differs="いまの設定は、この動画を作ったときと違います。反映するには、もう一度「動画を作る」を押してください。",
        crashed="途中で止まりました。",
    ),
    "en": dict(
        lang="言語 / Language",
        lead="Adds a music-synced video to your audio file and saves it as mp4. The audio is copied as is, without re-encoding.",
        audio="Audio file",
        sec_text="Text", title="Title (above the note; leave empty for none)", text="Bottom text (e.g. by Your Name; leave empty for none)",
        font="Font", own_font="Use my own font file", font_file="Font file (ttf / otf)",
        font_hint="If the chosen font lacks some characters (Japanese, symbols, …), Noto Sans JP is used automatically.",
        title_size="Title size", font_size="Bottom text size",
        title_color="Title colour", text_color="Bottom text colour",
        outline="Text outline width (0 = none)", outline_color="Outline colour",
        outline_hint="If the text and background colours mix and the edges look like a different colour (e.g. cyan text on brown turning greenish), an outline of 4–8 prevents it.",
        sec_shape="Moving shape", shape="Shape", shape_note="Eighth note", shape_char="Any character",
        symbol="Character(s) to move (e.g. ★ ♥ ♪ A)", symbol_font="Font for the character",
        colors="Colours (weak → strong high-frequency sound)", c1="Weak", c2="Lower mid", c3="Upper mid", c4="Strong",
        one_color="Keep one colour", color="Colour",
        swing="Swing angle (degrees)", scale="Size range (quiet – loud)", note_y="Vertical position (smaller = higher)",
        bass_pedals="Show bass pedals", pedal_color="Colour of the lit pedal",
        bass_hint="Draws a two-octave pedalboard at the bottom and lights the pedal of the bass note. Nothing is lit where the pitch is unclear. The bottom text moves up a little, and making the video takes longer.",
        sec_bg="Background", bg_kind="Background type", bg_color="Plain colour", bg_image="Image", bg_video="Video",
        bg_pick="Background colour", bg_image_file="Background image", bg_video_file="Background video (loops if shorter than the music; its sound is not used)",
        bg_fit="Background image fit", bg_fit_fill="Fill frame", bg_fit_height="Fit height", bg_fit_width="Fit width",
        bg_fit_help="Keeps the image proportions. Cropping is centred and any space around the image uses the title colour.",
        bg_dim="Darken the background",
        sec_other="Other", fps="Frame rate", lead_ms="Picture ahead of sound (ms)",
        hf_lo="Lower limit of the 'high' sound that drives the colour (Hz)",
        preview="How it will look (size, colour and tilt follow the music)",
        go="Make the video", need_audio="Choose an audio file first.",
        need_bg="Choose a background file.", need_font="Choose a font file.",
        analyzing="Analysing the audio…",
        detecting_tempo="Detecting the tempo from the full track…", tempo="Tempo {bpm:.1f} BPM",
        frames="Rendering frame {i} / {n}", done="Done. The audio data is identical to the original (no re-encoding).",
        mismatch="The file was written, but the audio data did not match the original.",
        download="Download mp4", details="Details", error="Could not make the video: ",
        mode="Video type", mode_note="Note only", mode_keys="Keyboard (bass, chords, melody)",
        sec_keys="Keyboard", sep="Use source separation (slow)",
        sep_hint="Splits the song into vocals, bass and the rest before reading it. Chords and bass get more accurate, and the lead melody (red key) is shown. Needs Demucs (see the README). The separated parts and the analysis are saved and reused for the same song.",
        model="Separation model", demucs_py="Python that has Demucs installed",
        keys_hint="The chords are estimates and can be wrong. The note position and the bass pedal settings are not used with the keyboard.",
        keys_no_bgvideo="The keyboard video cannot use a video background (choose a plain colour or an image).",
        separating="Separating the parts… (about 1–2 times the length of the song; instant if done before)",
        note_front="Show the note in front of the keyboard (untick to put it behind)",
        reset="Reset all settings", saved_note="Settings are saved automatically and used the next time you open this page.",
        prev_file="Using the file from last time: {name}",
        estimating="Reading bass and chords…",
        key_checking_cache="Checking for saved analysis",
        key_reading_audio="Analysing the original audio",
        key_reading_stems="Analysing the separated accompaniment and bass",
        key_tracking_bass="Detecting bass pitches",
        key_reading_chords="Estimating chords",
        key_matching_repeats="Preparing audio from repeated passages",
        key_tracking_melody="Detecting melody pitches",
        drawing_keys="Preparing the keyboard picture…",
        no_demucs="\"Use source separation\" is on, but Demucs is not installed in this Python: {py} — correct the location, install Demucs (see the README), or untick the box.",
        will_make="\"Make the video\" will make this:", made_with="This video:",
        s_note="Note only", s_keys="Keyboard", s_sep_on="with source separation ({model})", s_sep_off="without source separation (no red melody key)",
        s_fps="{fps} fps",
        running="Working (elapsed {t})", running_with="Being made:",
        running_hint="Changing the settings on the left while it works does not change the video being made (and does not stop it). "
                     "To make it again with other settings, press \"Stop\" and then \"Make the video\" again. "
                     "If you close or reload this page, the Stop button is gone, but the work continues to the end in the background.",
        stop="Stop", stopped="Stopped. The unfinished video was deleted. Parts already separated and analysis already finished are kept and will be reused.",
        starting="Getting ready…", differs="The current settings differ from the ones this video was made with. Press \"Make the video\" again to apply them.",
        crashed="It stopped before finishing.",
    ),
}


def hex2rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def rgb2hex(c):
    return "#%02x%02x%02x" % tuple(int(v) for v in c)


def workdir():
    """この利用者（ブラウザのタブ）専用の一時フォルダ。"""
    if "workdir" not in st.session_state:
        st.session_state["workdir"] = tempfile.mkdtemp(prefix="notevideo_web_")
    return st.session_state["workdir"]


def save_upload(up, stem):
    """アップロードされたファイルを一時フォルダに書き、そのパスを返す。同じファイルなら書き直さない。"""
    ext = os.path.splitext(up.name)[1].lower()
    path = os.path.join(workdir(), stem + ext)
    key = (up.name, up.size)
    if st.session_state.get("saved_" + stem) != key or not os.path.exists(path):
        for old in os.listdir(workdir()):
            if os.path.splitext(old)[0] == stem:
                os.remove(os.path.join(workdir(), old))
        with open(path, "wb") as f:
            f.write(up.getbuffer())
        st.session_state["saved_" + stem] = key
    return path


# ---- 設定の保存 ----------------------------------------------------------
# 画面の設定は、変えるたびに settings.json に書き、次に開いたときの初期値にする。
SETTINGS_KEYS = ["lang", "mode", "text", "font", "title_size", "font_size", "title_color", "text_color", "outline",
                 "outline_color", "shape", "symbol", "symbol_font", "one_color", "color1", "c1", "c2", "c3", "c4", "swing",
                 "scale", "note_y", "bass_pedals", "pedal_color", "bg_kind", "bg_pick", "bg_dim", "bg_fit", "use_sep", "sep_model",
                 "demucs_py", "note_front", "aspect", "fps", "lead_ms", "hf_lo"]


def settings_dir():
    """設定を置くフォルダ（環境変数 WAV2VIDEO_CONFIG で変えられる）。"""
    return os.environ.get("WAV2VIDEO_CONFIG") or os.path.join(os.path.expanduser("~"), ".config", "wav2video")


def load_settings():
    try:
        with open(os.path.join(settings_dir(), "settings.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_settings(d):
    try:
        os.makedirs(settings_dir(), exist_ok=True)
        path = os.path.join(settings_dir(), "settings.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)
    except Exception:
        pass        # 保存できなくても、画面は使える


def keep_file(path, stem, orig_name):
    """選んだファイル（背景・フォント）の写しを設定のフォルダに置き、設定にその場所と元の名前を書く。"""
    try:
        os.makedirs(settings_dir(), exist_ok=True)
        dst = os.path.join(settings_dir(), stem + os.path.splitext(path)[1].lower())
        for old in os.listdir(settings_dir()):
            if os.path.splitext(old)[0] == stem and os.path.join(settings_dir(), old) != dst:
                os.remove(os.path.join(settings_dir(), old))
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(path):
            shutil.copyfile(path, dst)
        st.session_state["_files"][stem] = [dst, orig_name]
    except Exception:
        pass


def kept_file(stem):
    """前回選んだファイルの (場所, 元の名前)。無ければ None。"""
    v = st.session_state["_files"].get(stem)
    return v if v and os.path.exists(v[0]) else None


@st.cache_data(show_spinner=False, ttl=60)
def has_demucs(py):
    """その Python に Demucs が入っているか（1 分間は結果を覚えておく）。"""
    try:
        return subprocess.run([py, "-c", "import demucs"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=60).returncode == 0
    except Exception:
        return False


def read_status(jobdir):
    try:
        with open(os.path.join(jobdir, "status.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def stop_job(job):
    """動画作りのプロセスを、そこから起動された音源分離ごと止める。"""
    p = job["proc"]
    if p.poll() is not None:
        return
    for sig in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        try:
            if hasattr(os, "killpg"):
                os.killpg(p.pid, sig)
            else:
                p.terminate()
        except Exception:
            pass
        try:
            p.wait(5)
            return
        except subprocess.TimeoutExpired:
            pass


st.set_page_config(page_title="wav2video", layout="centered", initial_sidebar_state="expanded")
try:      # 最初の表示言語は、ブラウザの言語設定から決める
    _browser_ja = str(st.context.locale or "").lower().startswith("ja")
except Exception:
    _browser_ja = True
if "_saved" not in st.session_state:      # 保存した設定は、開いたときに 1 回だけ読む（その回の間は初期値として固定）
    st.session_state["_saved"] = load_settings()
    st.session_state["_files"] = dict(st.session_state["_saved"].get("_files", {}))
S = st.session_state["_saved"]


def dv(key, default):
    """保存した設定があればそれを、無ければ default を、部品の初期値にする。"""
    return S.get(key, default)


def di(options, key, default):
    """選択肢の部品の初期位置（保存した値が選択肢に無ければ default）。"""
    v = S.get(key, default)
    return options.index(v) if v in options else options.index(default)


lang = st.sidebar.radio(T["ja"]["lang"], ["ja", "en"], index=di(["ja", "en"], "lang", "ja" if _browser_ja else "en"),
                        format_func=lambda k: {"ja": "日本語", "en": "English"}[k], horizontal=True, key="lang")
if st.session_state.get("_lang_prev") not in (None, lang):
    # 言語を切り替えると部品が作り直されるので、そのときまでに保存した設定を初期値にする（入力が初期状態に戻らないように）
    st.session_state["_saved"] = S = load_settings()
st.session_state["_lang_prev"] = lang
L = T[lang]
D = nv.default_config()
font_names = list(nv.FONTS.keys())

st.title("wav2video")
st.write(L["lead"])
mode = st.radio(L["mode"], ["note", "keys"], index=di(["note", "keys"], "mode", "note"), horizontal=True,
                format_func=lambda k: L["mode_note"] if k == "note" else L["mode_keys"], key="mode")
aspect_labels = ({"16:9": "横長", "9:16": "縦長", "1:1": "正方形"} if lang == "ja" else
                 {"16:9": "Landscape", "9:16": "Portrait", "1:1": "Square"})
aspect = st.radio("画面比率" if lang == "ja" else "Aspect ratio", list(nv.FRAME_SIZES),
                  index=di(list(nv.FRAME_SIZES), "aspect", D.aspect), key="aspect", horizontal=True,
                  format_func=lambda ratio: f"{aspect_labels[ratio]} ({ratio})")
audio = st.file_uploader(L["audio"], type=AUDIO_TYPES, key="audio")
default_title = os.path.splitext(audio.name)[0] if audio is not None else ""

problems = []
with st.sidebar:      # 設定は左の帯に置く（設定を下へ送っても、確認画像が見えたままになる）
    with st.expander(L["sec_text"], expanded=True):
        # 音楽ファイルを替えたら、タイトルの初期値もそのファイル名に替える
        title = st.text_input(L["title"], value=default_title, key="title_" + default_title)
        text = st.text_input(L["text"], value=dv("text", ""), key="text")
        font_choice = st.selectbox(L["font"], font_names + [OWN_FONT], index=di(font_names + [OWN_FONT], "font", nv.DEFAULT_FONT),
                                   format_func=lambda k: L["own_font"] if k == OWN_FONT else k, key="font")
        font_spec = font_choice
        if font_choice == OWN_FONT:
            up_font = st.file_uploader(L["font_file"], type=["ttf", "otf", "ttc"], key="font_file")
            if up_font is not None:
                font_spec = save_upload(up_font, "font")
                keep_file(font_spec, "font", up_font.name)
            elif kept_file("font"):
                font_spec = kept_file("font")[0]
                st.caption(L["prev_file"].format(name=kept_file("font")[1]))
            else:
                problems.append(L["need_font"])
                font_spec = nv.DEFAULT_FONT
        st.caption(L["font_hint"])
        c1, c2 = st.columns(2)
        title_size = c1.slider(L["title_size"], 40, 200, int(dv("title_size", D.title_size)), key="title_size")
        font_size = c2.slider(L["font_size"], 30, 150, int(dv("font_size", D.font_size)), key="font_size")
        title_color = hex2rgb(c1.color_picker(L["title_color"], dv("title_color", rgb2hex(D.title_color)), key="title_color"))
        text_color = hex2rgb(c2.color_picker(L["text_color"], dv("text_color", rgb2hex(D.text_color)), key="text_color"))
        outline = c1.slider(L["outline"], 0, 16, int(dv("outline", D.outline)), key="outline")
        outline_color = hex2rgb(c2.color_picker(L["outline_color"], dv("outline_color", rgb2hex(D.outline_color)), key="outline_color"))
        st.caption(L["outline_hint"])

    with st.expander(L["sec_shape"], expanded=False):
        kind = st.radio(L["shape"], ["note", "char"], index=di(["note", "char"], "shape", "note"), horizontal=True,
                        format_func=lambda k: L["shape_note"] if k == "note" else L["shape_char"], key="shape")
        symbol, symbol_font = "", D.symbol_font
        if kind == "char":
            c1, c2 = st.columns(2)
            symbol = c1.text_input(L["symbol"], value=dv("symbol", "★"), max_chars=8, key="symbol").strip()
            symbol_font = c2.selectbox(L["symbol_font"], font_names, index=di(font_names, "symbol_font", nv.SYMBOL_FONT), key="symbol_font")
        if st.checkbox(L["one_color"], value=bool(dv("one_color", False)), key="one_color"):
            note_colors = [hex2rgb(st.color_picker(L["color"], dv("color1", rgb2hex(D.note_colors[2])), key="color1"))]
        else:
            st.write(L["colors"])
            cols = st.columns(4)
            note_colors = [hex2rgb(cols[i].color_picker(L["c%d" % (i + 1)], dv("c%d" % (i + 1), rgb2hex(D.note_colors[i])), key="c%d" % (i + 1))) for i in range(4)]
        swing = st.slider(L["swing"], 0.0, 45.0, float(dv("swing", D.swing)), 1.0, key="swing")
        scale_min, scale_max = st.slider(L["scale"], 0.3, 2.0, tuple(float(x) for x in dv("scale", (D.scale_min, D.scale_max))), 0.05, key="scale")
        note_y = st.slider(L["note_y"], 300, 780, int(dv("note_y", D.note_y)), 5, key="note_y")
        bass_pedals = st.checkbox(L["bass_pedals"], value=bool(dv("bass_pedals", D.bass_pedals)), key="bass_pedals")
        pedal_color = hex2rgb(st.color_picker(L["pedal_color"], dv("pedal_color", rgb2hex(D.pedal_color)), key="pedal_color"))
        st.caption(L["bass_hint"])

    with st.expander(L["sec_bg"], expanded=False):
        bg_kind = st.radio(L["bg_kind"], ["color", "image", "video"], index=di(["color", "image", "video"], "bg_kind", "color"), horizontal=True,
                           format_func=lambda k: L["bg_" + k], key="bg_kind")
        bg, bg_image, bg_video, bg_dim = list(D.bg), None, None, 0.0
        bg_fit = D.bg_fit
        if bg_kind == "color":
            bg = hex2rgb(st.color_picker(L["bg_pick"], dv("bg_pick", rgb2hex(D.bg)), key="bg_pick"))
        else:
            up_bg = st.file_uploader(L["bg_image_file"] if bg_kind == "image" else L["bg_video_file"],
                                     type=IMAGE_TYPES if bg_kind == "image" else VIDEO_TYPES, key="bg_file_" + bg_kind)
            if bg_kind == "image":
                bg_fit = st.radio(L["bg_fit"], nv.BG_FIT_MODES, index=di(nv.BG_FIT_MODES, "bg_fit", D.bg_fit),
                                  format_func=lambda k: L["bg_fit_" + k], horizontal=True,
                                  help=L["bg_fit_help"], key="bg_fit")
            bg_dim = st.slider(L["bg_dim"], 0.0, 0.9, float(dv("bg_dim", 0.0)), 0.05, key="bg_dim")
            stem = "bgimage" if bg_kind == "image" else "bgvideo"
            if up_bg is not None:
                path = save_upload(up_bg, stem)
                keep_file(path, stem, up_bg.name)
            elif kept_file(stem):
                path = kept_file(stem)[0]
                st.caption(L["prev_file"].format(name=kept_file(stem)[1]))
            else:
                path = None
                problems.append(L["need_bg"])
            if path and bg_kind == "image":
                bg_image = path
            elif path:
                bg_video = path

    use_sep, sep_model, demucs_py, note_front = False, kv.DEMUCS_MODEL, sys.executable, True
    if mode == "keys":
        with st.expander(L["sec_keys"], expanded=True):
            use_sep = st.checkbox(L["sep"], value=bool(dv("use_sep", True)), key="use_sep")
            st.caption(L["sep_hint"])
            if use_sep:
                sep_model = st.selectbox(L["model"], ["htdemucs_ft", "htdemucs"], index=di(["htdemucs_ft", "htdemucs"], "sep_model", "htdemucs_ft"), key="sep_model")
                # Demucs は別の環境に入れることが多いので、よくある場所（~/demucs-env）があれば、それを初期値にする
                guess = [os.path.join(os.path.expanduser("~"), "demucs-env", *x) for x in (("bin", "python"), ("Scripts", "python.exe"))]
                guess = [g for g in guess if os.path.exists(g)]
                demucs_py = st.text_input(L["demucs_py"], value=dv("demucs_py", guess[0] if guess else sys.executable),
                                          key="demucs_py").strip()
                if not has_demucs(demucs_py):
                    problems.append(L["no_demucs"].format(py=demucs_py))
            note_front = st.checkbox(L["note_front"], value=bool(dv("note_front", True)), key="note_front")
            st.caption(L["keys_hint"])
        if bg_kind == "video":
            problems.append(L["keys_no_bgvideo"])

    with st.expander(L["sec_other"], expanded=False):
        fps = st.radio(L["fps"], [30, 60], index=di([30, 60], "fps", 60), horizontal=True, key="fps")
        lead_ms = st.slider(L["lead_ms"], -100, 100, int(dv("lead_ms", D.lead_ms)), 5, key="lead_ms")
        hf_lo = st.select_slider(L["hf_lo"], [250, 500, 1000, 2000, 4000], value=int(dv("hf_lo", D.hf_lo)), key="hf_lo")

    st.caption(L["saved_note"])
    if st.button(L["reset"], key="reset"):
        try:
            for f in os.listdir(settings_dir()):
                if f == "settings.json" or os.path.splitext(f)[0] in ("font", "bgimage", "bgvideo"):
                    os.remove(os.path.join(settings_dir(), f))
        except Exception:
            pass
        for k in SETTINGS_KEYS + ["_saved", "_files", "_lang_prev", "_last_saved"]:
            st.session_state.pop(k, None)
        st.rerun()

# 今の設定を保存する（変わったときだけ書く）。この回に出ていない部品の値は、前に保存したものを残す。
_cur = load_settings()
for _k in SETTINGS_KEYS:
    if _k in st.session_state:
        _v = st.session_state[_k]
        _cur[_k] = list(_v) if isinstance(_v, tuple) else _v
_cur["_files"] = dict(st.session_state["_files"])
if _cur != st.session_state.get("_last_saved"):
    save_settings(_cur)
    st.session_state["_last_saved"] = _cur

cfg = nv.default_config(
    aspect=aspect, title=title, text=text, font=font_spec, font_size=font_size, title_size=title_size,
    text_color=text_color, title_color=title_color,
    outline=outline, outline_color=outline_color,
    bass_pedals=bass_pedals, pedal_color=pedal_color,
    symbol=symbol, symbol_font=symbol_font, note_colors=note_colors,
    swing=swing, scale_min=scale_min, scale_max=scale_max, note_y=note_y,
    bg=bg, bg_image=bg_image, bg_video=bg_video, bg_dim=bg_dim, bg_fit=bg_fit,
    hf_lo=float(hf_lo), fps=int(fps), lead_ms=float(lead_ms))
if mode == "keys":      # 鍵盤では、音符は鍵盤の後ろの決まった高さに置き、ペダルは出さない
    cfg.note_y, cfg.bass_pedals, cfg.bg_video = kv.K3_NOTE_Y, False, None
    cfg.note_front = note_front

st.write(L["preview"])
try:
    if mode == "keys":
        with st.spinner(L["drawing_keys"]):
            st.image(kv.preview_image(cfg, scale=(scale_min + scale_max) / 2.0), use_container_width=True)
    else:
        st.image(nv.preview_image(cfg, scale=(scale_min + scale_max) / 2.0), use_container_width=True)
except nv.NoteVideoError as e:
    problems.append(str(e))
    st.warning(str(e))

if audio is None:
    st.info(L["need_audio"])
for p in problems:
    if audio is not None:
        st.warning(p)

# 何を作るかを、押す前にも、作っている間にも、できたあとにも、同じ言い方で見せる
summary = " ／ ".join(
    [L["s_keys"] if mode == "keys" else L["s_note"]]
    + ([L["s_sep_on"].format(model=sep_model) if use_sep else L["s_sep_off"]] if mode == "keys" else [])
    + [aspect, L["s_fps"].format(fps=int(fps))])
job = st.session_state.get("job")
st.caption(L["will_make"] + " **" + summary + "**")

# 動画作りは別のプロセス（notevideo_job.py）で走らせる。画面の設定を変えても影響せず、「止める」でいつでも止められる
if st.button(L["go"], type="primary", disabled=(audio is None or bool(problems) or job is not None), key="go"):
    src = save_upload(audio, "audio")
    cfg.input = src
    outdir = os.path.join(workdir(), "out")
    jobdir = os.path.join(workdir(), "job")
    for d in (outdir, jobdir):
        shutil.rmtree(d, ignore_errors=True)       # 前回の出力は消す
        os.makedirs(d)
    dst = os.path.join(outdir, "notevideo.mp4")
    for k in ("result", "notice", "failure", "failure_detail"):
        st.session_state.pop(k, None)
    with open(os.path.join(jobdir, "job.pkl"), "wb") as f:
        pickle.dump(dict(cfg=cfg, dst=dst, mode=mode, use_sep=use_sep, sep_model=sep_model, demucs_py=demucs_py), f)
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(jobdir, "err.txt"), "wb") as err:
        proc = subprocess.Popen([sys.executable, os.path.join(here, "notevideo_job.py"), "run", jobdir], cwd=here,
                                stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
    st.session_state["job"] = dict(
        proc=proc, dir=jobdir, dst=dst, t0=time.time(), summary=summary,
        name=os.path.splitext(audio.name)[0] + ("_keyvideo.mp4" if mode == "keys" else "_notevideo.mp4"))
    st.rerun()


@st.fragment(run_every=1.0)
def job_panel():
    """作っている間の表示（1 秒ごとに描き直す）。終わったら結果を受け取って、画面全体を描き直す。"""
    job = st.session_state.get("job")
    if job is None:
        return
    s = read_status(job["dir"])
    if job["proc"].poll() is None:
        sec = int(time.time() - job["t0"])
        with st.container(border=True):
            st.markdown("**" + L["running"].format(t="%d:%02d" % (sec // 60, sec % 60)) + "**")
            st.caption(L["running_with"] + " **" + job["summary"] + "**")
            if s.get("tempo") is not None:
                st.write(L["tempo"].format(bpm=s["tempo"]))
            stage = s.get("stage", "starting")
            if stage == "frames":
                i, n = s.get("i", 0), max(1, s.get("n", 1))
                st.progress(min(1.0, i / float(n)), text=L["frames"].format(i=i, n=n))
            elif stage == "key_analysis":
                i, n = s["i"], s["n"]
                st.progress(i / float(n), text=f"{L['estimating']} {i + 1}/{n} · {L[s['phase']]}")
            elif stage == "separating":
                f = float(s.get("f", 0.0))
                st.progress(min(1.0, f), text=L["separating"] + "  %d%%" % int(100 * f))
            else:
                st.progress(0.0, text=L.get(stage, L["starting"]))
            if st.button(L["stop"], key="stop"):
                stop_job(job)
                shutil.rmtree(os.path.dirname(job["dst"]), ignore_errors=True)      # 作りかけの mp4 は消す
                st.session_state.pop("job", None)
                st.session_state["notice"] = L["stopped"]
                st.rerun()
            st.caption(L["running_hint"])
        return
    # 終わった。Windows では、ちょうど書き換え中で読めないことがあるので、何回か読み直す
    for _ in range(20):
        if s.get("stage") in ("done", "error"):
            break
        time.sleep(0.1)
        s = read_status(job["dir"])
    log = read_text(os.path.join(job["dir"], "log.txt"))
    if s.get("stage") == "done" and os.path.exists(job["dst"]):
        st.session_state["result"] = dict(path=job["dst"], ok=s.get("ok", False), log=log, name=job["name"],
                                          summary=job["summary"], tempo=s.get("tempo"))
    else:
        msg = s.get("message") or (L["crashed"] + "\n" + read_text(os.path.join(job["dir"], "err.txt"))[-1500:])
        st.session_state["failure"] = L["error"] + msg
        st.session_state["failure_detail"] = (read_text(os.path.join(job["dir"], "err.txt"))[-4000:] + "\n" + log[-2000:]).strip()
    st.session_state.pop("job", None)
    st.rerun()


if job is not None:
    job_panel()
if st.session_state.get("notice"):
    st.info(st.session_state["notice"])
if st.session_state.get("failure"):
    st.error(st.session_state["failure"])
    if st.session_state.get("failure_detail"):
        with st.expander(L["details"]):
            st.text(st.session_state["failure_detail"])

r = st.session_state.get("result")
if r and os.path.exists(r["path"]) and job is None:
    if r["ok"]:
        st.success(L["done"])
    else:
        st.error(L["mismatch"])
    st.caption(L["made_with"] + " **" + r["summary"] + "**")
    if r.get("tempo") is not None:
        st.write(L["tempo"].format(bpm=r["tempo"]))
    if r["summary"] != summary:
        st.warning(L["differs"])
    with open(r["path"], "rb") as f:
        st.download_button(L["download"], f, file_name=r["name"], mime="video/mp4", type="primary", key="download")
    st.video(r["path"])
    with st.expander(L["details"]):
        st.text(r["log"])
