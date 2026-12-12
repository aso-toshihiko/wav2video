# Changelog / 更新履歴

## v0.2.0 — 2026-12-09

### 日本語

- 全曲の波形の自己相関と反復区間からテンポを推定し、音源分離前にBPMを表示します。コード・ベース解析にもコーラス候補を引き継ぎます。
- 110 BPMを超える曲では音符が半速で揺れます。鍵盤下の音名は小さくし、♯と♭だけ記号用フォントで描画します。

- 背景写真を「画面いっぱい」「縦に合わせる」「横に合わせる」から選べます。余白にはタイトルの文字色を使い、暗さの調整は写真だけに適用します。
- 鍵盤モードでベース・コード解析の工程と進捗が表示されます。
- 鍵盤のデザインを更新し、推定した調とコードに合わせて音名のシャープ・フラットを表記します。
- macOS と Windows の起動手順、および動画デモを更新しました。

### English

- Estimate tempo from full-track waveform autocorrelation and repeated passages, display BPM before source separation, and reuse chorus candidates for chord and bass analysis.
- Above 110 BPM the note swings at half speed. Keyboard labels are smaller and use the symbol font for sharps and flats.

- Fit background photos to the frame, height or width. Margins use the title text colour, and dimming applies only to the photo.
- The keyboard visualizer shows bass and chord analysis stages and progress.
- The keyboard has an updated design and spells note names with sharps or flats based on the estimated key and chord.
- Updated macOS and Windows startup instructions and video demos.

## 2026-12-04

- 鍵盤モードのベース・コード解析中に、現在の工程名と工程ごとの進捗を表示するようにしました。音源分離後の再解析も表示に含まれます。
- The keyboard visualizer now shows the current bass and chord analysis step and updates the progress bar as steps finish, including the second analysis pass when source separation is enabled.
