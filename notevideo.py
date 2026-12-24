#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
音楽ファイルに 1920x1080 の映像を付けて mp4 を作る。音声は再エンコードせず、
元のファイルの音声データをそのまま mp4 に書き写す。

画面: 背景（単色・画像・映像のどれか）の上で、八分音符（または好きな文字）が 1 個動く。
      - 拍に合わせて、メトロノームのように左右に振れる。
      - 音の大きさに合わせて大きさが変わる。
      - 高い音（--hf-lo 以上の周波数）のパワーに合わせて色が変わる。
      音符の上にタイトル（既定は入力のファイル名から拡張子を除いたもの）、
      音符の下に文字（既定は無し。--text "by 名前" のように指定）を置ける。

使い方:
  python notevideo.py dry <入力>                試し（解析結果の表示だけ。何も書かない）
  python notevideo.py run <入力> [<出力.mp4>]   本番（mp4 を書き出す）
  python notevideo.py fonts                     同梱している書体の名前を表示

  出力を省くと、入力と同じフォルダに <入力の名前>_notevideo.mp4 を作る。
  出力が既にあるときは上書きせずに止まる。
  音声の形式が mp4 に入れられないものなら、描画を始める前に止まる。

オプション（dry / run の後ろに書く）:
  文字
    --title "文字"        音符の上のタイトル（省くとファイル名から拡張子を除いたもの。"" でタイトルなし）
    --text "文字"         音符の下の文字（省くと無し）
    --font 名前かパス     書体。同梱の書体の名前（fonts で表示）か、フォントファイル (ttf / otf / ttc) のパス
    --font-index 番号     ttc の中の何番目の書体か
    --font-weight 数      太さを変えられる書体のときの太さ（400 = 標準, 700 = 太字）
    --font-size 数        下の文字の大きさ（既定 75）
    --title-size 数       タイトルの大きさ（既定 110。幅に収まらなければ自動で小さくなる）
    --text-color R,G,B    下の文字の色
    --title-color R,G,B   タイトルの色
    --outline 画素        文字の縁取りの太さ（既定 0 = 縁取りなし。4〜8 くらい）。文字の色と背景の色が
                          混ざって縁が別の色に見えるとき（例: 茶色の背景にシアンの文字が緑っぽくなる）に使う
    --outline-color R,G,B 縁取りの色（既定 0,0,0 = 黒）
  動くもの
    --symbol "文字"       音符の代わりに動かす文字（例: "★" "♥" "A"）。省くと八分音符
    --symbol-font 名前かパス   その文字の書体（既定は記号と日本語が入っている Noto Sans JP Bold）
    --note-colors "R,G,B;R,G,B;..."   色。高い音が弱いとき → 強いときの順に 1 色以上（1 色なら色は変わらない）
    --swing 度            振れ幅（片側。既定 10）
    --scale-min 倍率      静かなときの大きさ（既定 0.70）
    --scale-max 倍率      大きな音のときの大きさ（既定 1.45）
    --note-y 画素         中心の高さ（画面の上端から。既定 495、画面の中央は 540）
  ベースのペダル
    --bass-pedals         画面の下に 2 オクターブの足鍵盤を描き、ベースの音のペダルを光らせる。
                          高さが定まらないところは光らせない。下の文字は少し上がる。解析に時間が余分にかかる
    --pedal-color R,G,B   光っているペダルの色（既定 255,200,60）
  背景
    --bg R,G,B            背景色
    --bg-image パス       背景にする画像
    --bg-fit 方法         fill（既定、画面いっぱい）/ height（縦）/ width（横）
    --bg-video パス       背景にする映像（同上。曲より短ければ繰り返す。映像の音は使わない）
    --bg-dim 0-1          背景の画像・映像を暗くする度合い（0 = そのまま, 1 = 真っ黒）
  その他
    --hf-lo Hz            これ以上の周波数を「高い音」とする（既定 1000）
    --aspect 比率         16:9（横長・既定）、9:16（縦長）、1:1（正方形）
    --fps 数              フレームレート（既定 30）
    --lead-ms ミリ秒      画面を音よりこれだけ先行させる（既定 25。0 で先行なし、負の値で画面を遅らせる）
"""
import argparse
import hashlib
import os
import shutil
import sys
import tempfile
import warnings
from fractions import Fraction

import numpy as np

warnings.filterwarnings("ignore")

if getattr(sys, "frozen", False):
    # 実行形式として動いているとき: 解析ライブラリ (numba) の一時ファイルを書ける場所に置く
    os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(tempfile.gettempdir(), "notevideo_numba_cache"))
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE_DIR, "fonts")

# ---- 既定の設定 ---------------------------------------------------------
WIDTH, HEIGHT = 1920, 1080
FRAME_SIZES = {"16:9": (WIDTH, HEIGHT), "9:16": (1080, 1920), "1:1": (1080, 1080)}


def frame_size(cfg):
    return FRAME_SIZES[getattr(cfg, "aspect", "16:9")]


BG_FIT_MODES = ("fill", "height", "width")
FPS = 30
LEAD_MS = 25.0            # 画面を音よりこれだけ先行させる（ミリ秒）。60 fps で 1.5 コマ分
SWING_DEG = 10.0          # 振れ幅（片側、度）
SCALE_MIN = 0.70          # 静かなときの大きさ（倍率）
SCALE_MAX = 1.45          # 大きな音のときの大きさ（倍率）
PX_PER_UNIT = 0.80        # 倍率 1 のときの 音符座標 1 単位あたりの画素数（音符の高さは約 460 単位）
SS = 3                    # アンチエイリアス用の拡大率
REGION = 900              # 音符を描く正方形領域の一辺（画素）
ATTACK_S = 0.02           # 音量の追従（大きくなる側）の時定数
RELEASE_S = 0.18          # 音量の追従（小さくなる側）の時定数
CRF = 18
PIVOT = (-55.0, 175.0)    # 回転の中心（音符座標）。符頭の中心。

BG = (209, 11, 88)        # 背景色 RGB
NOTE_CY = 495             # 音符の中心の高さ（画面の上端から。画面の中央は 540）
NOTE_STOPS = [(120, 200, 255), (130, 255, 160), (255, 250, 120), (255, 130, 105)]   # 明るい 青 - 緑 - 黄 - 赤

HF_LO_HZ = 1000.0         # これ以上の周波数を「高い音」とする
HF_SR = 44100             # 高い音の解析用の標本化周波数（上限は 22.05 kHz）
HF_ATTACK_S = 0.05        # 色の追従（パワーが上がる側）の時定数
HF_RELEASE_S = 0.30       # 色の追従（パワーが下がる側）の時定数
HF_PCT_HI = 99.5          # 高い音のパワーのこのパーセンタイルを最後の色に対応させる（最初の色は最小値）

TEXT = ""                 # 音符の下の文字（既定は無し）
TEXT_COLOR = (185, 250, 255)   # 明るいシアン
TEXT_CY = 820             # 文字の中心の高さ（画面の上端から）
TITLE_COLOR = TEXT_COLOR  # タイトルも同じ色
TITLE_CY = 95             # タイトルの中心の高さ（下の文字が無いときだけ使う。あるときは上下の余白を揃える）
TITLE_SIZE = 110          # タイトルの文字の大きさ。幅が TITLE_MAX_W を超えるときは収まるまで小さくする
TITLE_MAX_W = 1700
FONT_SIZE = 75

# ---- ベースのペダル（画面の下に描く 2 オクターブの足鍵盤。--bass-pedals のときだけ） ----
PEDAL_N = 25              # C から 2 オクターブ上の C まで
PEDAL_BOX = (920, 1050, 528, 1392)   # 描く矩形 (y0, y1, x0, x1)。4 つとも偶数（色差の間引きと揃えるため）
PEDAL_PITCH = 56          # 白いペダルの間隔（画素）。白は 15 本
PEDAL_W, PEDAL_H = 44, 120            # 白いペダルの幅と長さ
PEDAL_SHARP_W, PEDAL_SHARP_H = 30, 72  # 黒いペダルの幅と長さ
PEDAL_NATURAL = (230, 222, 205)
PEDAL_SHARP = (45, 40, 40)
PEDAL_EDGE = (60, 50, 40)
PEDAL_COLOR = (255, 200, 60)          # 鳴っているペダルの色
PEDAL_TEXT_SHIFT = 40     # ペダルを描くとき、下の文字をこれだけ上げる（画素）
BASS_LP_HZ = 300.0        # ベースの音を取り出すとき、これより上の周波数を落とす
BASS_FMIN, BASS_FMAX = 40.0, 262.0    # 探す高さの範囲（E1 の少し下〜C4）
BASS_MIN_S = 0.12         # これより短い音は表示しない
BASS_GAP_S = 0.10         # 同じ高さの音がこれ以下の間隔で続いたら、1 つの音とみなす

# 同梱している書体（すべて SIL Open Font License。fonts/licenses/ にライセンス文）。
# 名前: (ファイル名, 太さ)。太さは、太さを変えられる書体 (-VF) のときだけ使う。
FONTS = {
    "Barlow Condensed Bold": ("BarlowCondensed-Bold.ttf", None),
    "Saira Extra Condensed Bold": ("SairaExtraCondensed-Bold.ttf", None),
    "Antonio Bold": ("Antonio-VF.ttf", 700),
    "Oswald SemiBold": ("Oswald-VF.ttf", 600),
    "Fjalla One": ("FjallaOne-Regular.ttf", None),
    "Archivo Narrow Bold": ("ArchivoNarrow-VF.ttf", 700),
    "Roboto Condensed Bold": ("RobotoCondensed-VF.ttf", 700),
    "Fira Sans Condensed Bold": ("FiraSansCondensed-Bold.ttf", None),
    "IBM Plex Sans Condensed Bold": ("IBMPlexSansCondensed-Bold.ttf", None),
    "Noto Sans JP Bold": ("NotoSansJP-VF.ttf", 700),
    "Noto Sans JP Regular": ("NotoSansJP-VF.ttf", 400),
}
DEFAULT_FONT = "Barlow Condensed Bold"
SYMBOL_FONT = "Noto Sans JP Bold"     # 記号（♪ ★ ♥ など）と日本語が入っている
# -----------------------------------------------------------------------


class NoteVideoError(Exception):
    """入力や設定の問題で続けられないとき。"""


def default_config(**kw):
    """既定の設定。kw で上書きする。"""
    d = dict(input=None, output=None, aspect="16:9",
             title=None, text=TEXT, font=DEFAULT_FONT, font_index=0, font_weight=None,
             font_size=FONT_SIZE, title_size=TITLE_SIZE,
             text_color=list(TEXT_COLOR), title_color=list(TITLE_COLOR),
             outline=0, outline_color=[0, 0, 0],
             bass_pedals=False, pedal_color=list(PEDAL_COLOR),
             symbol="", symbol_font=SYMBOL_FONT, note_colors=[list(c) for c in NOTE_STOPS],
             swing=SWING_DEG, scale_min=SCALE_MIN, scale_max=SCALE_MAX, note_y=NOTE_CY,
             bg=list(BG), bg_image=None, bg_video=None, bg_dim=0.0, bg_fit="fill",
             hf_lo=HF_LO_HZ, fps=FPS, lead_ms=LEAD_MS)
    d.update(kw)
    return argparse.Namespace(**d)


# ---- 書体 -------------------------------------------------------------
def resolve_font(spec):
    """同梱の書体の名前かファイルのパスを (パス, 太さ) にする。"""
    if spec in FONTS:
        fn, w = FONTS[spec]
        return os.path.join(FONT_DIR, fn), w
    return spec, None


_CMAPS = {}


def font_has(path, index, text):
    """フォントファイルが text の文字を全部持っているか。調べられないときは True。"""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return True
    key = (path, index)
    if key not in _CMAPS:
        try:
            _CMAPS[key] = set(TTFont(path, fontNumber=index, lazy=True).getBestCmap().keys())
        except Exception:
            _CMAPS[key] = None
    cm = _CMAPS[key]
    return cm is None or all(ord(ch) in cm for ch in text if not ch.isspace())


def font_for(text, spec, index=0, weight=None):
    """text を描く書体を決める。指定の書体に無い文字があれば、日本語と記号の入った書体に替える。
    戻り値は (書体, 番号, 太さ)。"""
    path, _ = resolve_font(spec)
    if os.path.exists(path) and not font_has(path, index, text):
        fb, _ = resolve_font(SYMBOL_FONT)
        if os.path.exists(fb) and fb != path:
            return SYMBOL_FONT, 0, None
    return spec, index, weight


def load_font(spec, size, index=0, weight=None):
    from PIL import ImageFont
    path, w = resolve_font(spec)
    if weight is None:
        weight = w
    if not os.path.exists(path):
        raise NoteVideoError("フォントファイルが見つかりません: " + str(path))
    try:
        font = ImageFont.truetype(path, int(size), index=index)
    except Exception as e:
        raise NoteVideoError("フォントファイルを読めません: %s (%r)" % (path, e))
    if weight is not None:
        try:
            axes = font.get_variation_axes()
        except Exception:
            axes = []
        if axes:
            vals = []
            for a in axes:
                nm = a.get("name")
                nm = nm.decode() if isinstance(nm, bytes) else nm
                if nm in ("Weight", "wght"):
                    vals.append(min(max(weight, a["minimum"]), a["maximum"]))
                else:
                    vals.append(a["default"])
            font.set_variation_by_axes(vals)
    return font


# ---- 動くものの形 -------------------------------------------------------
def _bezier(p0, p1, p2, p3, n=24):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = map(np.asarray, (p0, p1, p2, p3))
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * (t ** 2) * p2 + (t ** 3) * p3


def note_polygons():
    """八分音符（音符座標: 原点は音符のほぼ中心、y は下向き）。"""
    a, b, tilt = 75.0, 52.0, np.deg2rad(-20.0)
    ang = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    ex, ey = a * np.cos(ang), b * np.sin(ang)
    head = np.stack([ex * np.cos(tilt) - ey * np.sin(tilt) - 55.0,
                     ex * np.sin(tilt) + ey * np.cos(tilt) + 175.0], axis=1)
    stem = np.array([[0.0, -230.0], [17.0, -230.0], [17.0, 165.0], [0.0, 165.0]])
    outer = _bezier((8, -230), (25, -130), (165, -110), (118, 25))
    inner = _bezier((118, 25), (140, -70), (60, -105), (8, -135))
    flag = np.vstack([outer, inner])
    return [head, stem, flag]


POLYS = note_polygons()


class NoteShape(object):
    """八分音符。符頭を中心に回る。"""

    def crop(self, scale, theta_deg):
        """マスク (uint8, 0..255) を、形を含む最小の矩形だけ描いて返す。
        戻り値は (mask, oy, ox)。oy, ox は REGION x REGION の領域の中での矩形の左上。"""
        from PIL import Image, ImageDraw
        n = REGION * SS
        th = np.deg2rad(theta_deg)
        c, s = np.cos(th), np.sin(th)
        piv = np.asarray(PIVOT)
        k = scale * PX_PER_UNIT * SS
        pts = []
        for poly in POLYS:
            q = poly - piv
            r = np.stack([q[:, 0] * c - q[:, 1] * s, q[:, 0] * s + q[:, 1] * c], axis=1) + piv
            pts.append(r * k + n / 2.0)
        allp = np.vstack(pts)
        x0 = max(0, int(np.floor(allp[:, 0].min() / SS)) - 1)
        y0 = max(0, int(np.floor(allp[:, 1].min() / SS)) - 1)
        x1 = min(REGION, int(np.ceil(allp[:, 0].max() / SS)) + 2)
        y1 = min(REGION, int(np.ceil(allp[:, 1].max() / SS)) + 2)
        img = Image.new("L", ((x1 - x0) * SS, (y1 - y0) * SS), 0)
        d = ImageDraw.Draw(img)
        off = np.array([x0 * SS, y0 * SS], dtype=float)
        for xy in pts:
            d.polygon([tuple(p) for p in (xy - off)], fill=255)
        img = img.reduce(SS)
        return np.asarray(img, dtype=np.uint8), y0, x0


class GlyphShape(object):
    """好きな文字。文字の下端の中央を中心に回り、文字の中心を基準に大きさが変わる。
    最初に大きな原版を 1 回だけ描き、コマごとには原版を回転・縮小して使う。"""
    H1 = 360.0       # 倍率 1 のときの文字の高さ（画素）。音符とほぼ同じ
    MAXW1 = 500.0    # 倍率 1 のときの幅の上限（複数の文字を入れたとき用）
    SSO = 1          # 出力に対する描画の拡大率（1 = 等倍。原版を段階的に持つので等倍で足りる）
    LEVELS = (1.0, 0.75, 0.55, 0.40)   # 原版の縮小段階。コマごとに、必要な大きさ以上で最小のものを使う

    def __init__(self, text, font_spec, scale_max, index=0):
        from PIL import Image, ImageDraw
        font_spec, index, _ = font_for(text, font_spec, index)
        probe = load_font(font_spec, 400, index)
        l, t, r, b = probe.getbbox(text, anchor="ls")
        if r - l <= 0 or b - t <= 0:
            raise NoteVideoError("この文字は描けません（空白だけ、または書体に入っていない）: %r" % (text,))
        k = min(self.H1 / float(b - t), self.MAXW1 / float(r - l))
        size = max(8, int(round(400 * k * scale_max * self.SSO)))
        font = load_font(font_spec, size, index)
        l, t, r, b = font.getbbox(text, anchor="ls")
        pad = 4
        img = Image.new("L", (r - l + 2 * pad, b - t + 2 * pad), 0)
        ImageDraw.Draw(img).text((pad - l, pad - t), text, font=font, fill=255, anchor="ls")
        self.scale_max = float(scale_max)
        self.h1 = (b - t) / (self.scale_max * self.SSO)
        # 縮小した原版も作っておく（大きく縮めるとふちが粗くなるので、近い大きさの原版から作る）
        mw, mh = img.size
        self.masters = []
        for f in self.LEVELS:
            if f == 1.0:
                im, fx, fy = img, 1.0, 1.0
            else:
                w2, h2 = max(2, int(round(mw * f))), max(2, int(round(mh * f)))
                im, fx, fy = img.resize((w2, h2), Image.LANCZOS), w2 / float(mw), h2 / float(mh)
            self.masters.append((f, im, (mw / 2.0 * fx, (mh - pad) * fy)))

    def crop(self, scale, theta_deg):
        from PIL import Image
        ss = self.SSO
        n = REGION * ss
        lev = self.masters[0]
        for m in self.masters[1:]:
            if scale <= self.scale_max * m[0]:
                lev = m
        f, master, piv = lev
        self.mw, self.mh = master.size
        k = scale / (self.scale_max * f)      # 原版 → 出力 への倍率（1 以下）
        cx, cy = n / 2.0, n / 2.0 + self.h1 * scale * ss / 2.0   # 回転の中心（文字の下端の中央）
        th = np.deg2rad(theta_deg)
        c, s = np.cos(th), np.sin(th)
        q = np.array([[0, 0], [self.mw, 0], [self.mw, self.mh], [0, self.mh]], dtype=float) - np.asarray(piv)
        ox_ = (q[:, 0] * c - q[:, 1] * s) * k + cx
        oy_ = (q[:, 0] * s + q[:, 1] * c) * k + cy
        x0 = max(0, int(np.floor(ox_.min() / ss)) - 1)
        y0 = max(0, int(np.floor(oy_.min() / ss)) - 1)
        x1 = min(REGION, int(np.ceil(ox_.max() / ss)) + 2)
        y1 = min(REGION, int(np.ceil(oy_.max() / ss)) + 2)
        if x1 <= x0 or y1 <= y0:
            return np.zeros((2, 2), dtype=np.uint8), 0, 0
        ux, uy = x0 * ss - cx, y0 * ss - cy
        coef = (c / k, s / k, piv[0] + (ux * c + uy * s) / k,
                -s / k, c / k, piv[1] + (-ux * s + uy * c) / k)
        img = master.transform(((x1 - x0) * ss, (y1 - y0) * ss), Image.AFFINE, coef, resample=Image.BICUBIC)
        if ss > 1:
            img = img.reduce(ss)
        return np.asarray(img, dtype=np.uint8), y0, x0


def make_shape(cfg):
    if cfg.symbol:
        return GlyphShape(cfg.symbol, cfg.symbol_font, cfg.scale_max)
    return NoteShape()


# ---- 背景と文字 -------------------------------------------------------
def _dim(arr, dim):
    if dim and dim > 0:
        k = int(round((1.0 - min(1.0, float(dim))) * 256))      # 整数の掛け算（小数で計算するより速い）
        return ((arr.astype(np.uint16) * k) >> 8).astype(np.uint8)
    return arr


def to_yuv709(vf):
    """RGB のフレームを yuv420p にする。変換式は REC.709、値の範囲は限定レンジ (16-235)。
    指定しないと標準画質用の式 (BT.601) が使われ、1920x1080 の動画を REC.709 とみなす
    再生ソフトや YouTube で色がずれる。write_mp4 が mp4 に付ける札と揃えてある。"""
    from av.video.reformatter import Colorspace, ColorRange
    # PyAV 15 は src と dst の規格が違うときだけ指定を反映するので、src に別の値を明示する
    # （入力が RGB のとき src の値は計算に使われない）。
    return vf.reformat(format="yuv420p", src_colorspace=Colorspace.ITU601,
                       dst_colorspace=Colorspace.ITU709, dst_color_range=ColorRange.MPEG)


def _src_colorspace(frame):
    """背景の映像のコマが、どの変換式で作られているか。札があればそれに従い、
    無ければ高さ 720 以上は REC.709、それ未満は BT.601 とみなす（再生ソフトの慣例と同じ）。"""
    from av.video.reformatter import Colorspace
    cs = int(frame.colorspace) if frame.colorspace is not None else 2
    if cs == 1:
        return Colorspace.ITU709
    if cs in (5, 6):
        return Colorspace.ITU601
    return Colorspace.ITU709 if frame.height >= 720 else Colorspace.ITU601


def _cover_frame(frame, size=(WIDTH, HEIGHT)):
    """映像の 1 コマを、画面いっぱいに拡大して中央を切り出した RGB (height x width x 3) にする。"""
    width, height = size
    sw, sh = frame.width, frame.height
    k = max(width / float(sw), height / float(sh))
    w = max(width, int(np.ceil(sw * k / 2.0)) * 2)
    h = max(height, int(np.ceil(sh * k / 2.0)) * 2)
    # PyAV 15 は src と dst の規格が違うときだけ指定を反映する（同じ値や片方だけだと BT.601 のまま。実測で確認）。
    # 出力が RGB のとき dst の値は計算に使われないので、src と違う値を渡して指定を効かせる。
    from av.video.reformatter import Colorspace
    cs = _src_colorspace(frame)
    other = Colorspace.ITU601 if cs == Colorspace.ITU709 else Colorspace.ITU709
    arr = frame.reformat(width=w, height=h, format="rgb24", src_colorspace=cs, dst_colorspace=other).to_ndarray()
    y0, x0 = (h - height) // 2, (w - width) // 2
    return arr[y0:y0 + height, x0:x0 + width]


def first_video_frame(path, size=(WIDTH, HEIGHT)):
    import av
    try:
        c = av.open(path)
        if len(c.streams.video) == 0:
            raise NoteVideoError("背景の映像に映像が入っていません: " + path)
        for f in c.decode(c.streams.video[0]):
            arr = np.ascontiguousarray(_cover_frame(f, size))
            c.close()
            return arr
    except NoteVideoError:
        raise
    except Exception as e:
        raise NoteVideoError("背景の映像を読めません: %s (%r)" % (path, e))
    raise NoteVideoError("背景の映像にコマがありません: " + path)


def base_background(cfg):
    """文字を載せる前の背景 1 枚 (uint8, height x width x 3)。映像のときは最初のコマ。"""
    width, height = frame_size(cfg)
    if cfg.bg_video:
        return _dim(first_video_frame(cfg.bg_video, (width, height)), cfg.bg_dim).copy()
    if cfg.bg_image:
        from PIL import Image, ImageOps
        try:
            with Image.open(cfg.bg_image) as source:
                im = ImageOps.exif_transpose(source).convert("RGB")
        except Exception as e:
            raise NoteVideoError("背景の画像を読めません: %s (%r)" % (cfg.bg_image, e))
        fit = getattr(cfg, "bg_fit", "fill")
        if fit == "height" and im.width * height < im.height * width:
            size = (max(1, round(im.width * height / im.height)), height)
        elif fit == "width" and im.height * width < im.width * height:
            size = (width, max(1, round(im.height * width / im.width)))
        else:
            size = None
        if size is None:
            im = ImageOps.fit(im, (width, height), Image.LANCZOS)
            return _dim(np.asarray(im, dtype=np.uint8), cfg.bg_dim).copy()
        w, h = size
        x, y = (width - w) // 2, (height - h) // 2
        photo = _dim(np.asarray(im.resize(size, Image.LANCZOS), dtype=np.uint8), cfg.bg_dim)
        canvas = np.empty((height, width, 3), dtype=np.uint8)
        canvas[:] = cfg.title_color
        canvas[y:y + h, x:x + w] = photo
        return canvas
    arr = np.empty((height, width, 3), dtype=np.uint8)
    arr[:] = np.asarray(cfg.bg, dtype=np.uint8)
    return arr


def _spec_size(f, size):
    """font_for の戻り値 (書体, 番号, 太さ) を load_font の引数の並び (書体, 大きさ, 番号, 太さ) にする。"""
    return f[0], size, f[1], f[2]


def text_patches(cfg):
    """タイトルと下の文字を、貼り付け用の部品にする。
    戻り値は [(y0, y1, x0, x1, alpha (h, w, 1) float32, 色 (3,) float32), ...]。"""
    from PIL import Image, ImageDraw
    width, height = frame_size(cfg)
    text_y = round(TEXT_CY * height / HEIGHT)
    out = []
    probe = ImageDraw.Draw(Image.new("L", (width, height), 0))

    outline = int(round(getattr(cfg, "outline", 0) or 0))
    outline_color = getattr(cfg, "outline_color", None) or [0, 0, 0]

    def put(text, font, xy, anchor, color):
        if outline > 0:
            # 縁取り: 文字を外側に outline 画素だけ太らせた形を、縁取りの色で先に置く。
            # 文字の縁が背景の色と直接混ざらなくなる（動画の圧縮で縁が別の色ににじむのを防ぐ）。
            img = Image.new("L", (width, height), 0)
            ImageDraw.Draw(img).text(xy, text, font=font, fill=255, anchor=anchor,
                                     stroke_width=outline, stroke_fill=255)
            bb = img.getbbox()
            if bb is not None:
                x0, y0, x1, y1 = bb
                a = np.asarray(img.crop(bb), dtype=np.float32)[:, :, None] / 255.0
                out.append((y0, y1, x0, x1, a, np.asarray(outline_color, dtype=np.float32)))
        img = Image.new("L", (width, height), 0)
        ImageDraw.Draw(img).text(xy, text, font=font, fill=255, anchor=anchor)
        bb = img.getbbox()
        if bb is None:
            return
        x0, y0, x1, y1 = bb
        a = np.asarray(img.crop(bb), dtype=np.float32)[:, :, None] / 255.0
        out.append((y0, y1, x0, x1, a, np.asarray(color, dtype=np.float32)))

    text_bottom = None
    if cfg.text:
        font = load_font(*_spec_size(font_for(cfg.text, cfg.font, cfg.font_index, cfg.font_weight), cfg.font_size))
        # ベースのペダルを描くときは、下の文字を少し上げる（タイトルの位置は、上げる前の文字の位置から決める）
        text_cy = text_y - (PEDAL_TEXT_SHIFT if getattr(cfg, "bass_pedals", False) else 0)
        put(cfg.text, font, (width / 2.0, text_cy), "mm", cfg.text_color)
        text_bottom = probe.textbbox((width / 2.0, text_y), cfg.text, font=font, anchor="mm")[3]
    if cfg.title:
        size = int(cfg.title_size)
        tf = font_for(cfg.title, cfg.font, cfg.font_index, cfg.font_weight)
        while True:
            font = load_font(*_spec_size(tf, size))
            if probe.textlength(cfg.title, font=font) <= TITLE_MAX_W * width / WIDTH or size <= (30 if width == WIDTH else 1):
                break
            size = max(1, size - 2)
        if text_bottom is not None:
            # 下の文字の下端から画面の下端までの余白と、タイトルの上端から画面の上端までの余白を揃える
            margin = height - text_bottom
            ink_top = probe.textbbox((width / 2.0, 0), cfg.title, font=font, anchor="mt")[1]
            put(cfg.title, font, (width / 2.0, margin - ink_top), "mt", cfg.title_color)
        else:
            put(cfg.title, font, (width / 2.0, TITLE_CY * height / HEIGHT), "mm", cfg.title_color)
    return out


def apply_patches(arr, patches):
    """arr（書き込める RGB の配列）に文字の部品を重ねる。"""
    for y0, y1, x0, x1, a, col in patches:
        sub = arr[y0:y1, x0:x1].astype(np.float32)
        arr[y0:y1, x0:x1] = (sub * (1 - a) + col * a + 0.5).astype(np.uint8)
    return arr


def make_background(cfg):
    """背景に文字を描いた 1 枚（uint8, HEIGHT x WIDTH x 3）。"""
    return apply_patches(base_background(cfg), text_patches(cfg))


def region_origin(note_y, width=WIDTH, height=HEIGHT):
    """動くものを描く正方形領域の左上 (y0, x0)。"""
    y0 = max(0, min(height - REGION, round(note_y * height / HEIGHT) - REGION // 2))
    x0 = (width - REGION) // 2
    return y0, x0


def paste_shape(arr, crop, oy, ox, rgb, note_y):
    """arr（書き込める RGB の配列）に、色 rgb の形（矩形のマスク crop）を重ねる。"""
    y0, x0 = region_origin(note_y, arr.shape[1], arr.shape[0])
    ys, xs = y0 + oy, x0 + ox
    h, w = crop.shape
    m = crop.astype(np.float32)[:, :, None] / 255.0
    sub = arr[ys:ys + h, xs:xs + w].astype(np.float32)
    arr[ys:ys + h, xs:xs + w] = (sub * (1 - m) + np.asarray(rgb, dtype=np.float32) * m + 0.5).astype(np.uint8)
    return arr


def pedal_box(height, width):
    top, bottom, left, right = PEDAL_BOX
    x = (width - WIDTH) // 2
    y = height - HEIGHT
    return top + y, bottom + y, left + x, right + x


def pedal_layers(lit_color):
    """ベースのペダルの絵。PEDAL_N + 1 枚の RGBA (float32, 高さ x 幅 x 4, 不透明度は 0〜1) のリスト。
    0 番はどれも光っていない絵、k + 1 番は k 番目のペダル（0 = いちばん低い C）が光っている絵。"""
    from PIL import Image, ImageDraw
    y0, y1, x0, x1 = PEDAL_BOX
    h, w = y1 - y0, x1 - x0
    s = SS
    board = 15 * PEDAL_PITCH
    bx = (w - board) // 2
    naturals = [k for k in range(PEDAL_N) if k % 12 in (0, 2, 4, 5, 7, 9, 11)]
    pos = {k: i for i, k in enumerate(naturals)}
    out = []
    for lit in range(-1, PEDAL_N):
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for k in naturals:
            xa = bx + pos[k] * PEDAL_PITCH + (PEDAL_PITCH - PEDAL_W) // 2
            col = tuple(lit_color) if k == lit else PEDAL_NATURAL
            d.rounded_rectangle([xa * s, 5 * s, (xa + PEDAL_W) * s, (5 + PEDAL_H) * s], radius=8 * s,
                                fill=col + (255,), outline=PEDAL_EDGE + (255,), width=2 * s)
        for k in range(PEDAL_N):
            if k in pos:
                continue
            xc = bx + (pos[k - 1] + 1) * PEDAL_PITCH          # 左隣の白いペダルと右隣の白いペダルの境目
            col = tuple(lit_color) if k == lit else PEDAL_SHARP
            d.rounded_rectangle([(xc - PEDAL_SHARP_W // 2) * s, 5 * s, (xc + PEDAL_SHARP_W // 2) * s, (5 + PEDAL_SHARP_H) * s],
                                radius=6 * s, fill=col + (255,), outline=PEDAL_EDGE + (255,), width=2 * s)
        a = np.asarray(img.resize((w, h), Image.LANCZOS), dtype=np.float32)
        a[:, :, 3] /= 255.0
        out.append(a)
    return out


def paste_pedals(arr, layer):
    """arr（書き込める RGB の配列、画面全体）に、ペダルの絵 1 枚を重ねる。"""
    y0, y1, x0, x1 = pedal_box(*arr.shape[:2])
    a = layer[:, :, 3:4]
    sub = arr[y0:y1, x0:x1].astype(np.float32)
    arr[y0:y1, x0:x1] = (sub * (1 - a) + layer[:, :, :3] * a + 0.5).astype(np.uint8)
    return arr


def preview_image(cfg, scale=1.1, level=0.6):
    """設定の見た目を確かめるための 1 枚（RGB）。動くものは右に振れた位置。"""
    arr = make_background(cfg)
    if getattr(cfg, "bass_pedals", False):
        paste_pedals(arr, pedal_layers(cfg.pedal_color)[1 + 4])     # 見本として E のペダルを光らせる
    crop, oy, ox = make_shape(cfg).crop(scale, cfg.swing)
    return paste_shape(arr, crop, oy, ox, level_to_rgb(np.array([level]), cfg.note_colors)[0], cfg.note_y)


class FrameMaker(object):
    """背景が動かないとき用。コマを yuv420p の映像フレームとして作る。
    背景の RGB→YUV 変換は最初に 1 回だけ行う。コマごとには、動くものを含む
    小さな矩形だけを変換して貼り、フレームを作ったら矩形を背景に戻す。"""

    def __init__(self, bg, note_y, pedal=None):
        """pedal は、ペダルの絵 (pedal_layers の戻り値) か None。"""
        import av
        self.bg = bg if pedal is None else bg.copy()
        height, width = bg.shape[:2]
        self.origin = region_origin(note_y, width, height)
        self.pedal_box = pedal_box(height, width)
        f = to_yuv709(av.VideoFrame.from_ndarray(bg, format="rgb24"))
        self.bg_yuv = f.to_ndarray().copy()
        self.buf = self.bg_yuv.copy()
        self.bg_planes = self._planes(self.bg_yuv, height, width)
        self.planes = self._planes(self.buf, height, width)
        self.pedal_rgb = None
        self.pedal_state = None
        if pedal is not None:
            # ペダルの矩形を、光り方ごとに、背景に重ねた RGB と YUV で用意しておく。
            # コマごとには、光り方が変わったときだけ、矩形を「背景」ごと差し替える。
            y0, y1, x0, x1 = self.pedal_box
            base = bg[y0:y1, x0:x1].astype(np.float32)
            self.pedal_rgb, self.pedal_yuv = [], []
            for layer in pedal:
                a = layer[:, :, 3:4]
                rgb = np.ascontiguousarray((base * (1 - a) + layer[:, :, :3] * a + 0.5).astype(np.uint8))
                yuv = to_yuv709(av.VideoFrame.from_ndarray(rgb, format="rgb24")).to_ndarray().copy()
                self.pedal_rgb.append(rgb)
                self.pedal_yuv.append(self._planes(yuv, y1 - y0, x1 - x0))
            self.set_pedal(-1)

    def set_pedal(self, state):
        """光らせるペダルを替える。state は 0〜PEDAL_N-1、どれも光らせないときは -1。"""
        if self.pedal_rgb is None or state == self.pedal_state:
            return
        y0, y1, x0, x1 = self.pedal_box
        self.bg[y0:y1, x0:x1] = self.pedal_rgb[state + 1]
        pY, pU, pV = self.pedal_yuv[state + 1]
        for Y, U, V in (self.bg_planes, self.planes):
            Y[y0:y1, x0:x1] = pY
            U[y0 // 2:y1 // 2, x0 // 2:x1 // 2] = pU
            V[y0 // 2:y1 // 2, x0 // 2:x1 // 2] = pV
        self.pedal_state = state

    @staticmethod
    def _planes(arr, h, w):
        flat = arr.reshape(-1)
        n = h * w
        q = (h // 2) * (w // 2)
        return (flat[:n].reshape(h, w), flat[n:n + q].reshape(h // 2, w // 2), flat[n + q:n + 2 * q].reshape(h // 2, w // 2))

    def frame(self, crop, oy, ox, rgb):
        import av
        y0, x0 = self.origin
        ys, xs = y0 + oy, x0 + ox
        h, w = crop.shape
        # 矩形を偶数座標に揃え、周りに背景の余白を付ける（色差の間引きが背景と同じ値になるように）
        ya = max(0, ((ys - 4) // 2) * 2)
        xa = max(0, ((xs - 4) // 2) * 2)
        yb = min(self.bg.shape[0], ((ys + h + 5) // 2) * 2)
        xb = min(self.bg.shape[1], ((xs + w + 5) // 2) * 2)
        ph, pw = yb - ya, xb - xa
        m = np.zeros((ph, pw, 1), dtype=np.float32)
        m[ys - ya:ys - ya + h, xs - xa:xs - xa + w, 0] = crop.astype(np.float32) / 255.0
        patch = self.bg[ya:yb, xa:xb].astype(np.float32)
        patch = (patch * (1 - m) + np.asarray(rgb, dtype=np.float32) * m + 0.5).astype(np.uint8)
        py = to_yuv709(av.VideoFrame.from_ndarray(np.ascontiguousarray(patch), format="rgb24")).to_ndarray()
        pY, pU, pV = self._planes(py, ph, pw)
        Y, U, V = self.planes
        Y[ya:yb, xa:xb] = pY
        U[ya // 2:yb // 2, xa // 2:xb // 2] = pU
        V[ya // 2:yb // 2, xa // 2:xb // 2] = pV
        vf = av.VideoFrame.from_ndarray(self.buf, format="yuv420p")
        bY, bU, bV = self.bg_planes
        Y[ya:yb, xa:xb] = bY[ya:yb, xa:xb]
        U[ya // 2:yb // 2, xa // 2:xb // 2] = bU[ya // 2:yb // 2, xa // 2:xb // 2]
        V[ya // 2:yb // 2, xa // 2:xb // 2] = bV[ya // 2:yb // 2, xa // 2:xb // 2]
        return vf


def frame_stream(bg, shape, scale, theta, rgb, nframes, note_y, pedal=None, pedal_state=None):
    """背景が動かないとき: コマ（yuv420p の映像フレーム）を順番に返す。
    pedal（ペダルの絵）と pedal_state（コマごとの、光らせるペダルの番号。-1 は無し）は、ペダルを描くときだけ渡す。"""
    fm = FrameMaker(bg, note_y, pedal)
    for i in range(nframes):
        if pedal is not None:
            fm.set_pedal(int(pedal_state[i]))
        crop, oy, ox = shape.crop(scale[i], theta[i])
        yield fm.frame(crop, oy, ox, rgb[i])


def bg_video_frames(path, fps, nframes, dim, size=(WIDTH, HEIGHT)):
    """背景の映像から、出力の各コマに使う RGB の配列（書き込める）を順番に返す。
    映像が曲より短ければ先頭から繰り返す。"""
    import av
    i = 0
    while i < nframes:
        c = av.open(path)
        vs = c.streams.video[0]
        start_i = i
        t0 = None
        prev = None
        for f in c.decode(vs):
            if f.pts is None:
                continue
            t = float(f.pts * vs.time_base)
            if t0 is None:
                t0 = t
            if prev is not None:
                arr = None
                # 次のコマの時刻より前の出力コマには、手前のコマを使う
                while i < nframes and (i - start_i) / float(fps) < (t - t0):
                    if arr is None:
                        arr = _dim(_cover_frame(prev, size), dim)
                    yield arr.copy()
                    i += 1
            prev = f
            if i >= nframes:
                break
        c.close()
        if prev is None:
            raise NoteVideoError("背景の映像にコマがありません: " + path)
        if i < nframes and (i == start_i or prev is not None):
            # 最後のコマを 1 回出してから先頭に戻る
            yield _dim(_cover_frame(prev, size), dim).copy()
            i += 1


def video_frame_stream(cfg, shape, patches, scale, theta, rgb, nframes, pedal=None, pedal_state=None):
    """背景が映像のとき: コマ（RGB の配列）を順番に返す。"""
    for i, arr in enumerate(bg_video_frames(cfg.bg_video, cfg.fps, nframes, cfg.bg_dim, frame_size(cfg))):
        apply_patches(arr, patches)
        if pedal is not None:
            paste_pedals(arr, pedal[int(pedal_state[i]) + 1])
        crop, oy, ox = shape.crop(scale[i], theta[i])
        yield paste_shape(arr, crop, oy, ox, rgb[i], cfg.note_y)


# ---- 音の解析 ---------------------------------------------------------
def decode_mono(path, sr):
    import av
    c = av.open(path)
    if len(c.streams.audio) == 0:
        raise NoteVideoError("音声が入っていません: " + path)
    s = c.streams.audio[0]
    rs = av.AudioResampler(format="flt", layout="mono", rate=sr)
    buf = []
    for f in c.decode(s):
        for g in rs.resample(f):
            buf.append(g.to_ndarray()[0])
    for g in rs.resample(None):
        buf.append(g.to_ndarray()[0])
    c.close()
    if not buf:
        raise NoteVideoError("音声を読めません: " + path)
    return np.concatenate(buf)


def bass_notes(path):
    """ベースの音を取り出す。戻り値は [(始まりの秒, 終わりの秒, 高さ (MIDI 番号)), ...]。
    打楽器の成分を除き、BASS_LP_HZ より下だけを残して、単音の高さを追う (pYIN)。
    高さが定まらないところ、音が弱いところ、BASS_MIN_S より短い音は入れない（分からないところは表示しない）。"""
    import librosa
    import scipy.signal
    sr, hop = 22050, 512
    y = decode_mono(path, sr)
    yh = librosa.effects.harmonic(y)
    sos = scipy.signal.butter(6, BASS_LP_HZ, btype="low", fs=sr, output="sos")
    yl = scipy.signal.sosfiltfilt(sos, yh).astype(np.float32)
    f0, voiced, _ = librosa.pyin(yl, fmin=BASS_FMIN, fmax=BASS_FMAX, sr=sr, frame_length=4096, hop_length=hop)
    t = librosa.times_like(f0, sr=sr, hop_length=hop)
    rms = librosa.feature.rms(y=yl, frame_length=4096, hop_length=hop)[0][:len(f0)]
    pos = rms[rms > 0]
    ok = voiced & (rms > 0.1 * (np.median(pos) if len(pos) else 0.0))
    midi = np.where(ok, np.round(librosa.hz_to_midi(np.where(ok, f0, 440.0))), -1).astype(int)
    runs = []
    i = 0
    while i < len(midi):
        j = i
        while j + 1 < len(midi) and midi[j + 1] == midi[i]:
            j += 1
        if midi[i] >= 0:
            runs.append([float(t[i]), float(t[j]) + hop / float(sr), int(midi[i])])
        i = j + 1
    merged = []
    for r in runs:
        if merged and merged[-1][2] == r[2] and r[0] - merged[-1][1] <= BASS_GAP_S:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [(a, b, m) for a, b, m in merged if b - a >= BASS_MIN_S]


def pedal_states(notes, frame_t):
    """ベースの音のリストから、コマごとの「光らせるペダルの番号」(0〜PEDAL_N-1、無いときは -1) を作る。
    ペダルは 2 オクターブ。C1 始まりと C2 始まりのうち、鳴っている時間を多く収められるほうを選び、
    収まらない音はオクターブ単位で寄せる。戻り値は (番号の配列, いちばん低いペダルの MIDI 番号)。"""
    def covered(base):
        return sum(b - a for a, b, m in notes if base <= m <= base + PEDAL_N - 1)
    base = max((24, 36), key=covered)
    state = np.full(len(frame_t), -1, dtype=int)
    for a, b, m in notes:
        while m < base:
            m += 12
        while m > base + PEDAL_N - 1:
            m -= 12
        state[(frame_t >= a) & (frame_t < b)] = m - base
    return state, base


def repeated_section_bar(waveform, sr):
    """テンポを仮定せず反復区間を探し、両区間で音名の並びが戻る周期を調べる。"""
    import librosa
    from scipy.ndimage import uniform_filter1d
    from scipy.signal import find_peaks

    rate, hop = 11025, 1102
    dt = hop / rate
    if waveform.shape[-1] < 16 * sr:
        return None
    mono = librosa.resample(librosa.to_mono(waveform), orig_sr=sr, target_sr=rate)
    chroma = librosa.feature.chroma_stft(y=mono, sr=rate, n_fft=4096, hop_length=hop, tuning=0)
    chroma -= chroma.mean(axis=1, keepdims=True)
    chroma /= np.maximum(np.linalg.norm(chroma, axis=0), 1e-6)
    best_score, best = 0.0, None
    for offset in range(80, chroma.shape[1] - 80):
        similarity = np.sum(chroma[:, :-offset] * chroma[:, offset:], axis=0)
        matching = uniform_filter1d(similarity, 41, mode="constant") > 0.54
        edges = np.flatnonzero(np.diff(np.r_[False, matching, False]))
        for start, end in edges.reshape(-1, 2):
            length = min(end - start, offset)
            if length < 66:
                continue
            score = similarity[start:start + length].sum()
            if score > best_score:
                best_score, best = score, (start, start + length, offset)
    if best is None:
        return None
    start, end, offset = best
    # 反復の開始間隔には別セクションも含まれるので、各区間の内部で周期を測る。
    clips = [chroma[:, start:end], chroma[:, start + offset:end + offset]]
    lags = np.arange(int(np.floor(4 * 60 / 180 / dt)), int(np.ceil(4 * 60 / 60 / dt)) + 1)
    # 曲全体でも半小節・1小節・2小節に独立した山があるか確認する。
    # 単一の反復区間だけでは、フレーズの長さを小節と取り違えることがある。
    offsets = np.arange(1, 2 * lags[-1] + 2)
    similarity = np.array([np.sum(chroma[:, :-k] * chroma[:, k:], axis=0).mean()
                           for k in offsets])
    peaks, props = find_peaks(similarity, prominence=0.01)
    times = offsets[peaks] * dt
    strengths = props["prominences"]
    supported = []
    for i in np.flatnonzero((times >= 4 * 60 / 180) & (times <= 4 * 60 / 60)):
        half = np.argmin(np.abs(times - times[i] / 2))
        double = np.argmin(np.abs(times - 2 * times[i]))
        if abs(times[half] - times[i] / 2) <= dt and abs(times[double] / 2 - times[i]) <= dt:
            supported.append((min(strengths[half], strengths[i], strengths[double]), double))
    if supported:
        _, double = max(supported)
        bar = times[double] / 2
        return start * dt, end * dt, offset * dt, bar, dt / 4

    scores = np.array([np.mean([np.sum(clip[:, :-lag] * clip[:, lag:], axis=0).mean()
                                for clip in clips]) for lag in lags])
    peaks, _ = find_peaks(scores, height=0.1, prominence=0.05)
    if len(peaks):
        bar = lags[peaks[np.argmax(scores[peaks])]] * dt
        return start * dt, end * dt, offset * dt, bar, dt

    # 1小節だけでは曖昧なとき、1・2・3小節の周期を反復区間と全曲で独立に照合する。
    candidates = np.arange(4 * 60 / 180, 4 * 60 / 60, dt / 20)
    profiles = []
    for clip in [*clips, chroma]:
        offsets = np.arange(1, min(clip.shape[1] // 2, 3 * lags[-1] + 2))
        similarity = [np.sum(clip[:, :-k] * clip[:, k:], axis=0).mean() for k in offsets]
        profiles.append(np.mean([np.interp(m * candidates, offsets * dt, similarity, right=np.nan)
                                 for m in (1, 2, 3)], axis=0))
    repeated = (profiles[0] + profiles[1]) / 2
    whole = profiles[2]
    matched = []
    local_peaks, _ = find_peaks(repeated, prominence=0.02)
    global_peaks, _ = find_peaks(whole, prominence=0.02)
    for i in local_peaks:
        if np.any(np.abs(candidates[global_peaks] - candidates[i]) <= dt):
            matched.append(i)
    bar = None
    if matched:
        i = max(matched, key=lambda k: repeated[k] + whole[k])
        bar = candidates[i]
    elif not np.all(np.isfinite(repeated)):
        # 短い反復では3小節分を比べられないことがある。全曲から得た候補を、
        # 両方の反復区間で実測できる2小節先のピークと照合する。
        offsets = np.arange(1, 2 * (end - start) // 3)
        similarities = [np.array([np.sum(clip[:, :-k] * clip[:, k:], axis=0).mean()
                                  for k in offsets]) for clip in clips]
        peak_times = [offsets[find_peaks(values, height=0)[0]] * dt
                      for values in similarities]
        shared_peaks, _ = find_peaks(np.mean(similarities, axis=0), height=0, prominence=0.02)
        peak_times.append(offsets[shared_peaks] * dt)
        for i in sorted(global_peaks, key=lambda k: whole[k], reverse=True):
            if all(np.any(np.abs(times - 2 * candidates[i]) <= dt) for times in peak_times):
                # 各区間の2小節ピークを1小節に換算。時間ビンの半幅も2で割る。
                bar = float(np.mean([times[np.argmin(np.abs(times - 2 * candidates[i]))]
                                     for times in peak_times[:2]])) / 2
                return start * dt, end * dt, offset * dt, bar, dt / 4
    return start * dt, end * dt, offset * dt, bar, dt / 3


def waveform_tempo(waveform, sr, bar_hint=None):
    """各チャンネルの全サンプルから自己相関を求め、60〜180 BPM の最高ピークを選ぶ。"""
    from scipy import fft

    lo = (sr + 2) // 3
    hi = min(sr, waveform.shape[-1] - 2)
    if hi < lo:
        return 0.0
    # 必要なラグまでゼロ詰めし、循環相関の折り返しを避ける。
    size = fft.next_fast_len(waveform.shape[-1] + hi + 1, real=True)
    ac = np.zeros(hi + 2)
    for channel in waveform:
        spectrum = fft.rfft(channel, n=size)
        power = np.square(spectrum.real)
        power += np.square(spectrum.imag)
        ac += fft.irfft(power, n=size)[:hi + 2]
    candidates = np.arange(lo, hi + 1)
    peaks = candidates[(ac[candidates] > ac[candidates - 1])
                       & (ac[candidates] >= ac[candidates + 1]) & (ac[candidates] > 0)]
    if not len(peaks):
        return 0.0
    if bar_hint is not None:
        bar, resolution = bar_hint
        supported = peaks[np.abs(4 * peaks / sr - bar) <= resolution]
        if len(supported):
            peaks = supported
    lag = peaks[np.argmax(ac[peaks])]
    return 60.0 * sr / lag


def detect_beats(path):
    grid, _ = detect_beats_with_repeat(path)
    return grid


def detect_beats_with_repeat(path):
    """元の波形でテンポを決めてから、そのテンポを使って拍時刻を求める。"""
    import av
    import librosa

    with av.open(path) as source:
        if not source.streams.audio:
            raise NoteVideoError("音声が入っていません: " + path)
        stream = source.streams.audio[0]
        sr = stream.rate
        # チャンネルと標本化周波数を保ち、サンプルの表現だけ浮動小数点にそろえる。
        pcm = av.AudioResampler(format="fltp", layout=stream.layout, rate=sr)
        chunks = [frame.to_ndarray() for original in source.decode(stream) for frame in pcm.resample(original)]
        chunks.extend(frame.to_ndarray() for frame in pcm.resample(None))
    if not chunks:
        raise NoteVideoError("音声を読めません: " + path)
    waveform = np.concatenate(chunks, axis=1)
    del chunks
    repeat = repeated_section_bar(waveform, sr)
    tempo = waveform_tempo(waveform, sr, repeat[3:] if repeat is not None and repeat[3] is not None else None)
    note = "全曲の音声波形の自己相関から判定"
    if repeat is not None:
        start, end, offset, bar, _ = repeat
        note += "。反復区間 %.1f–%.1f 秒と %.1f–%.1f 秒" % (
            start, end, start + offset, end + offset)
        if bar is not None:
            note += "、4拍1小節の候補 %.2f 秒" % bar
    if tempo == 0:
        return (tempo, np.empty(0), "音声波形の自己相関にピークがありません"), repeat

    # テンポはここで確定済み。立ち上がりは音声の中で拍の位置を探すためだけに使う。
    beat_sr, hop = 22050, 512
    mono = librosa.to_mono(waveform)
    if sr != beat_sr:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=beat_sr)
    onset = librosa.onset.onset_strength(y=mono, sr=beat_sr, hop_length=hop)
    _, beats = librosa.beat.beat_track(onset_envelope=onset, sr=beat_sr, hop_length=hop, bpm=tempo)
    return (tempo, librosa.frames_to_time(beats, sr=beat_sr, hop_length=hop), note), repeat


def analyze(path, hf_lo, *, beat_grid=None):
    import av
    import librosa
    try:
        c = av.open(path)
    except Exception as e:
        raise NoteVideoError("入力を開けません: %s (%r)" % (path, e))
    if len(c.streams.audio) == 0:
        raise NoteVideoError("音声が入っていません: " + path)
    s = c.streams.audio[0]
    info = dict(codec=s.codec_context.name, rate=s.rate, channels=s.codec_context.channels,
                bit_rate=s.bit_rate, streams=[(x.type, x.codec_context.name) for x in c.streams])
    c.close()

    tempo, beats, info["beat_note"] = detect_beats(path) if beat_grid is None else beat_grid
    sr = 22050
    y = decode_mono(path, sr)
    info["duration"] = len(y) / float(sr)

    hop = 256
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0]
    rms_t = np.arange(len(rms)) * hop / sr

    # 高い音のパワー（線形）
    yh = decode_mono(path, HF_SR)
    hop_h = 512
    S = np.abs(librosa.stft(yh, n_fft=2048, hop_length=hop_h)) ** 2
    freqs = librosa.fft_frequencies(sr=HF_SR, n_fft=2048)
    hf = S[freqs >= hf_lo].sum(axis=0)
    hf_t = np.arange(len(hf)) * hop_h / HF_SR
    return dict(info=info, tempo=tempo, beats=beats, rms_t=rms_t, rms=rms, hf_t=hf_t, hf=hf)


def swing_angle(frame_t, beats, swing_deg, tempo=None):
    """1 拍ごと（110 BPM を超えたら 2 拍ごと）に反対側の端に達する振れ角。拍が 2 個未満なら振らない。"""
    if len(beats) < 2:
        return np.zeros_like(frame_t)
    period = float(np.median(np.diff(beats)))
    k = np.arange(len(beats), dtype=float)
    ph = np.interp(frame_t, beats, k)
    ph = np.where(frame_t < beats[0], (frame_t - beats[0]) / period, ph)
    ph = np.where(frame_t > beats[-1], k[-1] + (frame_t - beats[-1]) / period, ph)
    if tempo is not None and tempo > 110:
        ph *= 0.5
    return swing_deg * np.cos(np.pi * ph)


def _follow(x, dt, attack_s, release_s, start):
    ka = 1.0 - np.exp(-dt / attack_s)
    kr = 1.0 - np.exp(-dt / release_s)
    env = np.empty_like(x, dtype=float)
    e = float(start)
    for i, v in enumerate(x):
        e += (ka if v > e else kr) * (v - e)
        env[i] = e
    return env


def loudness_scale(frame_t, rms_t, rms, scale_min, scale_max):
    """フレームごとの倍率。立ち上がりは速く、下がりはゆっくり追従させる。"""
    env = _follow(rms, rms_t[1] - rms_t[0], ATTACK_S, RELEASE_S, 0.0)
    lo, hi = np.percentile(env, [5, 99])
    if hi <= lo:
        return np.full_like(frame_t, (scale_min + scale_max) / 2.0)
    x = np.clip((env - lo) / (hi - lo), 0.0, 1.0)
    return scale_min + (scale_max - scale_min) * np.interp(frame_t, rms_t, x)


def hf_level(frame_t, hf_t, hf):
    """フレームごとの高い音のレベル 0..1。パワーそのもの（線形）を使う。"""
    lo = float(hf.min())
    hi = float(np.percentile(hf, HF_PCT_HI))
    if hi <= lo:
        return np.zeros_like(frame_t), (lo, hi)
    x = np.clip((hf - lo) / (hi - lo), 0.0, 1.0)
    env = _follow(x, hf_t[1] - hf_t[0], HF_ATTACK_S, HF_RELEASE_S, x[0])
    return np.interp(frame_t, hf_t, env), (lo, hi)


def level_to_rgb(level, stops=NOTE_STOPS):
    """0..1 を stops の色に線形補間（連続）。戻り値は (n, 3) の float。"""
    stops = np.asarray(stops, dtype=np.float32).reshape(-1, 3)
    pos = np.linspace(0.0, 1.0, len(stops))
    return np.stack([np.interp(level, pos, stops[:, c]) for c in range(3)], axis=1)


# ---- mp4 の書き出し ---------------------------------------------------
def write_mp4(src, dst, nframes, frames, fps, whole_audio=True, progress=True, on_progress=None, size=(WIDTH, HEIGHT)):
    """frames（コマを順に返すもの）を符号化し、src の音声パケットを復号せずに dst へ書き写す。
    戻り値は書いた音声データの md5。"""
    import av
    inp = av.open(src)
    a_in = inp.streams.audio[0]
    out = av.open(dst, "w", options={"movflags": "faststart"})
    v_out = out.add_stream("libx264", rate=fps)
    v_out.width, v_out.height = size
    v_out.pix_fmt = "yuv420p"
    v_out.options = {"crf": str(CRF), "preset": "medium"}
    # 色の規格の札（REC.709、限定レンジ）。コマの変換 (to_yuv709) と揃える。
    v_out.codec_context.colorspace = 1
    v_out.codec_context.color_primaries = 1
    v_out.codec_context.color_trc = 1
    v_out.codec_context.color_range = 1
    a_out = out.add_stream_from_template(a_in)
    # wav にはチャンネル配置の情報が無いことがあり（"2 channels"）、そのままだと mp4 に書けない。
    # 1 ch / 2 ch のときは mono / stereo と明示する。音声データ自体は変えない。
    lname = a_in.codec_context.layout.name
    if "channels" in lname or lname == "":
        nch = a_in.codec_context.channels
        if nch in (1, 2):
            a_out.codec_context.layout = "mono" if nch == 1 else "stereo"

    md5 = hashlib.md5()
    pk_iter = (p for p in inp.demux(a_in) if p.dts is not None)
    state = {"pending": next(pk_iter, None)}

    def flush_audio(until):
        while state["pending"] is not None and (
                until is None or float(state["pending"].dts * a_in.time_base) <= until):
            p = state["pending"]
            md5.update(bytes(p))
            p.stream = a_out
            out.mux(p)
            state["pending"] = next(pk_iter, None)

    for i, frame in enumerate(frames):
        vf = frame if isinstance(frame, av.VideoFrame) else to_yuv709(av.VideoFrame.from_ndarray(frame, format="rgb24"))
        vf.pts = i
        vf.time_base = Fraction(1, fps)
        for pkt in v_out.encode(vf):
            out.mux(pkt)
        flush_audio(i / float(fps))
        if progress and i % 600 == 0:
            print("  frame %d / %d" % (i, nframes), flush=True)
        if on_progress is not None and i % 30 == 0:
            on_progress(i, nframes)
    for pkt in v_out.encode(None):
        out.mux(pkt)
    if whole_audio:
        flush_audio(None)
    out.close()
    inp.close()
    return md5.hexdigest()


def is_adts(path):
    """.aac（ADTS 形式）かどうか。この形式は、各データの先頭に 7 または 9 バイトの見出しが付いている。"""
    import av
    c = av.open(path)
    name = c.format.name
    c.close()
    return name == "aac"


def audio_md5(path, strip_adts=False):
    """音声データの md5。strip_adts=True なら、各データの先頭の ADTS の見出しを除いて計算する
    （mp4 に入れるときにこの見出しは外されるので、.aac の入力と出力を比べるときに使う）。"""
    import av
    c = av.open(path)
    s = c.streams.audio[0]
    h = hashlib.md5()
    for p in c.demux(s):
        if p.dts is not None:
            b = bytes(p)
            if strip_adts and len(b) >= 7 and b[0] == 0xFF and (b[1] & 0xF6) == 0xF0:
                b = b[(7 if (b[1] & 1) else 9):]
            h.update(b)
    c.close()
    return h.hexdigest()


def preflight(src, bg, fps):
    """本番の前に、同じ設定で 1 秒分だけ書いて開けるか確かめる。だめなら描画を始める前に止まる。"""
    import av
    tmpdir = tempfile.mkdtemp(prefix="notevideo_")
    tmp = os.path.join(tmpdir, "preflight.mp4")
    try:
        write_mp4(src, tmp, fps, (bg for _ in range(fps)), fps, whole_audio=False, progress=False, size=bg.shape[1::-1])
        c = av.open(tmp)
        ok = len(c.streams.audio) == 1 and len(c.streams.video) == 1
        c.close()
        if not ok:
            raise RuntimeError("書いた試験ファイルに映像と音声が揃っていない")
    except Exception as e:
        raise NoteVideoError("この音声は再エンコードなしでは mp4 に入れられません: %r" % (e,))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ---- 表示 -------------------------------------------------------------
def report(res, cfg):
    info, beats = res["info"], res["beats"]
    nframes = int(np.ceil(info["duration"] * cfg.fps))
    # 各コマを lead_ms だけ先の音に合わせて描く（画面が音より先に動く）
    frame_t = np.arange(nframes) / float(cfg.fps) + cfg.lead_ms / 1000.0
    print("音声: %s, %s Hz, %s ch, %s bps, %.2f 秒" % (
        info["codec"], info["rate"], info["channels"], info["bit_rate"], info["duration"]))
    print("ストリーム: %s" % info["streams"])
    if len(beats) >= 2:
        ibi = np.diff(beats)
        print("テンポ: %.1f BPM（拍 %d 個、拍間隔の中央値 %.3f 秒、5-95%% 範囲 %.3f-%.3f 秒）" % (
            res["tempo"], len(beats), np.median(ibi), np.percentile(ibi, 5), np.percentile(ibi, 95)))
        if info.get("beat_note"):
            print("（動きの拍）" + info["beat_note"])
    else:
        print("拍を検出できなかったので、振れません")
    level, (lo, hi) = hf_level(frame_t, res["hf_t"], res["hf"])
    print("高い音: %.0f Hz 以上のパワー（線形）。%.4g を最初の色、%.4g を最後の色に対応（最小値 / %g パーセンタイル）" % (
        cfg.hf_lo, lo, hi, HF_PCT_HI))
    h = np.histogram(level, bins=[0, 0.25, 0.5, 0.75, 1.0001])[0] / float(len(level))
    print("色のレベルの時間割合: 0-25%% が %.0f%%, 25-50%% が %.0f%%, 50-75%% が %.0f%%, 75-100%% が %.0f%%" % tuple(100 * h))
    print("映像: %dx%d, %d fps, %d フレーム。画面は音より %g ミリ秒（%.2f コマ）先行" % (
        *frame_size(cfg), cfg.fps, nframes, cfg.lead_ms, cfg.lead_ms / 1000.0 * cfg.fps))
    return nframes, frame_t, level


# ---- 本番 -------------------------------------------------------------
def render(cfg, dst, on_progress=None, progress=True, *, beat_grid=None):
    """cfg.input の音に映像を付けて dst に書く。戻り値は dict（md5 と一致したかどうか）。"""
    if os.path.exists(dst):
        raise NoteVideoError("出力が既にあります（上書きしません）: " + dst)
    if not (0 < cfg.scale_min <= cfg.scale_max <= 2.0):
        raise NoteVideoError("大きさは 0 < 最小 <= 最大 <= 2.0 にしてください")
    for p in (cfg.bg_image, cfg.bg_video):
        if p and not os.path.exists(p):
            raise NoteVideoError("背景のファイルが見つかりません: " + p)

    shape = make_shape(cfg)
    patches = text_patches(cfg)
    bg = apply_patches(base_background(cfg), patches)
    preflight(cfg.input, bg, cfg.fps)

    res = analyze(cfg.input, cfg.hf_lo, beat_grid=beat_grid)
    nframes, frame_t, level = report(res, cfg)
    theta = swing_angle(frame_t, res["beats"], cfg.swing, res["tempo"])
    scale = loudness_scale(frame_t, res["rms_t"], res["rms"], cfg.scale_min, cfg.scale_max)
    rgb = level_to_rgb(level, cfg.note_colors)

    pedal, pstate = None, None
    if getattr(cfg, "bass_pedals", False):
        print("ベースの音を解析しています…", flush=True)
        notes = bass_notes(cfg.input)
        pstate, base = pedal_states(notes, frame_t)
        pedal = pedal_layers(cfg.pedal_color)
        names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        print("ベース: %d 個の音。ペダルが光っているのは全体の %.0f%%。ペダルの範囲は %s%d 〜 %s%d" % (
            len(notes), np.mean(pstate >= 0) * 100, names[base % 12], base // 12 - 1,
            names[(base + PEDAL_N - 1) % 12], (base + PEDAL_N - 1) // 12 - 1))

    if cfg.bg_video:
        frames = video_frame_stream(cfg, shape, patches, scale, theta, rgb, nframes, pedal, pstate)
    else:
        frames = frame_stream(bg, shape, scale, theta, rgb, nframes, cfg.note_y, pedal, pstate)
    try:
        md5_written = write_mp4(cfg.input, dst, nframes, frames, cfg.fps, progress=progress, on_progress=on_progress, size=frame_size(cfg))
    except Exception:
        if os.path.exists(dst):
            os.remove(dst)      # 途中で失敗した書きかけを残さない
        raise
    adts = is_adts(cfg.input)
    ok = (audio_md5(cfg.input) == md5_written)       # 読んだデータを全部、そのまま書き込みに渡したか
    md5_src = audio_md5(cfg.input, strip_adts=adts)
    md5_dst = audio_md5(dst)
    ok = ok and (md5_src == md5_dst)                  # 書いた mp4 から読み直したデータが元と同じか
    print("書き出し: " + dst)
    if adts:
        print("（入力は .aac (ADTS) 形式。mp4 では各データの先頭の見出しが外れるので、見出しを除いて比べています）")
    print("音声データの md5  元: %s  出力: %s" % (md5_src, md5_dst))
    print("音声データは元と一致（再エンコードなし）" if ok else "音声データが元と一致しません")
    return dict(dst=dst, nframes=nframes, md5_src=md5_src, md5_dst=md5_dst, ok=ok)


def rgb_arg(s):
    try:
        v = [int(x) for x in s.split(",")]
    except ValueError:
        v = []
    if len(v) != 3 or min(v) < 0 or max(v) > 255:
        raise argparse.ArgumentTypeError("R,G,B は 0-255 の 3 個: %r" % (s,))
    return v


def rgb_list_arg(s):
    v = [rgb_arg(x) for x in s.split(";") if x.strip()]
    if not v:
        raise argparse.ArgumentTypeError("色を 1 個以上: %r" % (s,))
    return v


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "fonts":
        print("同梱している書体（--font / --symbol-font に名前で指定できる）:")
        for name in FONTS:
            path, _ = resolve_font(name)
            print("  %-30s %s" % (name, "" if os.path.exists(path) else "（ファイルが無い: %s）" % path))
        return
    if len(sys.argv) < 2 or sys.argv[1] not in ("dry", "run"):
        print(__doc__)
        sys.exit(1)
    d = default_config()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode")
    for name in ("dry", "run"):
        p = sub.add_parser(name)
        p.add_argument("input")
        if name == "run":
            p.add_argument("output", nargs="?", default=None)
        p.add_argument("--title", default=None)
        p.add_argument("--text", default=d.text)
        p.add_argument("--font", default=d.font)
        p.add_argument("--font-index", type=int, default=d.font_index)
        p.add_argument("--font-weight", type=int, default=d.font_weight)
        p.add_argument("--font-size", type=int, default=d.font_size)
        p.add_argument("--title-size", type=int, default=d.title_size)
        p.add_argument("--text-color", type=rgb_arg, default=d.text_color)
        p.add_argument("--title-color", type=rgb_arg, default=d.title_color)
        p.add_argument("--outline", type=int, default=d.outline)
        p.add_argument("--outline-color", type=rgb_arg, default=d.outline_color)
        p.add_argument("--bass-pedals", action="store_true", default=d.bass_pedals)
        p.add_argument("--pedal-color", type=rgb_arg, default=d.pedal_color)
        p.add_argument("--symbol", default=d.symbol)
        p.add_argument("--symbol-font", default=d.symbol_font)
        p.add_argument("--note-colors", type=rgb_list_arg, default=d.note_colors)
        p.add_argument("--swing", type=float, default=d.swing)
        p.add_argument("--scale-min", type=float, default=d.scale_min)
        p.add_argument("--scale-max", type=float, default=d.scale_max)
        p.add_argument("--note-y", type=int, default=d.note_y)
        p.add_argument("--bg", type=rgb_arg, default=d.bg)
        p.add_argument("--bg-image", default=None)
        p.add_argument("--bg-fit", choices=BG_FIT_MODES, default=d.bg_fit)
        p.add_argument("--bg-video", default=None)
        p.add_argument("--bg-dim", type=float, default=d.bg_dim)
        p.add_argument("--hf-lo", type=float, default=d.hf_lo)
        p.add_argument("--aspect", choices=FRAME_SIZES, default=d.aspect)
        p.add_argument("--fps", type=int, default=d.fps)
        p.add_argument("--lead-ms", type=float, default=d.lead_ms)
    cfg = ap.parse_args()
    if not os.path.exists(cfg.input):
        sys.exit("入力が見つからないので止めます: " + cfg.input)
    if cfg.title is None:
        # タイトルの既定は、入力のファイル名から拡張子を除いたもの
        cfg.title = os.path.splitext(os.path.basename(cfg.input))[0]
    try:
        if cfg.mode == "dry":
            report(analyze(cfg.input, cfg.hf_lo), cfg)
            print("（試し実行。何も書いていません）")
        else:
            dst = cfg.output
            if dst is None:
                dst = os.path.splitext(cfg.input)[0] + "_notevideo.mp4"
            res = render(cfg, dst)
            if not res["ok"]:
                sys.exit(2)
            print("NOTEVIDEO_DONE")
    except NoteVideoError as e:
        sys.exit("止めます: %s" % (e,))


if __name__ == "__main__":
    main()
