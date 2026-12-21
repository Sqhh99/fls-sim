# Using the desktop interface

English | [日本語](gui_guide.ja.md) | [简体中文](gui_guide.zh-CN.md)

Start it with `fls-sim-gui`, or open a file or built-in scenario directly:

```bash
fls-sim-gui
fls-sim-gui configs/shadow_demo.yaml
fls-sim-gui golden_reference
```

The first start on a machine compiles the simulation kernels in the background. You can edit the scene
meanwhile; the log says when the kernels are ready.

The interface follows the language of your system. To change it, use the **Language** menu and restart the program.

## A first session

1. Choose File, New from scenario, Shadow demo.
2. Look at the **Scene** tab. Shadows and coverage follow every edit without simulating anything.
3. Press **Run** (F5). The **Waveforms** tab then shows the raw data of each element.
4. Press **Verify** (F6). It forms the sonar image from the same raw data and measures every target.
5. Press **Export** (Ctrl+E) to write the raw data, ground truth and configuration.

## Buttons

| Button | What it does |
| --- | --- |
| Run | Simulates one ping |
| Verify | Matched filter, focused beamforming and measurement of every target; simulates first if needed |
| Golden reference checks | Tests your array, pulse, water and receiver against theory with one ideal target; takes a minute or more |
| Cancel (Esc) | Stops the running task; earlier results stay |
| Export | Writes `.mat` or `.bin`, as volts or ADC codes, in either byte order |

## Configuration panel

- Hover over a field to see what it means, its unit and its limits. Numbers accept forms such as `100e3`.
- A field with a tick box can be switched off. The gray text says what is used instead.
- A value the engine cannot use is outlined in red, the reason appears below the panel, and Run is
  disabled until it is fixed.
- Targets can be added, duplicated and deleted. Click a target in the Scene tab to select it.
- Channel lists accept ranges, for example `3, 17, 40-43`. Channels count from 0.

## Tabs

**Scene.** Top-down view in north and east, and a side view in range and depth. In the side view the
selected target's shadow is dark and the others are light, because targets at different bearings overlap.

**Waveforms.** Pick the first channel, a step between channels, and a 1 x 1, 2 x 2 or 4 x 4 grid. Previous and Next page through
the array and keep your zoom. Drag to pan, use the wheel to zoom, and press Reset zoom to go back. Long
traces are drawn as the smallest and largest sample per pixel, so short peaks do not disappear.

**Imaging.** *Apparent target strength* removes source level, spreading and absorption, so a point target
shows its own target strength at any range. *Received level* is the pressure level in the water. The dashed
outlines are predicted shadows and the rings are ground truth. Move the pointer over the image to read
range, bearing and level.

The results table compares each target with ground truth. With reverberation switched on, the seafloor
counts as background, so output SNR lies below the noise-only theory. For a clean comparison, run the golden
reference checks or switch reverberation off.

## If something goes wrong

- *Results are from an earlier configuration* means you edited the scene after the last run.
- A failed task leaves earlier results on screen and writes the full error to the log.
- With too little memory, lower **Compute and run, Memory limit**, or shorten the recorded range.
