# NikonFirmwarePatch

[简体中文](#简体中文) · [English](#english) · [Changelog](CHANGELOG.md)

## This fork: menu banks, focus shift and Custom frame (`bankmode.py`)

This fork of [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) adds a separate patch for the official **Nikon Z8 C 3.11** firmware, built with `bankmode.py` (branch `z8-menu-bank-behavior`). It can include the toolkit's **RAW pre-capture** and **in-camera pixel-shift merge** from v0.4.0 (`--precapture`, `--pixelshift`, see below); it does not combine with the toolkit's ProRes or open-gate/N-RAW features.

**Status: firmware built from this branch has been flashed successfully onto a Nikon Z8, and the menu-bank, focus shift and Custom frame features have been tested on the camera and work. The newest addition, intervals below 1 s for the interval timer (e0), has not been tested on a camera yet.** Details in [docs/menu-bank.md](docs/menu-bank.md#status). It is still experimental firmware: flash at your own risk (see [LICENSE](LICENSE) and [NOTICE](NOTICE.md)).

### What it adds

| Area | Change |
|---|---|
| Menu banks | **Menu bank behavior** row at the end of the Setup menu: auto-store changes (stock) or keep stored settings (Z7 style), optionally **linking** the photo shooting menu bank and the Custom Settings bank, and a *Save current settings to bank* command. Release mode is stored per bank. |
| Bracketing | The **Bracketing burst** button switches bracketing on while it is held. |
| Focus shift | **Focus end point**: store the current focus position as the end of the series; the camera estimates the number of shots to reach it (on the page and on the focus step width slider). The page shows the end point and the **current focus** distance. The end point is forgotten at standby. |
| i menu | Selecting **Focus shift shooting** in the i menu starts the series from live view. |
| Interval timer | **Intervals below 1 s**: 00:00'00" (as fast as the camera can) and 0.1–0.9 s. *Not camera-tested.* |
| Framing grid | **Custom frame** in Custom Settings › Grid type (photo): crop factor 1.00x–1.50x (0.05 steps) and aspect ratio X:Y (1–99 each, default 1.00x 3:2 = full frame). Live view draws the largest X:Y rectangle centred in the crop area. |

### Menus

Emulator screenshots of the patched firmware (English UI).

| Menu bank behavior (Setup menu) | Focus shift shooting page |
|---|---|
| <img src="docs/images/bankmode-menu-bank-behavior.png" width="420" alt="Menu bank behavior page" /> | <img src="docs/images/bankmode-focus-shift.png" width="420" alt="Focus shift page with end point and current focus rows" /> |
| **Focus end point** | **Grid type with Custom frame** |
| <img src="docs/images/bankmode-focus-end-point.png" width="420" alt="Focus end point sub-page" /> | <img src="docs/images/bankmode-grid-custom-frame.png" width="420" alt="Grid type picker with the Custom frame entry" /> |
| **Custom frame parameters** | |
| <img src="docs/images/bankmode-custom-frame-edit.png" width="420" alt="Custom frame page, crop factor being edited" /> | |

### Build and verify

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag e0 --output build/bank
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank/Z_8_0420.bin --version 04.20 --tag e0
```

Expected output with these arguments: `Z_8_0420.bin`, SHA-256 `8ae3523b48b983e1defda5eb7f7a06e197035a0d363d88cafbf6ff1c41370c1b`.

**With the toolkit's RAW pre-capture and pixel-shift merge (v0.4.0)** (C15/C30 HE/HE★ RAW and pre-capture in FX and DX, see the v0.4.0 [RAW/pre-capture guide](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/v0.4.0/docs/raw-precapture.md); Photo shooting menu › Pixel shift merge, see the v0.4.0 [pixel-shift guide](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/v0.4.0/docs/pixelshift.md)): from the [v0.4.0 toolkit ZIP](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/v0.4.0/NikonFirmwarePatch-v0.4.0-toolkit.zip) copy `resources/precapture.bin`, `resources/pixelshift.bin` and `resources/pixelshift-af.bin` to `resources/precapture-v0.4.0.bin`, `resources/pixelshift-v0.4.0.bin` and `resources/pixelshift-af-v0.4.0.bin`, then

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag i3 --precapture --lossless-he --stop-budget 3 --pixelshift --output build/bank-photo
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank-photo/Z_8_0420.bin --version 04.20 --tag i3 --precapture --lossless-he --stop-budget 3 --pixelshift
```

Expected: SHA-256 `6a64e3ec10b1b465c750bd36f67e65ae4e6ffaf50db64b8257ce0f69c3d65fd1`. **k2** (tag `k2`, same flags as k0) adds two ramp shapes to k1's weighted mean, **smooth** (smoothstep) and **exponential**, chosen in the RAMP row's OK cycle with the direction (nine ramps; [details](docs/stack-merge.md#weighted-mean-ramp-k1-linear-k2-smooth-and-exponential)); Ubuntu clang 18.1.3: `af06a293f7392f6ebe79af7149f6c378a14bcae2cf7dc89bcc58ce5f1bdb13e6`, host-tested exact, merge run end to end in the emulator, not camera-tested. The k1 build was `e07878ff9a134ceb41a6442098da197601c13bc9b337c3990a8e61f0f7ef9cf3`. **k1** (tag `k1`, same flags as k0) adds a weighted mean with a linear weight ramp (up, down or both, chosen with OK on the series' RAMP row) to the stack merge, so trails of moving subjects fade in or out; Ubuntu clang 18.1.3: `e07878ff9a134ceb41a6442098da197601c13bc9b337c3990a8e61f0f7ef9cf3`, host-tested exact, merge run end to end in the emulator, not camera-tested. The k0 build was `37876de53643da5bafd819d36576931ef834618e6d528fa07fbfd6a46c4e622c`. **k0** adds `--stack-merge` (with `--pixelshift`, tag `k0`): the pixel-shift merge page also merges a series of ordinary NEFs into one NEF by mean (AVG) or median (MED), see [docs/stack-merge.md](docs/stack-merge.md); the merge unit is compiled from `z8merge/src` with clang (Ubuntu clang 18.1.3: `37876de53643da5bafd819d36576931ef834618e6d528fa07fbfd6a46c4e622c`; another compiler gives another hash), merge run end to end in the z8-qemu emulator (outputs byte-identical to the host tests), not camera-tested. Without `--stack-merge` the build is i3. i3 = i2 (same code, new version tag) after the j0 attempt was withdrawn: j0 brought **Name folders by date** back on the file-creation path and failed on the camera (the first file after a date change missed the new folder, and after a bank switch no photo was saved), so the feature is removed again ([details](docs/menu-bank.md#one-folder-per-day-removed-in-i2)). The i2 build was `dc297805f2eca03c936562384beb86175e2430ae5ce3980a9a22d3d43b91208e`. i2 = i1 **without Name folders by date** (removed entirely: every site it used is stock again); the custom frame still follows the Custom Settings bank ([details](docs/menu-bank.md#one-folder-per-day-removed-in-i2)). The i1 build was `a0af2810814cd517e64a8a193758ecef944b406db0b2352ec50e6cd1d1139714`. i1 = h9 with **Name folders by date** renaming only (folder number kept), a second startup check on the first shooting-screen tick, and a temporary status readout on the row ([details](docs/menu-bank.md#one-folder-per-day-g0)). The h9 build was `657c2f6d199e953d50e1b5ddf6826ab876e65c3c605624cc523df3524b150874`. h9 = h8 with **Name folders by date** per shooting menu bank (and the date check after a bank switch) and the **Custom frame** size / ratio per Custom Settings bank ([details](docs/menu-bank.md#settings-that-follow-the-banks-h9)). The h8 build was `5653707a64df58656aa07d933ba30fb0702881da1b78811f5cd1c37d07290ea0`. h8 = h7 with the date check limited to the first card mount after power-on (a card inserted later never renames the folder). The h7 build was `5ad78b85da2826a6377b1bc5f8648fba75bfe23065c54e9c20ef36500e4e3d13`. h7 = h5 with **Name folders by date** checked when the card is mounted (power-on, card inserted) or, if the clock is loaded later, when the clock is set; nothing runs while shooting. The h6 build was `0c7193ecb0e727c140111b72931cc59f161d8610aabacea3b6b5a40418977429`. h6 = h5 with **Name folders by date fixed**: the date check now runs where a shot creates its files (g0..h5 hooked a check a normal shot never reaches, so the setting did nothing). The h5 build was `e371352c57069a964eaea70e14d1f9916792433705d94107ef5b5f825bf705f5`. h5 = g1 with the Auto ISO dials: with ISO held and Auto ISO on, the main dial sets the Auto ISO maximum and the sub dial (P / A) the minimum shutter speed, both shown live in the ISO / shutter fields (rear screen and viewfinder; camera-tested as the o2 test build; [details](docs/menu-bank.md#auto-iso-dials-with-live-display-h5)). The h4 build was `005e5e28cf0fc3fe8c138037205134d586e66609599be2f5e0a5be6231a6f24e`. h4 = h2 without any minimum shutter speed change (free dial stock again). The h2 build was `89e55be061082b37f00d958a8a1c4ce4e7b0ba2e6432fca62bc14b2d9605d2db`. h2 = h1 + switching Auto ISO off during the ISO hold restores the ISO setting at once. h1 = g1 with two Auto ISO changes (photo, Auto ISO on): holding the ISO button edits the Auto ISO maximum sensitivity in the stock ISO display (the ISO setting is restored on release), and in A mode the free command dial sets the Auto ISO minimum shutter speed when Easy exposure compensation is Off ([details](docs/menu-bank.md#auto-iso-dials-with-live-display-h5); not tested on a camera). The g1 build was `25223ee464e36f4c62dea5f90ab1a3067b4184e6e0c9c191ff76469158a8cdc7`. g1 = g0 with the pre-capture stop limit (`Z8PRESTP.BIN`) raised from 1.5 s to 3 s ([details](docs/menu-bank.md#pre-capture-stop-budget-g1); delete an existing `Z8PRESTP.BIN` from the card). The g0 build was `7c66f4be8e6c77323627f3566dfb53cfadafbd2507d3255021f5c3bf92ab648f`. g0 adds **Storage folder › Name folders by date** (one folder per day, e.g. `101NOV28`; see [docs/menu-bank.md](docs/menu-bank.md#one-folder-per-day-g0)) and fixes the f2/f3 menu texts that pixel shift's strings had replaced. The f3 build was `fe339c074f8a303416264cdd9b70ef50922cb923edb3a83efe7f9f9a601f8951`. `--lossless-he` makes RAW recording "lossless compressed" record HE in C15/C30 instead of v0.4.0's HE★. Without it (tag f2): `5233736a83472025d0782b543daa7975f17265d9aaab1136efee324c33cb84f7`; `--precapture` alone (tag f1): `fd6c9d2be4691b70b3c9ff99149e4e5f73f556d6a5c96ba281d0fff2111963b5`. The combination itself has not been tested on a camera (see [docs/menu-bank.md](docs/menu-bank.md#with-the-toolkits-pixel-shift-merge-f2-toolkit-v040)). Requirements, the test harness and details: [docs/menu-bank.md](docs/menu-bank.md). The repository contains source only: no Nikon firmware, patched firmware or extracted firmware data. Obtain the official input from [Nikon](https://downloadcenter.nikonimglib.com/en/download/fw/606.html).

---

## 功能预览 / Feature preview

英文模拟器界面，用于展示功能菜单。Emulator UI in English, illustrating the feature menus.

| ProRes 画质 / ProRes quality | 像素位移合成 / Pixel-shift merge |
|---|---|
| <img src="docs/images/prores-quality-options.png" width="420" alt="ProRes quality menu" /> | <img src="docs/images/pixelshift-groups.png" width="420" alt="Pixel-shift group selection" /> |
| **开放门帧率 / Open-gate frame rates** | **N-RAW 四档 / N-RAW quality tiers** |
| <img src="docs/images/opengate-frame-rates.png" width="420" alt="Open-gate modes at the top of the frame-rate menu" /> | <img src="docs/images/nraw-quality-tiers.png" width="420" alt="Four N-RAW quality tiers" /> |

## 简体中文

**当前版本：v0.3.0。** 本工具从官方 **Nikon Z8 C 3.11** 生成用户选择功能的固件。上一公开版为 [v0.2.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.2.0)，变化见[更新日志](CHANGELOG.md)。

| 选项 | 功能 |
|---|---|
| `prores` | ProRes HQ／Standard／LT／Proxy，按视频拍摄菜单库分别保存 |
| `precapture` | C15／C30 HE／HE★ RAW 连拍与预拍，普通画质菜单控制，计入 NEF 的剩余张数 |
| `pixelshift` | 机内浏览、选择像素位移组并合成 NEFX |
| `opengate-nraw` | FX 3:2 开放门 8.3K 30／25／24p，以及 N-RAW High／Fine／Normal／Basic 四档 |

任意非空选择共 15 种。ProRes 与“开放门＋N-RAW”可分别构建；开放门和 N-RAW 四档合为一个选项。

**这是实验固件，构建或安装可能造成数据丢失、卡损坏或相机故障。** 离线检查不等于实机安全保证，请勿用于不可替代的工作。无担保及责任条款见 [LICENSE](LICENSE) 和 [NOTICE](NOTICE.md)。

请自行从 [Nikon](https://downloadcenter.nikonimglib.com/en/download/fw/606.html) 取得官方输入并遵守其条款。工具包包含源码及四份自编译补丁，不分发完整 Nikon 固件、实拍原片或编译器；工具不会自动写卡或操作相机。

### 构建与核验

从 [v0.3.0 Release](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.3.0) 下载完整 [toolkit ZIP](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/v0.3.0/NikonFirmwarePatch-v0.3.0-toolkit.zip)。Git 克隆及自动源码包只有源码，需要显式加 `--code-source source --compiler clang`；不要混用 v0.2.0 二进制。

需要 Python 3.10+ 和 `requirements.txt` 中的依赖。默认预编译模式不需要 Clang，不会下载补丁或静默转为编译；缺失或改动的机器码会阻止构建。已核对的源码编译器为 Apple clang 21.0.0（clang-2100.1.1.101）；其他编译器须产生相同的固定字节和入口地址。

安装依赖、构建并核验全功能固件：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python patch.py "/path/to/Z_8_0311.bin" --features prores precapture pixelshift opengate-nraw --check
python patch.py "/path/to/Z_8_0311.bin" --features prores precapture pixelshift opengate-nraw --version 04.05 --tag p0 --output build/all
python verify.py "/path/to/Z_8_0311.bin" "build/all/Z_8_0405.bin" --features prores precapture pixelshift opengate-nraw --version 04.05 --tag p0
```

单独构建功能或使用交互选择：

```sh
python patch.py "/path/to/Z_8_0311.bin" --features prores --version 04.06 --tag p0 --output build/prores
python patch.py "/path/to/Z_8_0311.bin" --features opengate-nraw --version 04.07 --tag p0 --output build/opengate
python patch.py "/path/to/Z_8_0311.bin" --interactive --version 04.08 --tag p0 --output build/chosen
```

Windows 使用 `py -3 -m venv .venv` 创建环境，用 `.\.venv\Scripts\Activate.ps1` 激活，然后运行相同的 Python 命令。完整构建回归在 macOS 上完成。

未指定功能时默认只选 ProRes。版本格式为 `NN.NN`，tag 为小写字母加数字。Z8 支持降级和同版本重刷，不要求版本高于机身。工具不能读取机身版本或保证安装成功。

每次都从原厂输入构建，不把修改后的输出再次作为输入。已有输入或输出目录不会被覆盖。输出包含 `.bin`、`manifest.json` 和 `SHA256SUMS.txt`；独立调用 `verify.py` 时应提供预期功能、版本与 tag。

### 使用与文档

- 功能指南：[ProRes](docs/prores.md#简体中文)、[RAW／预拍摄](docs/raw-precapture.md#简体中文)、[像素位移](docs/pixelshift.md#简体中文)、[开放门／N-RAW](docs/opengate-nraw.md#简体中文)。
- [已知问题与功能限制](docs/known-issues.md)、[当前验证](docs/validation.md)、[上一公开版记录](docs/validation-v0.2.0.md)。
- [发布包与独立验证](docs/releases.md)、[更新日志](CHANGELOG.md)。

发现 `Z8PRESTP.BIN` 或 RAW 意外退成 JPEG 时，停止拍摄、等待写入结束并保留两卡文件，按[停止文件指南](docs/stop-file.md)处理。空的同名文件也会生效。

开发者回归命令：`python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report build/combinations.json`，需要已核对的源码编译器。源码采用 GPL-3.0-only；不改变 Nikon 固件的许可。本项目与 Nikon 无隶属关系。

## English

**Current version: v0.3.0.** This toolkit builds selected features from official **Nikon Z8 C 3.11**. The previous public release is [v0.2.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.2.0); see the [changelog](CHANGELOG.md).

| Option | Feature |
|---|---|
| `prores` | ProRes HQ/Standard/LT/Proxy, stored per movie shooting bank |
| `precapture` | C15/C30 HE/HE★ RAW and pre-capture, ordinary-menu controls and NEF-aware remaining counts |
| `pixelshift` | In-camera pixel-shift group browsing, selection and NEFX merging |
| `opengate-nraw` | FX 3:2 open gate at 8.3K 30/25/24p and N-RAW High/Fine/Normal/Basic |

Choose any nonempty subset: 15 combinations. ProRes and open gate/N-RAW can be built separately; open gate and the four N-RAW tiers are one option.

**Experimental firmware: building or installing can cause data loss, card corruption or camera malfunction.** Offline checks do not guarantee camera safety. Do not use it for irreplaceable work. See the warranty and liability terms in [LICENSE](LICENSE) and [NOTICE](NOTICE.md).

Obtain the official input yourself from [Nikon](https://downloadcenter.nikonimglib.com/en/download/fw/606.html), subject to its terms. The toolkit contains source and four compiled patch units, not complete Nikon firmware, photographs or a compiler. It never writes a card or operates a camera.

### Build and verify

Download the complete [toolkit ZIP](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/v0.3.0/NikonFirmwarePatch-v0.3.0-toolkit.zip) from the [v0.3.0 Release](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.3.0). Git clones and automatic source archives contain source only; add `--code-source source --compiler clang`. Do not mix v0.2.0 binaries with this source.

Python 3.10+ and the dependencies in `requirements.txt` are required. Default prebuilt mode needs no Clang and performs no downloads or compilation fallback. Missing or altered patch bytes stop the build. The reviewed source compiler is Apple clang 21.0.0 (clang-2100.1.1.101); another compiler must produce the same pinned bytes and entry addresses.

Install dependencies, then build and verify the all-features firmware:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python patch.py "/path/to/Z_8_0311.bin" --features prores precapture pixelshift opengate-nraw --check
python patch.py "/path/to/Z_8_0311.bin" --features prores precapture pixelshift opengate-nraw --version 04.05 --tag p0 --output build/all
python verify.py "/path/to/Z_8_0311.bin" "build/all/Z_8_0405.bin" --features prores precapture pixelshift opengate-nraw --version 04.05 --tag p0
```

Build individual features or use interactive selection:

```sh
python patch.py "/path/to/Z_8_0311.bin" --features prores --version 04.06 --tag p0 --output build/prores
python patch.py "/path/to/Z_8_0311.bin" --features opengate-nraw --version 04.07 --tag p0 --output build/opengate
python patch.py "/path/to/Z_8_0311.bin" --interactive --version 04.08 --tag p0 --output build/chosen
```

On Windows, create the environment with `py -3 -m venv .venv` and activate `.\.venv\Scripts\Activate.ps1`, then run the same Python commands. Full build regression was performed on macOS.

The default is ProRes only when no feature selection is supplied. Versions use `NN.NN`; tags use a lowercase letter and digit. Z8 supports downgrade and same-version reinstall, so the version need not exceed the installed one. The toolkit cannot read the camera version or guarantee installation.

Build from the official input each time; never use a patched output as input. Existing inputs/output directories are not overwritten. Outputs are the `.bin`, `manifest.json` and `SHA256SUMS.txt`. When invoking `verify.py` separately, specify the expected features, version and tag.

### Use and documentation

- Feature guides: [ProRes](docs/prores.md#english), [RAW/pre-capture](docs/raw-precapture.md#english), [pixel shift](docs/pixelshift.md#english), [open gate/N-RAW](docs/opengate-nraw.md#english).
- [Known issues and limits](docs/known-issues.md#english), [current validation](docs/validation.md), [previous public release](docs/validation-v0.2.0.md).
- [Release contents and verification](docs/releases.md), [changelog](CHANGELOG.md).

If you find `Z8PRESTP.BIN` or unexpected JPEG-only output, stop shooting, let writes finish and preserve both cards' files. Follow the [stop-file guide](docs/stop-file.md#english-summary). An empty marker also takes effect.

Developer regression: `python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report build/combinations.json`, using the reviewed source compiler. Source is GPL-3.0-only; Nikon firmware is not relicensed. This project is not affiliated with Nikon.

## 致谢 / Acknowledgements

感谢以下贡献者，**排名不分先后**。Acknowledgements are in no particular order.

- [@Mei-MingLe（日月）](https://github.com/Mei-MingLe)：提供研究思路和分析。
- [@heavensabove（pai）](https://github.com/heavensabove)：提供像素位移合成的基础代码和基础工作。
- [@y-g-jiang（Jiang Yaogeng）](https://github.com/y-g-jiang)：提供研究思路与建议，并通过技术讨论帮助完善方案。
- [@ShiSheng233（锂化溴）](https://github.com/ShiSheng233)：提供开放门的思路、框架及相关参考实现。
- [@aoyukkk（傲宇）](https://github.com/aoyukkk)、[@South-Bridge（琴岛唯一指定哥布林）](https://github.com/South-Bridge)和“追晚霞的流浪汉”：协助开发、开展实机测试并反馈问题。

English descriptions of these contributions are included in [NOTICE](NOTICE.md#contributor-acknowledgements).

感谢 [RdWing/z8-qemu](https://github.com/RdWing/z8-qemu)、[WonderLantern/z9-qemu](https://github.com/WonderLantern/z9-qemu)、[WonderLantern/z7-qemu](https://github.com/WonderLantern/z7-qemu)与 [QEMU](https://www.qemu.org/) 的基础工作；依赖与许可范围见 [NOTICE](NOTICE.md)。
