"""Japanese."""

TEXT = {
    # window, menus and toolbar
    "FLS simulator": "FLS シミュレーター", "File": "ファイル", "Run": "実行", "Language": "言語", "System default": "システムの設定",
    "Open config": "設定を開く", "Save config": "設定を保存", "Save config as...": "設定に名前を付けて保存...",
    "Open a YAML or JSON configuration": "YAML または JSON の設定ファイルを開く", "Save the configuration": "現在の設定を保存する",
    "Verify": "検証", "Cancel": "キャンセル", "Export": "エクスポート", "Quit": "終了", "New from scenario": "シナリオから新規作成",
    "Simulate one ping": "1 ping をシミュレートする",
    "Matched filter, beamform and measure every target; simulates first if needed":
        "整合フィルタ、ビーム形成、全目標の計測を行う。必要なら先にシミュレートする",
    "Test this array and pulse against theory; takes a minute or more": "このアレイとパルスを理論値と比較する。1 分以上かかる",
    "Stop the running task": "実行中の処理を停止する", "Write raw data and ground truth": "生データと真値を書き出す",
    "Baseline": "ベースライン", "Golden reference": "ゴールデンリファレンス", "Shadow demo": "音響陰影デモ",
    "Scene": "シーン", "Waveforms": "波形", "Imaging": "画像化", "Log": "ログ", "Progress": "進捗",
    "The new language is used the next time you start the program.": "新しい言語は次回の起動時から使用されます。",
    # tasks and status
    "Simulation": "シミュレーション", "Verification": "検証", "Golden reference checks": "ゴールデンリファレンス検査", "Ready": "準備完了",
    "Results are from an earlier configuration": "表示中の結果は以前の設定によるものです",
    "Memory {mb:,.0f} MB": "メモリ {mb:,.0f} MB", "Elapsed {took:.1f} s": "経過 {took:.1f} s",
    "FLS simulator {version}. Edit the scene on the left, then press Run or Verify.":
        "FLS シミュレーター {version}。左側でシーンを編集し、「実行」または「検証」を押してください。",
    "Preparing the simulation kernels in the background. The first start on a machine takes longer.":
        "バックグラウンドで計算カーネルを準備しています。初回の起動時は時間がかかります。",
    "Kernels ready after {seconds:.1f} s.": "カーネルの準備が {seconds:.1f} s で完了しました。",
    "Unexpected error in the interface:": "画面処理で予期しないエラーが発生しました:",
    "{name} started.": "{name}を開始しました。", "{name}: starting": "{name}: 開始中", "{name} finished": "{name}が完了しました",
    "{name}: cancelling...": "{name}: キャンセル中...", "{name} cancelled": "{name}をキャンセルしました", "{name} failed": "{name}に失敗しました",
    "{name} cancelled after {took:.1f} s. Earlier results are unchanged.":
        "{name}を {took:.1f} s でキャンセルしました。以前の結果は変わりません。",
    "{name} failed: {message}": "{name}に失敗しました: {message}",
    "{name} finished in {took:.1f} s.": "{name}が {took:.1f} s で完了しました。",
    "The log holds the details. Earlier results are unchanged.": "詳細はログにあります。以前の結果は変わりません。",
    "{channels} channels x {samples:,} samples, {scatterers:,} seafloor scatterers, peak memory {mb:,.0f} MB":
        "{channels} チャンネル × {samples:,} サンプル、海底散乱体 {scatterers:,} 個、最大メモリ {mb:,.0f} MB",
    "{id}: range error {range:+.1f} mm, bearing error {bearing:+.3f} deg, SNR {snr:.1f} dB against {theory:.1f} dB "
    "in noise-only theory": "{id}: 距離誤差 {range:+.1f} mm、方位誤差 {bearing:+.3f}°、SNR {snr:.1f} dB（雑音のみの理論値 {theory:.1f} dB）",
    "{good} of {total} checks passed": "{total} 項目中 {good} 項目が合格",
    "{count} files in {folder}: {names}": "{folder} に {count} 個のファイルを保存しました: {names}",
    # files
    "Configuration": "設定ファイル", "All files": "すべてのファイル", "CSV files": "CSV ファイル",
    "Unsaved changes": "未保存の変更", "Save the changes to this configuration first?": "先にこの設定の変更を保存しますか?",
    "Loaded the built-in scenario {name}.": "組み込みシナリオ {name} を読み込みました。", "Open configuration": "設定を開く",
    "Could not open {name}: {message}": "{name} を開けませんでした: {message}",
    "Could not open the configuration": "設定ファイルを開けませんでした", "Opened {path}.": "{path} を開きました。",
    "Save configuration": "設定を保存", "Could not save": "保存できませんでした",
    "Could not save {path}: {message}": "{path} を保存できませんでした: {message}", "Saved {path}.": "{path} を保存しました。",
    # export dialog
    "Export raw data": "生データのエクスポート", "Raw binary (.bin with a JSON header)": "生バイナリ（.bin と JSON ヘッダー）",
    "float32, volts": "float32、電圧（V）", "int32, ADC codes": "int32、ADC コード", "Little endian": "リトルエンディアン",
    "Big endian": "ビッグエンディアン", "Real passband": "実数パスバンド信号", "Complex baseband (IQ)": "複素ベースバンド信号（IQ）",
    "Browse": "参照", "Format": "形式", "Signals": "信号", "Data type": "データ型", "Byte order (.bin)": "バイト順（.bin）",
    "Folder": "フォルダー", "Choose a folder": "フォルダーの選択", "Choose at least one format.": "形式を 1 つ以上選択してください。",
    "Choose at least one signal.": "信号を 1 つ以上選択してください。", "Choose a folder.": "フォルダーを選択してください。",
    "About {mb:.0f} MB. ground_truth.json and config.yaml are always included.":
        "約 {mb:.0f} MB。ground_truth.json と config.yaml は常に含まれます。",
    "This folder already holds a ping, which will be replaced.": "このフォルダーには既に ping のデータがあり、上書きされます。",
    # configuration panel
    "Platform": "プラットフォーム", "Array": "アレイ", "Transmit waveform": "送信波形", "Water and seafloor": "水中環境と海底",
    "Targets": "目標", "Hardware impairments": "ハードウェア誤差", "Receiver and ADC": "受信機と ADC", "Compute and run": "計算と実行",
    "Projector": "送波器", "Seafloor reverberation": "海底残響", "Noise field": "雑音場", "Element pattern": "素子の指向性",
    "Time-varying gain": "時変利得（TVG）", "Target {id}": "目標 {id}", "and {count} more": "ほか {count} 件",
    "Add": "追加", "Duplicate": "複製", "Delete": "削除", "Unit: {unit}": "単位: {unit}",
    "Allowed: {low} to {high}": "許容範囲: {low} ～ {high}", "At least {low}": "{low} 以上", "At most {high}": "{high} 以下",
    "for example 3, 17, 40-43": "例: 3, 17, 40-43", "CSV file": "CSV ファイル", "Choose a CSV file": "CSV ファイルの選択",
    "Untick to use: {what}": "チェックを外した場合: {what}",
    "half a wavelength": "半波長", "from T, S and depth": "水温・塩分・深度から計算", "omnidirectional": "無指向性", "none": "なし",
    "a third of the range cell": "距離分解能の 3 分の 1", "off": "オフ",
    # field names
    "ID": "ID", "Position": "位置", "Velocity": "速度", "Roll": "ロール", "Pitch": "ピッチ", "Yaw": "ヨー", "Heading": "方位角", "Type": "種類",
    "Elements": "素子数", "Spacing": "素子間隔", "Element table": "素子座標表", "Mounting offset": "取付オフセット",
    "Mounting angles": "取付角度", "Cosine exponent": "余弦の指数", "Element width": "素子幅", "Projector offset": "送波器オフセット",
    "Horizontal sector": "水平セクター", "Sector edge width": "セクター端の幅", "Vertical beamwidth": "垂直ビーム幅",
    "Vertical tilt": "垂直チルト", "Center frequency": "中心周波数", "Bandwidth": "帯域幅", "Pulse duration": "パルス幅",
    "Sampling rate": "サンプリング周波数", "Taper fraction": "テーパー比", "Sweep": "掃引方向", "Sound speed": "音速",
    "Temperature": "水温", "Salinity": "塩分", "Absorption model": "吸収モデル", "Water depth": "水深", "Wind speed": "風速",
    "Self-noise": "自己雑音", "Lambert coefficient": "Lambert 係数", "Enabled": "有効", "Scatterers per cell": "セル当たり散乱体数",
    "Scatterer amplitude": "散乱体の振幅", "Speckle": "スペックル", "K shape": "K 形状母数", "Patch size, range": "パッチ寸法（距離）",
    "Patch size, sin bearing": "パッチ寸法（方位の正弦）", "Nearest range": "最短距離", "Farthest range": "最長距離",
    "Sector width": "セクター幅", "Shadow": "音響陰影", "Name": "名前", "Target strength": "ターゲットストレングス", "Shape": "形状",
    "Length, width, height": "長さ、幅、高さ", "Cylinder axis": "円柱の軸", "Echo model": "エコーモデル", "Highlights": "ハイライト数",
    "Gain error": "利得誤差", "Phase error": "位相誤差", "Position error": "位置誤差", "Dead channels": "無出力チャンネル",
    "Random dead": "ランダム無出力数", "Noisy channels": "高雑音チャンネル", "Random noisy": "ランダム高雑音数", "Extra noise": "追加雑音",
    "Offset G0": "オフセット G0", "Spreading k": "拡散係数 k", "Add absorption": "吸収を含める", "Lowest gain": "最小利得",
    "Highest gain": "最大利得", "Curve file": "曲線ファイル", "Full scale (peak)": "フルスケール（ピーク）", "Bit depth": "ビット数",
    "Sensitivity": "感度", "Fixed gain": "固定利得", "Recorded range": "記録距離", "Bandpass filter": "帯域通過フィルタ",
    "Bandpass edges": "通過帯域端", "Filter order": "フィルタ次数", "Produce IQ": "IQ を生成", "IQ sampling rate": "IQ サンプリング周波数",
    "Coherence": "コヒーレンス", "Correlated share": "相関雑音の割合", "Coherence matrix": "コヒーレンス行列", "Noise band": "雑音帯域",
    "Backend": "バックエンド", "Device": "デバイス", "Memory limit": "メモリ上限", "Kernel tolerance": "カーネル許容誤差",
    "Doppler model": "ドップラーモデル", "Single precision sums": "単精度で加算", "Beams": "ビーム数", "Range step": "距離刻み",
    "Array shading": "アレイシェーディング", "Range window": "距離窓", "Random seed": "乱数シード",
    "Source level": "音源レベル",
    # choices
    "Linear array": "直線アレイ", "Coordinate table": "座標表", "Omnidirectional": "無指向性", "Cosine": "余弦", "Piston": "ピストン",
    "choice|Up": "アップ", "choice|Down": "ダウン", "None": "なし", "Complex Gaussian": "複素ガウス",
    "Equal, random phase": "等振幅、ランダム位相", "Rayleigh": "レイリー", "K-distributed": "K 分布", "Outgoing ray": "送信音線",
    "Outgoing and return rays": "送信と受信の音線", "Off": "オフ", "Point": "点", "Sphere": "球", "Box": "直方体", "Cylinder": "円柱",
    "Highlight cloud": "ハイライト群", "Horizontal": "水平", "Vertical": "垂直", "White": "白色", "Isotropic": "等方性",
    "Custom matrix": "ユーザー定義行列", "Automatic": "自動",
    # axes
    "North": "北", "East": "東", "Depth": "深度", "Down": "下", "Fwd": "前方", "Stbd": "右舷", "Length": "長さ", "Width": "幅",
    "Height": "高さ", "Low": "下限", "High": "上限",
    # scene
    "Top-down view": "平面図", "Side view": "側面図", "North (m)": "北 (m)", "East (m)": "東 (m)", "Depth (m)": "深度 (m)",
    "Horizontal range from the sonar (m)": "ソーナーからの水平距離 (m)", "image sector": "画像セクター",
    "transmit sector": "送信セクター", "target": "目標", "seafloor shadow": "海底の音響陰影",
    "The scene cannot be drawn: {message}": "シーンを描画できません: {message}", "{count:,} seafloor scatterers": "海底散乱体 {count:,} 個",
    "no seafloor reverberation": "海底残響なし", "{count:,} samples per channel": "{count:,} サンプル/チャンネル",
    "{mb:.0f} MB of raw data": "生データ {mb:.0f} MB", "hidden: {names}": "遮蔽: {names}",
    "{id} behind {other}": "{id}（{other} の背後）", "outside the image: {names}": "画像の範囲外: {names}",
    "Shadow of {id}": "{id} の音響陰影", "Surface": "海面", "Seafloor": "海底", "Sonar": "ソーナー",
    # waveforms
    "Waveform": "波形", "Spectrum": "スペクトル", "Spectrogram": "スペクトログラム", "Remove TVG": "TVG を除去",
    "Show the voltage before the time-varying gain": "時変利得を適用する前の電圧を表示する", "Previous": "前へ", "Next": "次へ",
    "Reset zoom": "ズームをリセット", "First channel": "先頭チャンネル", "Every": "間隔", "Grid": "グリッド", "Show": "表示",
    "Press Run to simulate a ping. The raw data of every element appears here.":
        "「実行」を押すと ping をシミュレートします。各素子の生データがここに表示されます。",
    "Channel {n}": "チャンネル {n}", "Channel {n} (dead)": "チャンネル {n}（無出力）",
    "Channel {n} (extra noise)": "チャンネル {n}（高雑音）", "Voltage (V)": "電圧 (V)", "Time (ms)": "時間 (ms)",
    "Density (dB re 1 V²/Hz)": "スペクトル密度 (dB re 1 V²/Hz)", "Frequency (kHz)": "周波数 (kHz)",
    # imaging
    "Sector": "扇形", "Range-bearing": "距離-方位", "Received level": "受信レベル",
    "Apparent target strength": "見かけのターゲットストレングス", "View": "表示形式", "Color shows": "色の意味", "Color map": "カラーマップ",
    "Amber": "アンバー", "Gray": "グレー",
    "Apparent target strength removes source level, spreading and absorption,\n"
    "so a point target shows its own target strength at any range.":
        "見かけのターゲットストレングスは音源レベル、拡散、吸収の影響を除いた値です。\n点目標はどの距離でも自身のターゲットストレングスを示します。",
    "Dynamic range": "ダイナミックレンジ", "Brightest level": "最大輝度レベル", "Auto level": "自動調整", "Ground truth": "真値",
    "Predicted shadows": "予測した音響陰影", "Measured peaks": "計測ピーク", "Target": "目標", "Range error (mm)": "距離誤差 (mm)",
    "Bearing error (°)": "方位誤差 (°)", "Range PSLR (dB)": "距離 PSLR (dB)", "Bearing PSLR (dB)": "方位 PSLR (dB)",
    "Output SNR (dB)": "出力 SNR (dB)", "Theory (dB)": "理論値 (dB)", "Delta (dB)": "差 (dB)", "Results per target": "目標ごとの結果",
    "Result": "判定", "Check": "検査項目", "Measured": "計測値", "Expected or limit": "期待値または限度", "Note": "備考",
    "Targets in this image": "この画像の目標",
    "Choose Verify, Golden reference checks to test this array and pulse against theory.":
        "「ゴールデンリファレンス検査」を押すと、このアレイとパルスを理論値と比較します。",
    "Press Verify to form the sonar image of this ping and measure its targets.":
        "「検証」を押すと、この ping のソーナー画像を作成し、目標を計測します。",
    "Press Verify to simulate a ping, form its sonar image and compare it with ground truth.":
        "「検証」を押すと、ping をシミュレートしてソーナー画像を作成し、真値と比較します。",
    "Apparent target strength (dB re 1 m²)": "見かけのターゲットストレングス (dB re 1 m²)",
    "Received level (dB re 1 μPa)": "受信レベル (dB re 1 μPa)", "Starboard (m)": "右舷 (m)", "Forward (m)": "前方 (m)",
    "Bearing (°)": "方位 (°)", "Range (m)": "距離 (m)",
    "Range {r:.2f} m\nBearing {b:.2f}°\nLevel {v:.1f} dB": "距離 {r:.2f} m\n方位 {b:.2f}°\nレベル {v:.1f} dB",
    "{value:.1f}  (theory {theory:.1f})": "{value:.1f}（理論 {theory:.1f}）",
    "Seafloor reverberation counts as background here, so SNR lies below the noise-only theory. "
    "Golden reference checks compare the two without reverberation.":
        "ここでは海底残響も背景に含まれるため、SNR は雑音のみの理論値を下回ります。ゴールデンリファレンス検査では残響なしで両者を比較します。",
    "Highlight targets are spread out: their peak can lie away from the center, and sidelobes are not defined for them.":
        "ハイライト群の目標は広がりを持つため、ピークが中心から離れることがあり、サイドローブは定義されません。",
    "Not measured because hidden or beyond the record: {names}.": "遮蔽または記録範囲外のため未計測: {names}。",
    "at most {limit}": "{limit} 以下", "at least {limit}": "{limit} 以上", "Pass": "合格", "Fail": "不合格", "relative": "（相対値）",
    "{good} of {total} checks passed for {scenario}. "
    "This scene uses your array, pulse, water and receiver with one ideal target.":
        "{scenario}: {total} 項目中 {good} 項目が合格。このシーンは、設定中のアレイ、パルス、水中環境、受信機と理想的な目標 1 個を使用します。",
    # field descriptions
    "Platform position in world NED at transmit time": "送信時刻におけるプラットフォームの位置（ワールド NED 座標系）",
    "Roll, starboard down positive": "ロール角、右舷下がりが正", "Pitch, bow up positive": "ピッチ角、船首上げが正",
    "Heading clockwise from north": "北から時計回りの方位角", "Platform velocity in world NED": "プラットフォームの速度（ワールド NED 座標系）",
    "omni; cosine = cos^n of the angle off the look direction; piston = line element of given width":
        "無指向性。余弦 = 視線方向からの角度の cos^n。ピストン = 指定幅の線状素子",
    "Exponent n of the cosine pattern": "余弦指向性の指数 n",
    "Active width of a piston element along the array axis": "ピストン素子のアレイ軸方向の有効幅",
    "Uniform linear array or imported coordinate table": "等間隔直線アレイ、または読み込んだ座標表", "Number of elements (ULA)": "素子数（等間隔直線アレイ）",
    "Element spacing; empty means half a wavelength at the center frequency": "素子間隔。空欄は中心周波数の半波長",
    "CSV with x, y, z per element in the array frame, metres": "各素子の x、y、z（アレイ座標系、メートル）を記した CSV",
    "Array center relative to the platform reference, body frame": "プラットフォーム基準点に対するアレイ中心の位置（機体座標系）",
    "Array roll, pitch, yaw relative to the body": "機体に対するアレイのロール、ピッチ、ヨー",
    "RMS source level during the pulse": "パルス中の RMS 音源レベル", "Projector position in the array frame": "アレイ座標系における送波器の位置",
    "Full horizontal width at -3 dB of the transmit sector; empty means omnidirectional": "送信セクターの -3 dB 水平全幅。空欄は無指向性",
    "Width of the cosine edge of the transmit sector": "送信セクターの余弦状の端の幅",
    "Full vertical width at -3 dB (Gaussian); empty means omnidirectional": "-3 dB 垂直全幅（ガウス形）。空欄は無指向性",
    "Tilt of the vertical beam, down positive": "垂直ビームのチルト角、下向きが正", "Pulse type": "パルスの種類",
    "Center frequency f0": "中心周波数 f0", "Swept bandwidth B (ignored for CW)": "掃引帯域幅 B（CW では無視）",
    "Pulse duration Tp": "パルス幅 Tp", "Element sampling rate fs": "素子のサンプリング周波数 fs",
    "Sweep direction for LFM and HFM": "LFM と HFM の掃引方向", "Tukey taper fraction of the pulse envelope": "パルス包絡の Tukey テーパー比",
    "Sound speed; empty means Mackenzie (1981) from T, S and depth": "音速。空欄は水温、塩分、深度から Mackenzie (1981) で計算",
    "Water temperature": "水温", "Acidity": "酸性度",
    "Absorption formula. Thorp was fitted well below 100 kHz": "吸収の計算式。Thorp の式は 100 kHz より十分低い周波数向け",
    "Depth of the flat seafloor below the surface": "海面から平坦な海底までの深さ", "Wind speed for ambient noise": "周囲雑音の計算に使う風速",
    "Platform and electronic noise density; empty means none": "プラットフォームと電子回路の雑音密度。空欄はなし",
    "Generate seafloor reverberation": "海底残響を生成する", "Lambert coefficient 10 log mu": "Lambert 係数 10 log mu",
    "Scatterers per range-azimuth resolution cell": "距離・方位の分解能セル当たりの散乱体数",
    "gaussian = complex Gaussian amplitudes (exact Rayleigh); unit = equal amplitude, random phase":
        "複素ガウス = 複素ガウス振幅（厳密なレイリー）。等振幅 = 振幅一定、位相はランダム",
    "Speckle statistics": "スペックルの統計分布", "Shape parameter of the K distribution": "K 分布の形状母数",
    "Texture patch size in range": "テクスチャパッチの距離方向の寸法", "Texture patch size in sine of bearing": "テクスチャパッチの方位正弦方向の寸法",
    "Nearest slant range with reverberation": "残響が生じる最短スラントレンジ", "Farthest slant range with reverberation": "残響が生じる最長スラントレンジ",
    "Full azimuth width in which scatterers are generated": "散乱体を生成する方位の全幅",
    "transmit = ray from the projector; two_way adds return rays to 8 sub-arrays; off = no shadow":
        "送信音線 = 送波器からの音線。送信と受信 = 8 個のサブアレイへ戻る音線も追加。オフ = 陰影なし",
    "Unique identifier": "一意の識別子", "Display name": "表示名",
    "Target center in world NED at transmit time": "送信時刻における目標中心の位置（ワールド NED 座標系）",
    "Target velocity in world NED": "目標の速度（ワールド NED 座標系）",
    "Length, width, height. Sphere: length is the diameter. Cylinder: length along its axis, width is the diameter":
        "長さ、幅、高さ。球: 長さが直径。円柱: 長さは軸方向、幅が直径",
    "Heading of the length axis, clockwise from north": "長さ軸の方位角、北から時計回り", "Orientation of a cylinder": "円柱の向き",
    "point = one echo at the center; highlights = random cloud on the lit surface, same total TS":
        "点 = 中心の単一エコー。ハイライト群 = 音の当たる面上のランダムな点群、合計 TS は同じ",
    "Number of highlights in the cloud": "ハイライトの個数", "RMS element gain error": "素子利得誤差の RMS",
    "RMS element phase error": "素子位相誤差の RMS", "RMS element position error per axis, array frame": "各軸の素子位置誤差の RMS（アレイ座標系）",
    "Indices of channels with no output": "出力のないチャンネルの番号", "Extra dead channels drawn at random": "ランダムに追加する無出力チャンネル数",
    "Indices of channels with extra noise": "雑音の大きいチャンネルの番号", "Extra noisy channels drawn at random": "ランダムに追加する高雑音チャンネル数",
    "Noise increase on noisy channels": "高雑音チャンネルの雑音増加量", "Apply time-varying gain": "時変利得を適用する",
    "Gain offset G0": "利得オフセット G0",
    "Spreading coefficient k in G0 + k log10(R) + 2 alpha R": "G0 + k log10(R) + 2 alpha R の拡散係数 k",
    "Include the 2 alpha R term": "2 alpha R の項を含める",
    "Optional CSV of time (s), gain (dB) that replaces the formula": "式の代わりに使う時間 (s)、利得 (dB) の CSV（任意）",
    "Clip and quantize. Off keeps 32-bit codes at a fine scale": "クリップと量子化を行う。オフでは細かい刻みの 32 ビットコードを保持",
    "Peak full-scale input": "フルスケール入力のピーク値", "Hydrophone receive sensitivity": "ハイドロホンの受波感度",
    "Fixed preamplifier gain": "前置増幅器の固定利得", "Slant range covered by the record": "記録がカバーするスラントレンジ",
    "Apply the Butterworth bandpass filter": "Butterworth 帯域通過フィルタを適用する", "Bandpass -3 dB edges": "帯域通過フィルタの -3 dB 端",
    "Butterworth order": "Butterworth フィルタの次数", "Also produce complex baseband IQ": "複素ベースバンド IQ も生成する",
    "IQ sampling rate; must divide the element sampling rate": "IQ サンプリング周波数。素子のサンプリング周波数を割り切る値",
    "Add ambient and self-noise": "周囲雑音と自己雑音を加える",
    "white = independent elements; isotropic = sinc coherence; custom = imported matrix":
        "白色 = 素子間で独立。等方性 = sinc コヒーレンス。ユーザー定義 = 読み込んだ行列",
    "Share of noise power that follows the coherence model": "コヒーレンスモデルに従う雑音電力の割合",
    "CSV with an M x M real coherence matrix": "M x M の実コヒーレンス行列の CSV", "Band in which noise is generated": "雑音を生成する帯域",
    "Echo kernel backend": "エコー計算カーネルのバックエンド", "PyTorch device used by the torch backend": "torch バックエンドが使う PyTorch デバイス",
    "Working memory limit for one scatterer batch": "散乱体 1 バッチの作業メモリ上限",
    "Relative error target of the spectral kernel": "スペクトルカーネルの目標相対誤差",
    "first_order = 1 + 2v/c; exact = (c+v)/(c-v), both per scatterer and element":
        "一次近似 = 1 + 2v/c。厳密 = (c+v)/(c-v)。いずれも散乱体と素子ごとに計算",
    "Accumulate in complex64 (half the memory for the echo spectra)": "complex64 で加算する（エコースペクトルのメモリが半分）", "Full bearing width of the image": "画像の方位全幅",
    "Beams, evenly spaced in sine of bearing": "ビーム数。方位の正弦で等間隔", "Nearest image range": "画像の最短距離",
    "Farthest image range": "画像の最長距離", "Range step; empty means one third of the range cell": "距離刻み。空欄は距離分解能の 3 分の 1",
    "Extra spectral window in the matched filter": "整合フィルタに追加するスペクトル窓", "Scenario name": "シナリオ名",
    # comparison
    "Compare": "比較", "Comparison": "アルゴリズムの比較", "MATLAB export": "MATLAB エクスポート",
    "Export MATLAB code...": "MATLAB コードをエクスポート...", "MATLAB code...": "MATLAB コード...",
    "Folder for the MATLAB files": "MATLAB ファイルの保存先フォルダー",
    "{count} files in {folder}. Open {name} in MATLAB and press Run.":
        "{folder} に {count} 個のファイルを書き出しました。MATLAB で {name} を開いて実行してください。",
    "Write the algorithms as MATLAB files together with the data of this ping":
        "アルゴリズムを MATLAB ファイルとして、この ping のデータと一緒に書き出す",
    "Image the same ping with every algorithm ticked in the Compare tab; simulates first if needed":
        "「比較」タブでチェックした全アルゴリズムで同じ ping を画像化する。必要なら先にシミュレートする",
    "Every ticked algorithm already has an image for these settings.":
        "チェックしたアルゴリズムの画像は、現在の設定ですべて揃っています。",
    "Tick algorithms on the left and press Compare. All of them process the same ping.":
        "左側でアルゴリズムにチェックを入れ、「比較」を押してください。すべて同じ ping を処理します。",
    "Tick at least one algorithm in the Compare tab.": "「比較」タブで 1 つ以上のアルゴリズムにチェックを入れてください。",
    "Images: {names}": "画像: {names}", "Images": "画像", "Cuts": "断面", "Numbers": "数値", "Algorithms": "アルゴリズム",
    "Algorithm": "アルゴリズム", "No parameters.": "パラメーターはありません。", "Use in Imaging tab": "「画像化」タブで使う",
    "Make this the algorithm of the configuration, used by Verify": "設定のアルゴリズムにして、「検証」で使う", "changed": "変更あり",
    "others": "その他", "Brightest is": "最大輝度", "Own peak": "各画像のピーク", "Common level": "共通のレベル",
    "Only {ratio:.1f} beams per resolution cell. Adaptive and sparse methods can miss echoes between beams; {beams} beams or more would show them fully.":
        "分解能セルあたり {ratio:.1f} ビームしかありません。適応型とスパース型の手法はビーム間のエコーを見落とすことがあります。{beams} ビーム以上にすると完全に表示されます。",
    "Across bearing, at the range of the peak": "方位方向（ピークの距離）",
    "Along range, at the bearing of the peak": "距離方向（ピークの方位）", "Relative to the peak (dB)": "ピーク基準 (dB)",
    "Bearing {b:.2f}°": "方位 {b:.2f}°", "Range {r:.3f} m": "距離 {r:.3f} m",
    "{name}: range {r:.2f} m, bearing {b:.2f}°, {v:.1f} dB": "{name}: 距離 {r:.2f} m、方位 {b:.2f}°、{v:.1f} dB",
    "Time (s)": "時間 (s)", "Level error (dB)": "レベル誤差 (dB)", "Range width (mm)": "距離幅 (mm)",
    "Bearing width (°)": "方位幅 (°)", "Highest sidelobe (dB)": "最大サイドローブ (dB)", "Contrast (dB)": "コントラスト (dB)",
    "Shadow contrast (dB)": "陰影コントラスト (dB)",
    "Time of the beamformer alone, without the matched filter": "ビーム形成だけの時間。整合フィルタは含まない",
    "Peak against the true echo level": "ピークと真のエコーレベルの差", "Peak against the true range": "ピークと真の距離の差",
    "Peak against the true bearing": "ピークと真の方位の差",
    "Full width at half amplitude (-6 dB)": "振幅が半分 (-6 dB) になる位置での全幅",
    "Highest value at the same range outside the main lobe; other echoes count too":
        "同じ距離で主ローブの外にある最大値。他のエコーも含む",
    "Peak over the median around the target": "目標周辺の中央値に対するピークの比",
    "Seafloor beside the shadow over seafloor in the shadow": "陰影の横の海底と陰影内の海底の比",
    "Coherence (dB, 0 is fully coherent)": "コヒーレンス (dB、0 で完全にコヒーレント)", "Pseudospectrum (dB)": "擬似スペクトル (dB)",
    "These measurements always use delay-and-sum. The Compare tab measures the other algorithms.":
        "この計測は常に遅延和を使います。他のアルゴリズムは「比較」タブで計測できます。",
    # 3D scene
    "3D scene": "3D シーン", "Overview": "全体", "From above": "真上から", "From the side": "横から", "From the sonar": "ソーナーから",
    "Seafloor shows": "海底の表示", "no image": "画像なし", "Vertical scale": "縦方向の倍率", "Beam": "ビーム", "Labels": "ラベル",
    "Drag to turn, Shift+drag to move, scroll to zoom, double-click to reset. Click a target to select it.":
        "ドラッグで回転、Shift+ドラッグで移動、スクロールで拡大縮小、ダブルクリックで元に戻す。目標をクリックすると選択します。",
    "compass|N": "北",
    # algorithms
    "Beamformer": "ビームフォーマー", "Algorithm that forms the image": "画像を作るアルゴリズム", "Conventional": "従来型",
    "Coherence-weighted": "コヒーレンス重み付け", "Nonlinear": "非線形", "Deconvolution": "デコンボリューション",
    "Adaptive and subspace": "適応型と部分空間", "Sparse reconstruction": "スパース再構成", "Focused DAS": "収束 DAS",
    "Shaded CBF": "シェーディング CBF", "Far-field FFT": "遠距離場 FFT", "Subband CBF": "サブバンド CBF",
    "Wiener postfilter": "ウィーナーポストフィルタ", "Null subtraction": "ヌル減算", "RL deconvolution": "RL デコンボリューション",
    "Low-complexity adaptive": "低演算量適応型", "Robust Capon": "ロバスト Capon", "Compressed sensing (L1)": "圧縮センシング (L1)",
    "Delays every element by the exact spherical path and sums. Accurate at any range and for any array; resolution is limited by the aperture.":
        "各素子を正確な球面経路で遅延させて加算する。どの距離、どのアレイでも正確。分解能は開口で決まる。",
    "Delay-and-sum with Chebyshev, Taylor or other element weights. Lower sidelobes for a wider main lobe.":
        "Chebyshev、Taylor などの素子重みを使う遅延和。サイドローブが下がる代わりに主ローブが広がる。",
    "Forms all beams with one spatial FFT per frequency, assuming plane waves. Very fast, but defocused at short range and only for evenly spaced elements.":
        "平面波を仮定し、周波数ごとに 1 回の空間 FFT で全ビームを作る。非常に速いが、近距離ではぼけ、等間隔の素子にしか使えない。",
    "Steers every subband with its own phase and adds them coherently, with one focus per range zone. Avoids beam squint in frequency-domain systems.":
        "サブバンドごとに固有の位相で指向させ、コヒーレントに加算する。焦点は距離ゾーンごとに 1 つ。周波数領域システムのビームスクイントを防ぐ。",
    "Multiplies the beam by the ratio of coherent to total energy across the elements. Strong sidelobe suppression, but weak targets and speckle also lose level.":
        "素子間のコヒーレントなエネルギーと全エネルギーの比をビームに掛ける。サイドローブを強く抑えるが、弱い目標とスペックルのレベルも下がる。",
    "Coherence factor that also accepts low spatial frequencies across the focused elements. Keeps more speckle than CF.":
        "収束後の素子間の低い空間周波数も含めるコヒーレンス係数。CF よりスペックルが残る。",
    "Weights the beam by the scatter of the phases across the focused elements. Suppresses sidelobes and grating lobes; noisy data can be suppressed too much.":
        "収束後の素子間の位相のばらつきでビームに重みを付ける。サイドローブとグレーティングローブを抑えるが、雑音の多いデータは抑えすぎることがある。",
    "Weights the beam by how many focused elements share its sign. Cheap in hardware, but a coarse measure of coherence.":
        "ビームと符号が一致する収束後の素子の数で重みを付ける。ハードウェアでは安価だが、コヒーレンスの粗い尺度にとどまる。",
    "Weights the beam by estimated signal power over signal and scaled noise power. Moves between the Wiener filter and the coherence factor.":
        "推定した信号電力と、信号に縮尺した雑音電力を加えた値との比で重みを付ける。ウィーナーフィルタとコヒーレンス係数の間を移る。",
    "Sums the signed square roots of all products of two elements. Narrower main lobe and less clutter; levels of speckle are not preserved.":
        "2 素子の積すべてについて、符号付き平方根を加算する。主ローブが狭まりクラッタが減るが、スペックルのレベルは保たれない。",
    "Applies DMAS a second time to the partial sums of the first. Stronger clutter suppression than DMAS and darker speckle.":
        "1 回目の DMAS の部分和にもう一度 DMAS を適用する。DMAS よりクラッタを強く抑え、スペックルは暗くなる。",
    "Compresses channel amplitudes with a p-th root, sums, and restores the dimension. One number sets the strength of the effect.":
        "チャネル振幅を p 乗根で圧縮して加算し、次元を元に戻す。1 つの数で効果の強さが決まる。",
    "Averages the normalized correlation of elements a few positions apart. Clear outlines and shadows in clutter; shows coherence, not echo level.":
        "数素子離れた素子どうしの正規化相関を平均する。クラッタの中でも輪郭と陰影が明瞭。エコーレベルではなくコヒーレンスを表す。",
    "Subtracts a beam with a null in the look direction from two beams with a small offset. Very narrow main lobe at almost no cost; speckle turns grainy.":
        "わずかにずらした 2 本のビームから、注目方向にヌルを持つビームを引く。ほぼ計算量を増やさずに非常に狭い主ローブを得るが、スペックルは粒状になる。",
    "Richardson-Lucy deconvolution of the beam power with the response of the array. Sharp and robust for a single ping; needs an accurate response.":
        "アレイの応答を使い、ビーム電力を Richardson-Lucy 法でデコンボリューションする。1 ping でも鋭く安定しているが、正確な応答が必要。",
    "Repeatedly removes the strongest echo and its sidelobes from every range row, then restores it with a clean beam.":
        "各距離行から最も強いエコーとそのサイドローブを繰り返し取り除き、クリーンビームで復元する。",
    "Tries a fixed set of windows at every image point and keeps the one with the least output. Adaptive without matrix inversion.":
        "画像の各点で決まった窓の組を試し、出力が最小のものを残す。逆行列を使わない適応型。",
    "Minimizes output power with unit gain in the look direction. High bearing resolution; needs subarray smoothing and diagonal loading for one ping.":
        "注目方向の利得を 1 に保ち、出力電力を最小にする。方位分解能が高い。1 ping ではサブアレイ平滑化と対角ローディングが必要。",
    "Like MVDR, but removes the estimated echo from the covariance first. More accurate levels, slightly wider main lobe.":
        "MVDR に似ているが、推定したエコーを先に共分散から除く。レベルがより正確で、主ローブはやや広い。",
    "Capon beamformer that finds its own loading from an allowed steering error. Tolerates calibration errors.":
        "許容する指向誤差から自動でローディング量を決める Capon ビームフォーマー。校正誤差に強い。",
    "Projects the MVDR weights onto the strongest eigenvectors. Less noise and lower sidelobes than MVDR; dark spots can appear beside strong targets.":
        "MVDR の重みを最も強い固有ベクトルに射影する。MVDR より雑音とサイドローブが低いが、強い目標の横に暗い点が出ることがある。",
    "Measures how far the look direction lies from the noise subspace. Very high resolution; shows a pseudospectrum, not a level, and needs the number of echoes.":
        "注目方向が雑音部分空間からどれだけ離れているかを測る。分解能が非常に高い。レベルではなく擬似スペクトルを表し、エコーの数の指定が必要。",
    "Computes echo directions from the shift between two subarrays and lights only the image points they fall in. No search grid; needs the number of echoes.":
        "2 つのサブアレイ間の位相差からエコーの方向を計算し、該当する画像点だけを光らせる。探索グリッドは不要だが、エコーの数の指定が必要。",
    "Repeated maximum a posteriori estimate of the echo with signal and noise variance taken from the elements themselves. Strong noise suppression; weak speckle disappears.":
        "信号と雑音の分散を素子データ自体から求め、エコーの最大事後確率推定を繰り返す。雑音を強く抑えるが、弱いスペックルは消える。",
    "Iterative weighted least squares over all bearings of a range row. High resolution from one snapshot, also for coherent echoes; heavy computation.":
        "距離行の全方位に対する反復重み付き最小二乗。1 スナップショットでも、コヒーレントなエコーでも高分解能。計算量は大きい。",
    "Sparse Bayesian learning of the echo power at every bearing. Very low sidelobes and sparse images; heavy computation.":
        "各方位のエコー電力をスパースベイズ学習で求める。サイドローブが非常に低く疎な画像になるが、計算量は大きい。",
    "Least squares with a penalty on the sum of amplitudes, solved with FISTA. Few, sharp echoes; levels come out slightly low.":
        "振幅の和に罰則を付けた最小二乗を FISTA で解く。エコーは少なく鋭い。レベルはやや低めに出る。",
    "Picks the strongest remaining echo of a range row and refits all of them, one at a time. Fast; needs the number of echoes.":
        "距離行に残る最も強いエコーを 1 つずつ選び、選んだ全エコーを当てはめ直す。速いが、エコーの数の指定が必要。",
    # algorithm parameters
    "Window": "窓関数", "Sidelobe level": "サイドローブレベル",
    "Sidelobe level below the main lobe for Chebyshev and Taylor weights":
        "Chebyshev と Taylor の重みでの、主ローブに対するサイドローブの低さ",
    "Element weights of the delay-and-sum beam and of the methods built on it": "遅延和ビームと、それに基づく手法の素子の重み",
    "Element weights of the shaded beamformer": "シェーディング付きビームフォーマーの素子の重み", "FFT padding": "FFT のゼロ詰め",
    "Zero padding of the spatial FFT, as a multiple of the number of elements": "空間 FFT のゼロ詰め。素子数に対する倍率",
    "Subbands": "サブバンド数",
    "Subbands that get their own steering phase. 1 is a single-frequency beamformer":
        "固有の指向位相を持つサブバンドの数。1 で単一周波数のビームフォーマー",
    "Focus zones": "焦点ゾーン数", "Focus zones between the nearest and farthest range": "最短距離と最長距離の間の焦点ゾーンの数",
    "Wideband steering": "広帯域の指向",
    "Use the wavelength of every frequency bin. Off uses the center frequency for the whole band, which shows beam squint":
        "各周波数ビンの波長を使う。オフでは全帯域に中心周波数を使い、ビームスクイントが見える",
    "CF exponent": "CF の指数", "Exponent of the coherence factor. 0 leaves the plain sum": "コヒーレンス係数の指数。0 で単純な加算",
    "Cutoff M0": "カットオフ M0",
    "Highest spatial frequency M0 that counts as coherent. 0 equals the coherence factor":
        "コヒーレントとみなす最高の空間周波数 M0。0 でコヒーレンス係数と同じ",
    "Phase sensitivity": "位相感度",
    "Sensitivity to phase scatter. 0 leaves the plain sum": "位相のばらつきに対する感度。0 で単純な加算", "SCF exponent": "SCF の指数",
    "Exponent of the sign coherence. 0 leaves the plain sum": "符号コヒーレンスの指数。0 で単純な加算", "Noise exponent": "雑音の指数",
    "Noise scale as a power of the number of elements. 0 is the Wiener filter, 1 equals the coherence factor":
        "雑音の縮尺を素子数のべき乗で表す。0 でウィーナーフィルタ、1 でコヒーレンス係数と同じ",
    "Root p": "べき根 p",
    "Root p applied to the amplitude of every channel. 1 leaves the plain sum": "各チャネルの振幅に適用する p 乗根。1 で単純な加算",
    "Largest lag": "最大ラグ", "Largest element lag in the average": "平均に含める最大の素子ラグ", "Range kernel": "距離カーネル",
    "Range samples on each side that are correlated together": "まとめて相関を取る両側の距離サンプル数",
    "Weight offset": "重みのオフセット",
    "Constant added to the zero-mean weights. Smaller is sharper": "平均ゼロの重みに加える定数。小さいほど鋭い",
    "Iterations": "反復回数",
    "Richardson-Lucy iterations. Too many amplify noise": "Richardson-Lucy 法の反復回数。多すぎると雑音が増幅される",
    "Components": "成分数", "Components removed from every range row": "各距離行から取り除く成分の数", "Loop gain": "ループゲイン",
    "Share of the peak removed in one step": "1 回に取り除くピークの割合", "Clean beam width": "クリーンビームの幅",
    "Width of the restored beam relative to the array beam. 0 shows bare components":
        "アレイのビームに対する復元ビームの幅。0 で成分だけを表示",
    "Window steering": "窓の指向",
    "Offset of the steered windows in beamwidths. 0 keeps only centered windows":
        "指向をずらした窓のずれ。ビーム幅単位。0 で中央の窓だけを使う",
    "Channels": "チャネル数",
    "Most channels in the matrix step. Neighboring focused elements are summed to get there":
        "行列計算での最大チャネル数。隣り合う収束後の素子を加算して減らす",
    "Subarray length": "サブアレイ長",
    "Subarray length relative to the channels. Longer is sharper but less robust":
        "チャネル数に対するサブアレイ長。長いほど鋭いが、安定性は下がる",
    "Diagonal loading": "対角ローディング",
    "Loading relative to the mean channel power. Larger is more robust, closer to delay-and-sum":
        "平均チャネル電力に対するローディング量。大きいほど安定し、遅延和に近づく",
    "Range averaging": "距離方向の平均",
    "Range samples on each side averaged into the covariance": "共分散に平均する両側の距離サンプル数",
    "Forward-backward": "前後方向平均",
    "Average the covariance forward and backward along the array": "共分散をアレイの前向きと後ろ向きで平均する",
    "Steering uncertainty": "指向の不確かさ",
    "Squared steering error allowed, relative to the number of channels": "許容する指向誤差の 2 乗。チャネル数に対する比",
    "Eigenvalue threshold": "固有値のしきい値",
    "Eigenvalues above this share of the largest form the signal subspace": "最大固有値に対してこの割合を超える固有値が信号部分空間を作る",
    "Echoes per point": "点あたりのエコー数", "Echoes assumed at each image point": "画像の各点に仮定するエコーの数",
    "Iterations. 1 equals the Wiener filter": "反復回数。1 でウィーナーフィルタと同じ",
    "Iterations of the adaptive approach": "適応的手法の反復回数",
    "Iterations of the evidence maximization": "エビデンス最大化の反復回数",
    "Iterations of the FISTA solver": "FISTA ソルバーの反復回数", "Assumed noise": "仮定する雑音",
    "Assumed noise power relative to the mean power of a range row": "仮定する雑音電力。距離行の平均電力に対する比",
    "Sparsity weight": "スパース性の重み",
    "Sparsity weight relative to the strongest beam of a range row": "スパース性の重み。距離行で最も強いビームに対する比",
    "Echoes per row": "行あたりのエコー数", "Echoes extracted from every range row": "各距離行から取り出すエコーの数",
    # target library and 3D models
    ".obj or .stl file": ".obj または .stl ファイル",
    "3D models": "3D モデル",
    "Choose a 3D model": "3D モデルの選択",
    "Import a 3D model...": "3D モデルの読み込み...",
    "Could not import the model": "モデルを読み込めませんでした",
    "The model has no length along its forward axis.": "モデルの前方軸に沿った長さがありません。",
    "Library": "ライブラリ",
    "Add a point target": "点目標を追加",
    "Add a fish, a ship, a diver, a simple solid or your own 3D model":
        "魚、船、ダイバー、単純な立体、または独自の 3D モデルを追加",
    "Model file": "モデルファイル",
    "Forward axis": "前方軸",
    "Up axis": "上方軸",
    "Size from": "寸法の決め方",
    "Meters per unit": "1 単位あたりのメートル",
    "Position marks": "位置の基準点",
    "3D model, .obj or .stl. Relative paths start at the configuration file":
        "3D モデル（.obj または .stl）。相対パスは設定ファイルのフォルダーが基準",
    "Axis of the model file that points forward, along the length": "モデルファイルで前方（長さ方向）を指す軸",
    "Axis of the model file that points up": "モデルファイルで上を指す軸",
    "Meters per unit of the model file, for example 0.001 for millimeters":
        "モデルファイルの 1 単位あたりのメートル数。ミリメートルなら 0.001",
    "Pitch of the target, front up positive": "目標のピッチ角、前上がりが正",
    "Roll of the target about its length axis, starboard down positive": "目標の長さ軸まわりのロール角、右舷下がりが正",
    "Point of the model that sits at the target position: the middle of its bounding box or of its underside":
        "目標位置に合わせるモデル上の点: 外接直方体の中心または底面の中心",
    "length = scale evenly to the given length; dimensions = stretch to length, width and height; scale = multiply the units of the file by a factor":
        "length = 指定した長さに等倍で合わせる、dimensions = 長さ・幅・高さに引き伸ばす、scale = ファイルの単位に係数を掛ける",
    "Shape used for shadow and highlights: a simple solid, a built-in model, or mesh for a model file":
        "陰影とハイライトに使う形状: 単純な立体、内蔵モデル、またはモデルファイルを使う mesh",
    "Single fish. The flank over the swim bladder returns most of the echo.":
        "魚 1 匹。浮き袋の上の体側がエコーの大部分を返します。",
    "Small vessel with a wheelhouse and a mast, afloat or as a wreck on the seafloor.":
        "操舵室とマストのある小型船。浮いた状態でも海底の沈船としても使えます。",
    "Swimming diver with a steel air tank, which returns most of the echo.":
        "泳ぐダイバー。鋼製の空気タンクがエコーの大部分を返します。",
    "Target library": "目標ライブラリ",
    "3D model file": "3D モデルファイル",
    "Fish": "魚",
    "Ship": "船",
    "Diver": "ダイバー",
    "Length, keep proportions": "長さ（比率を維持）",
    "Length, width and height": "長さ・幅・高さ",
    "Units of the file": "ファイルの単位",
    "Center": "中心",
    "Middle of the underside": "底面の中心",
}

MESSAGES = {
    # progress
    "done": "完了", "full seafloor, {n} scatterers": "海底全体、散乱体 {n} 個",
    "{n} scatterers, {kernel}": "散乱体 {n} 個、{kernel}", "{n} scatterers": "散乱体 {n} 個", "{p}% of the seafloor": "海底の {p}% が完了",
    "element errors and noise": "素子誤差と雑音", "bandpass, TVG and ADC": "帯域通過、TVG、ADC", "IQ down-conversion": "IQ ダウンコンバート",
    "ground truth": "真値", "matched filter": "整合フィルタ", "beamforming": "ビーム形成", "measuring {id}": "{id} を計測中",
    "golden target at {b} deg": "{b}° のゴールデン目標", "noise draw {i} of {n}": "雑音の試行 {i}/{n}", "kernel agreement": "カーネル間の一致",
    "moving target": "移動目標", "seafloor statistics": "海底の統計", "shadow": "音響陰影", "noise field": "雑音場", "adc": "ADC",
    # log
    "backend {name} selected automatically (available: {names})": "バックエンド {name} を自動選択しました（利用可能: {names}）",
    "backend torch on the CPU, as configured": "設定に従い CPU 上の torch バックエンドを使用",
    "backend torch on {device}, as configured": "設定に従い {device} 上の torch バックエンドを使用",
    "backend {name}, as configured": "設定に従いバックエンド {name} を使用",
    "backend {name} is not available here, using {other} instead": "バックエンド {name} はこの環境で利用できないため {other} を使用します",
    "{msg}; used {kernel} instead": "{msg}。代わりに {kernel} を使用しました",
    "{n} samples clipped at the ADC ({p}%)": "ADC で {n} サンプルがクリップしました（{p}%）",
    # verification checks
    "Echo level at one element": "1 素子でのエコーレベル", "Range error at {b} deg": "{b} deg での距離誤差",
    "Bearing error at {b} deg": "{b} deg での方位誤差", "Bearing PSLR at {b} deg": "{b} deg での方位 PSLR",
    "Range PSLR at {b} deg": "{b} deg での距離 PSLR", "Output SNR": "出力 SNR",
    "Direct against spectral kernel": "直接カーネルとスペクトルカーネルの比較",
    "Doppler range shift at 2 m/s closing": "2 m/s 接近時のドップラー距離偏移",
    "Seafloor mean level against Lambert": "海底平均レベルと Lambert 則の比較", "Speckle second moment, {label}": "スペックルの 2 次モーメント、{label}",
    "Reverberation coherence, largest deviation": "残響コヒーレンスの最大偏差", "Shadow depth": "音響陰影の深さ", "Noise density": "雑音密度",
    "Noise coherence, largest deviation": "雑音コヒーレンスの最大偏差", "ADC SNR at {n} bits": "{n} ビット ADC の SNR",
    "Memory for {a} x {b}": "{a} x {b} に必要なメモリ", "Memory for the full seafloor": "海底全体に必要なメモリ",
    "{n} draws, one draw scatters by {s} dB": "{n} 回試行、1 回当たりのばらつき {s} dB", "{n} cells": "{n} セル",
    "at a spacing of {n} elements": "{n} 素子離れた位置", "a dense tensor would need {n} GB": "密なテンソルでは {n} GB が必要",
    "{n} scatterers in {t} s": "散乱体 {n} 個、{t} s",
    # invalid values
    "Input should be greater than or equal to {n}": "{n} 以上の値を入力してください", "Input should be less than or equal to {n}": "{n} 以下の値を入力してください",
    "Input should be greater than {n}": "{n} より大きい値を入力してください", "Input should be less than {n}": "{n} より小さい値を入力してください",
    "Input should be a valid integer, unable to parse string as an integer": "有効な整数を入力してください",
    "Input should be a valid integer": "有効な整数を入力してください", "Input should be a valid number": "有効な数値を入力してください",
    "String should have at least {n} character": "{n} 文字以上必要です",
    "array.kind is 'table' but array.table_csv is empty": "array.kind が 'table' ですが array.table_csv が空です",
    "waveform.bandwidth_hz must be positive for LFM and HFM": "LFM と HFM では waveform.bandwidth_hz が正である必要があります",
    "upper band edge {a} Hz is not below the Nyquist frequency {b} Hz": "帯域の上端 {a} Hz がナイキスト周波数 {b} Hz を下回っていません",
    "lower band edge must be above 0 Hz": "帯域の下端は 0 Hz より高い必要があります",
    "reverberation.max_range_m must exceed min_range_m": "reverberation.max_range_m は min_range_m より大きい必要があります",
    "target {id}: dimensions must be positive": "目標 {id}: 寸法は正である必要があります",
    "tvg.max_gain_db must not be below min_gain_db": "tvg.max_gain_db は min_gain_db 以上である必要があります",
    "receiver.bandpass_hz must be two increasing positive frequencies": "receiver.bandpass_hz は昇順の正の周波数 2 つである必要があります",
    "noise_field.coherence is 'custom' but custom_csv is empty": "noise_field.coherence が 'custom' ですが custom_csv が空です",
    "noise_field.band_hz must be two increasing frequencies": "noise_field.band_hz は昇順の周波数 2 つである必要があります",
    "receiver.bandpass_hz upper edge must be below the Nyquist frequency": "receiver.bandpass_hz の上端はナイキスト周波数未満である必要があります",
    "noise_field.band_hz upper edge must not exceed the Nyquist frequency": "noise_field.band_hz の上端はナイキスト周波数以下である必要があります",
    "receiver.iq_sample_rate_hz must divide waveform.sample_rate_hz": "receiver.iq_sample_rate_hz は waveform.sample_rate_hz を割り切る値である必要があります",
    "receiver.iq_sample_rate_hz must be at least 1.4 times the pulse bandwidth": "receiver.iq_sample_rate_hz はパルス帯域幅の 1.4 倍以上である必要があります",
    "target ids must be unique": "目標の ID は重複できません", "the platform must be above the seafloor": "プラットフォームは海底より上にある必要があります",
    # failures
    "beamforming: {name}": "ビーム形成: {name}",
    "unknown beamformer {name}": "不明なビームフォーマー {name}",
    "unknown method {name}": "不明な手法 {name}",
    "unknown window {name}": "不明な窓関数 {name}",
    "the FFT beamformer needs evenly spaced elements on a line": "FFT ビームフォーマーには直線上に等間隔で並んだ素子が必要です",
    "beamformers other than delay-and-sum need at least 2 elements": "遅延和以外のビームフォーマーには 2 個以上の素子が必要です",
    "not enough memory: {msg}": "メモリが不足しています: {msg}",
    "the Doppler spread over one pulse is too large for the spectral kernel": "1 パルス内のドップラー広がりがスペクトルカーネルには大きすぎます",
    "the GPU has too little free memory for the element spectra": "素子スペクトルを格納する GPU メモリが足りません",
    "the GPU has too little free memory for one 64-scatterer batch": "散乱体 64 個のバッチを処理する GPU メモリが足りません",
    "impairments.{kind}_channels: {bad} are outside 0..{last}": "impairments.{kind}_channels: {bad} は 0..{last} の範囲外です",
    "imaging.max_range_m must exceed min_range_m": "imaging.max_range_m は min_range_m より大きい必要があります",
    "the TVG curve needs at least two rows of increasing time (s) and gain (dB)": "TVG 曲線には時間 (s) が昇順の、時間と利得 (dB) の行が 2 行以上必要です",
    "custom coherence must be a symmetric {a} x {b} matrix": "ユーザー定義コヒーレンスは {a} x {b} の対称行列である必要があります",
    "custom coherence must have ones on the diagonal": "ユーザー定義コヒーレンスの対角成分は 1 である必要があります",
    "the coherence matrix is not positive semidefinite": "コヒーレンス行列が半正定値ではありません",
    "{path}, line {n}: not a number": "{path}、{n} 行目: 数値ではありません",
    "{path}, line {n}: expected 3 values, found {k}": "{path}、{n} 行目: 3 個の値が必要ですが {k} 個でした",
    "{path}: no element coordinates found": "{path}: 素子の座標が見つかりません", "the projector must be above the seafloor": "送波器は海底より上にある必要があります",
    "verification needs at least one target in the configuration": "検証には設定に 1 個以上の目標が必要です",
    "select passband, IQ or both": "パスバンド、IQ、またはその両方を選択してください", "this ping has no IQ data": "この ping には IQ データがありません",
    "cannot write to {path}: {error}": "{path} に書き込めません: {error}", "cannot read {path}: {error}": "{path} を読み込めません: {error}",
    "{names} exceeds the 2 GB limit of the .mat format; use .bin instead": "{names} が .mat 形式の 2 GB の上限を超えています。.bin を使用してください",
    "the top level of a configuration file must be a mapping": "設定ファイルの最上位はマッピングである必要があります",
    # target library and 3D models
    "model targets": "内蔵モデル", "Target strength of built-in models, largest error": "内蔵モデルの目標強度、最大誤差",
    "Drawn against simulated shadow, area that differs": "描画と計算の陰影で異なる面積",
    "target {id}: the highlight model needs a shape with a surface":
        "目標 {id}: ハイライトモデルには表面のある形状が必要です",
    "target {id}: shape is 'mesh' but mesh_file is empty":
        "目標 {id}: shape が 'mesh' ですが mesh_file が空です。モデルファイルを選んでください",
    "target {id}: the model file must be .obj or .stl; convert other formats first":
        "目標 {id}: モデルファイルは .obj か .stl である必要があります。他の形式は先に変換してください",
    "target {id}: mesh_forward and mesh_up must be different axes":
        "目標 {id}: 前方軸と上方軸は異なる軸である必要があります",
    "target {id}: mesh_file needs shape 'mesh', not '{shape}'":
        "目標 {id}: mesh_file を使うには shape が '{shape}' ではなく 'mesh' である必要があります",
    "target {id}: the projector sees no part of the surface; is it inside the model?":
        "目標 {id}: 送波器から表面がまったく見えません。モデルの内部にありませんか",
    # After all other texts that start with a target, and before those that start with any name.
    "target {id}: {msg}": "目標 {id}: {msg}", "target {id}": "目標 {id}",
    "{name}, line {n}: not a valid vertex or face": "{name}、{n} 行目: 有効な頂点または面ではありません",
    "{name}: a coordinate is not a finite number": "{name}: 有限の数でない座標があります",
    "{name}: a vertex is not three numbers": "{name}: 頂点が 3 つの数値ではありません",
    "{name}: more than {n} triangles": "{name}: 三角形が {n} 個を超えています",
    "{name}: not an STL file, or cut short": "{name}: STL ファイルではないか、途中で切れています",
    "{name}: only .obj and .stl models can be read": "{name}: 読み込めるのは .obj と .stl のモデルだけです",
    "{name}: the file ends inside a triangle": "{name}: ファイルが三角形の途中で終わっています",
    "{name}: the file holds no faces": "{name}: ファイルに面がありません",
    "{name}: the file is larger than {n} MB": "{name}: ファイルが {n} MB を超えています",
    "the model has no length along its forward axis": "モデルの前方軸に沿った長さがありません",
    "the model has no surface": "モデルに表面がありません",
}
