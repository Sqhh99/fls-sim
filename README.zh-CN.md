# fls-sim

[English](README.md) | [日本語](README.ja.md) | 简体中文

多波束前视声呐的阵元级原始信号仿真器。它生成一次 ping 中每个接收阵元的 ADC 所记录的数据，并附带真值；还会对这些数据成像，
将结果与理论值对比，以此进行自检。

程序包含一个可用命令行运行的仿真引擎，以及基于该引擎的桌面界面。

## 下载

[发布页面](https://github.com/Sqhh99/fls-sim/releases)提供无需安装 Python 的程序：

| 系统 | 文件 |
| --- | --- |
| Windows 10 / 11（64 位） | `fls-sim-<版本>-windows-x64.zip` |
| macOS 15 或更高版本（Apple 芯片） | `fls-sim-<版本>-macos-arm64.zip` |
| macOS 15 或更高版本（Intel） | `fls-sim-<版本>-macos-x64.zip` |

- **Windows：** 解压整个文件夹，运行 `fls-sim-gui.exe`。命令行程序是同一文件夹中的 `fls-sim.exe`。
  如果出现 SmartScreen 提示，请点击“更多信息”，再点击“仍要运行”。
- **macOS：** 解压后将 `FLS Simulator.app` 移到“应用程序”。首次打开时会被 macOS 阻止，请在“系统设置 → 隐私与安全性”中点击
  “仍要打开”。命令行程序是 `"/Applications/FLS Simulator.app/Contents/MacOS/fls-sim"`。

这些程序没有使用付费证书签名，因此两个系统都会提示确认。它们使用 CPU 计算；如需 CUDA，请从源码安装并配合 PyTorch 使用。

## 从源码安装

需要 Python 3.11 或更高版本。

```bash
pip install -e ".[fast,gui]"        # 引擎、Numba 和桌面界面
pip install -e ".[fast,gui,gpu]"    # 另加 PyTorch；与显卡驱动匹配的 CUDA 版本见 pytorch.org
pip install -e ".[fast]"            # 仅引擎和命令行
```

计算后端自动选择：优先使用 CUDA GPU 上的 PyTorch，其次是 Numba，最后是 NumPy。

## 桌面界面

```bash
fls-sim-gui                         # 或：fls-sim-gui configs/shadow_demo.yaml
fls-sim-gui --lang zh               # en、ja 或 zh，仅对本次运行有效
```

界面支持英文、日文和简体中文，默认跟随系统语言；可在“语言 (Language)”菜单中更改，下次启动时生效。命令行输出和导出的文件始终为英文。
详见[界面使用指南](docs/gui_guide.zh-CN.md)。

## 目标与 3D 模型

目标可以是点、球体、长方体、圆柱、内置模型（`fish` 鱼、`ship` 船、`diver` 蛙人），或您自己的 `.obj` 和 `.stl` 文件。它们都会遮挡声线、
产生声影，并从朝向声呐的一侧返回回波。可以试试 `fls-sim run target_library -o out --image`。

```yaml
targets:
- {id: WRECK, shape: ship, position_ned_m: [42, 9, 17.75], heading_deg: 55, roll_deg: 8}
- {id: PART, shape: mesh, mesh_file: models/part.stl, mesh_fit: scale, mesh_scale: 0.001, position_ned_m: [20, 0, 19], echo_model: highlights}
```

- 内置目标自带默认尺寸和目标强度，每个字段都可以覆盖。这些目标强度只是占位值。
- `mesh_fit` 决定尺寸：`length` 保持比例，`dimensions` 拉伸，`scale` 使用文件中每单位对应的米数。
- `mesh_forward` 和 `mesh_up` 指定文件中的轴。许多 `.obj` 文件以 `y` 为向上轴。
- 相对模型路径以配置文件所在文件夹为起点，因此可以整体移动包含场景和模型的文件夹。
- 其他格式请先转换为 `.obj` 或 `.stl`。添加内置模型的方法见
  [models/README.md](src/fls_sim/core/geometry/models/README.md)。

## 波束形成算法

28 种算法可对同一次 ping 成像：聚焦、加权、FFT 和子带波束形成，相干因子、DMAS、SLSC、反卷积、MVDR 及其变体、MUSIC、ESPRIT、IAA、
SBL 和压缩感知。算法参数可调，全部算法均可导出为 MATLAB 文件。“**对比**”标签页并排显示图像、剖面和数值。
详见[算法说明（英文）](docs/beamformers.md)。

## 命令行

```bash
fls-sim verify                                  # 闭环黄金参考与物理检查
fls-sim run configs/baseline.yaml -o out        # 一次 ping：ping.mat、ground_truth.json、config.yaml
fls-sim run shadow_demo -o out --image --measure
fls-sim batch golden_reference --vary environment.self_noise_db=50,60 --seeds 5 -o runs
fls-sim export out -o out_bin --format bin --dtype int32 --endian big
fls-sim compare shadow_demo -m das,cf,mvdr -o cmp   # 用多种波束形成器对同一次 ping 成像；-m all 表示全部 28 种
fls-sim matlab shadow_demo -m das,mvdr -o code  # 将相同算法导出为 MATLAB 文件，并附一次 ping 的数据
fls-sim beamformers                             # 算法名称与参数
fls-sim config baseline -o my_scene.yaml        # 可供编辑的完整配置文件
```

## 使用前须知

- 预设中的声源级、灵敏度、噪声和 ADC 量程均为占位值。使用绝对声级之前，请替换为您的硬件参数。
- 每次运行仿真一次 ping，海底平坦，声速恒定；不包含多途、体积混响和海面混响。
- 图像中的方位是**锥角**：sin(方位) = y / R，因为线阵无法区分方位角和俯仰角。
- 声级为 RMS 值，单位 dB re 1 uPa；噪声谱密度为单边谱。

坐标约定、文件格式、工作原理和模型限制的完整说明见[英文 README](README.md)。

## 许可证

GNU 通用公共许可证第 3 版，见 [LICENSE](LICENSE)。
