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
5. Press **Compare** (F7). It images the same ping with every algorithm ticked in the **Compare** tab.
6. Press **Export** (Ctrl+E) to write the raw data, ground truth and configuration.

## Buttons

| Button | What it does |
| --- | --- |
| Run | Simulates one ping |
| Verify | Matched filter, focused beamforming and measurement of every target; simulates first if needed |
| Compare | Images the same ping with every ticked algorithm; simulates first if needed |
| Golden reference checks | Tests your array, pulse, water and receiver against theory with one ideal target; takes a minute or more |
| Cancel (Esc) | Stops the running task within about a second; earlier results and finished images stay |
| Export | Writes `.mat` or `.bin`, as volts or ADC codes, in either byte order |

File, Export MATLAB code writes all beamforming algorithms as `.m` files, with the data of the last ping if there is one.

## Configuration panel

- Hover over a field to see what it means, its unit and its limits. Numbers accept forms such as `100e3`.
- A field with a tick box can be switched off. The gray text says what is used instead.
- A value the engine cannot use is outlined in red, the reason appears below the panel, and Run is
  disabled until it is fixed.
- Targets can be added, duplicated and deleted. Click a target in the Scene tab to select it.
- **Library** adds a fish, a ship, a diver, a simple solid or a 3D model of your own (`.obj` or `.stl`). An imported model is taken
  as meters, or as millimeters if it would be too large. Then set its length, its position and, if it lies on its side, the
  forward and up axis. The form shows only the fields that matter for the chosen shape.
- A model file that is missing or damaged is reported below the panel, like any other value the engine cannot use.
- Channel lists accept ranges, for example `3, 17, 40-43`. Channels count from 0.

## Tabs

**Scene.** Top-down view in north and east, and a side view in range and depth. In the side view the
selected target's shadow is dark and the others are light, because targets at different bearings overlap.

**3D scene.** The sonar, its beam, the seafloor, targets and predicted shadows. Drag to turn, hold Shift and drag to move,
scroll to zoom and double-click to reset. The arrow keys turn the view, + and - zoom. Click a target to select it. After Verify
or Compare, *Seafloor shows* lays any of the images on the seafloor. *Vertical scale* stretches heights only.

**Waveforms.** Pick the first channel, a step between channels, and a 1 x 1, 2 x 2 or 4 x 4 grid. Previous and Next page through
the array and keep your zoom. Drag to pan, use the wheel to zoom, and press Reset zoom to go back. Long
traces are drawn as the smallest and largest sample per pixel, so short peaks do not disappear.

**Imaging.** *Apparent target strength* removes source level, spreading and absorption, so a point target
shows its own target strength at any range. *Received level* is the pressure level in the water. The dashed
outlines are predicted shadows and the rings are ground truth. Move the pointer over the image to read
range, bearing and level. The algorithm is set under **Imaging, Beamformer** in the panel on the left.

The results table compares each target with ground truth. With reverberation switched on, the seafloor
counts as background, so output SNR lies below the noise-only theory. For a clean comparison, run the golden
reference checks or switch reverberation off. The table always uses delay and sum, whatever algorithm forms the image.

**Compare.** Tick algorithms on the left; click one to read what it does and change its parameters. After a change, Compare
calculates only the images that are out of date. Every image shows the same ping.

- *Images:* zoom and pan are linked. Double-click an image to enlarge it, and again to return. *Brightest is* scales every
  image to its own peak or all to a common level.
- *Cuts:* bearing and range through the chosen target.
- *Numbers:* time, errors, widths, sidelobes and contrast at the chosen target. Click a heading to sort.

[Beamforming algorithms](beamformers.md) explains the methods, their parameters and how to read a comparison.

## If something goes wrong

- *Results are from an earlier configuration* means you edited the scene after the last run.
- A failed task leaves earlier results on screen and writes the full error to the log.
- With too little memory, shorten the recorded range, use fewer elements, or switch on **Compute and run, Single precision
  sums**. **Memory limit** bounds the batches of scatterers.
- Closing the window cancels whatever is running. The program ends after three seconds at the latest.
