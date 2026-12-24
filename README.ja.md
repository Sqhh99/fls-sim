# fls-sim

[English](README.md) | 日本語 | [简体中文](README.zh-CN.md)

マルチビーム前方監視ソーナーの素子レベル生信号シミュレーターです。1 ping の間に各受信素子の ADC が記録するデータを、真値とともに
生成します。さらに、そのデータを画像化して理論値と比較し、自己検証を行います。

コマンドラインで動作するエンジンと、その上に作られたデスクトップ画面で構成されています。

## ダウンロード

[リリースページ](https://github.com/Sqhh99/fls-sim/releases)に、Python のインストールが不要なプログラムがあります。

| システム | ファイル |
| --- | --- |
| Windows 10 / 11（64 ビット） | `fls-sim-<バージョン>-windows-x64.zip` |
| macOS 15 以降（Apple シリコン） | `fls-sim-<バージョン>-macos-arm64.zip` |
| macOS 15 以降（Intel） | `fls-sim-<バージョン>-macos-x64.zip` |

- **Windows:** フォルダー全体を展開し、`fls-sim-gui.exe` を起動します。コマンドライン版は同じフォルダーの `fls-sim.exe` です。
  SmartScreen が表示されたら「詳細情報」、「実行」の順に選択してください。
- **macOS:** 展開して `FLS Simulator.app` を「アプリケーション」に移動します。初回は macOS にブロックされるので、
  「システム設定」の「プライバシーとセキュリティ」で「このまま開く」を選択してください。コマンドライン版は
  `"/Applications/FLS Simulator.app/Contents/MacOS/fls-sim"` です。

有料の証明書で署名していないため、どちらのシステムでも確認が表示されます。計算には CPU を使用します。CUDA を使う場合は、
ソースからインストールして PyTorch を追加してください。

## ソースからのインストール

Python 3.11 以降が必要です。

```bash
pip install -e ".[fast,gui]"        # エンジン、Numba、デスクトップ画面
pip install -e ".[fast,gui,gpu]"    # PyTorch も追加。ドライバーに合う CUDA 版は pytorch.org を参照
pip install -e ".[fast]"            # エンジンとコマンドラインのみ
```

バックエンドは自動で選択されます。優先順は CUDA GPU 上の PyTorch、Numba、NumPy です。

## デスクトップ画面

```bash
fls-sim-gui                         # または: fls-sim-gui configs/shadow_demo.yaml
fls-sim-gui --lang ja               # en、ja、zh のいずれか。その回の起動のみ有効
```

画面は英語、日本語、簡体字中国語に対応しています。通常はシステムの言語に従います。「言語 (Language)」メニューで変更でき、次回の起動から
有効になります。コマンドラインの出力と書き出したファイルは常に英語です。詳しくは[画面の使い方](docs/gui_guide.ja.md)をご覧ください。

## 目標と 3D モデル

目標には、点、球、直方体、円柱、内蔵モデル（`fish` 魚、`ship` 船、`diver` ダイバー）、または独自の `.obj`・`.stl` ファイルを使えます。
いずれも音線を遮り、陰影を作り、ソナーに向いた側からエコーを返します。`fls-sim run target_library -o out --image` で試せます。

```yaml
targets:
- {id: WRECK, shape: ship, position_ned_m: [42, 9, 17.75], heading_deg: 55, roll_deg: 8}
- {id: PART, shape: mesh, mesh_file: models/part.stl, mesh_fit: scale, mesh_scale: 0.001, position_ned_m: [20, 0, 19], echo_model: highlights}
```

- 内蔵目標には既定の寸法とターゲットストレングスがあり、どの項目も上書きできます。ターゲットストレングスは仮の値です。
- `mesh_fit` が寸法を決めます。`length` は比率を維持し、`dimensions` は引き伸ばし、`scale` はファイルの 1 単位あたりのメートル数を使います。
- `mesh_forward` と `mesh_up` はファイルの軸を指定します。多くの `.obj` ファイルは `y` が上です。
- モデルの相対パスは設定ファイルが基準なので、シーンとモデルを入れたフォルダーごと移動できます。
- 他の形式は先に `.obj` か `.stl` に変換してください。内蔵モデルの追加方法は
  [models/README.md](src/fls_sim/core/geometry/models/README.md) にあります。

## ビーム形成アルゴリズム

同じ ping を 28 種類のアルゴリズムで画像化できます。収束、シェーディング、FFT、サブバンドの各ビーム形成、コヒーレンス係数、DMAS、SLSC、
デコンボリューション、MVDR とその派生、MUSIC、ESPRIT、IAA、SBL、圧縮センシングがあります。パラメーターは調整でき、すべて MATLAB
ファイルとして書き出せます。「**比較**」タブでは画像、断面、数値を並べて表示します。詳しくは
[アルゴリズムの説明（英語）](docs/beamformers.md)をご覧ください。

## コマンドライン

```bash
fls-sim verify                                  # 閉ループのゴールデンリファレンス検査と物理検査
fls-sim run configs/baseline.yaml -o out        # 1 ping: ping.mat、ground_truth.json、config.yaml
fls-sim run shadow_demo -o out --image --measure
fls-sim batch golden_reference --vary environment.self_noise_db=50,60 --seeds 5 -o runs
fls-sim export out -o out_bin --format bin --dtype int32 --endian big
fls-sim compare shadow_demo -m das,cf,mvdr -o cmp   # 同じ ping を複数のビームフォーマーで画像化。-m all で全 28 種
fls-sim matlab shadow_demo -m das,mvdr -o code  # 同じアルゴリズムを MATLAB ファイルとして、1 ping のデータと書き出す
fls-sim beamformers                             # アルゴリズムの名前とパラメーター
fls-sim config baseline -o my_scene.yaml        # 編集用の完全な設定ファイル
```

## 使用前の注意

- プリセットの音源レベル、感度、雑音、ADC の範囲は仮の値です。絶対レベルを使う前に、実際のハードウェアの値に置き換えてください。
- 1 回の実行で 1 ping を計算します。海底は平坦、音速は一定です。マルチパス、体積残響、海面残響は含みません。
- 画像の方位は**円錐角**で、sin(方位) = y / R です。直線アレイでは方位角と仰角を区別できないためです。
- レベルは RMS 値で、単位は dB re 1 uPa です。雑音密度は片側です。

座標系、ファイル形式、動作の仕組み、モデルの制限の詳しい説明は[英語版 README](README.md) にあります。

## ライセンス

GNU General Public License バージョン 3。[LICENSE](LICENSE) をご覧ください。
