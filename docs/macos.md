# Fastball on macOS (Apple Silicon / ARM64)

Native macOS Apple Silicon (ARM64) support for Fastball (**MLB The Show 26**, Nintendo Switch v1.0.20) using **MoltenVK** (Vulkan 1.3 over Metal) and **SDL3**.

> **Legal notice:** This repository contains **no** game code, ROMs, assets, or decryption keys. You must supply your own legally obtained Switch `.nsp` dumps and `prod.keys` / `title.keys`.

---

## Tested Hardware & Stack

- **Machine:** MacBook Pro M1 Max (10-core CPU, 32-core GPU, 32 GB Unified Memory, 120 Hz ProMotion)
- **OS:** macOS 27.2.1 (`arm64`)
- **Graphics:** Homebrew `vulkan-loader` 1.4.363 + `molten-vk` 1.4.2 (`apiVersion 1.3.357`)
- **Windowing / Input / Audio:** Homebrew `sdl3` 3.4.20

---

## Prerequisites

1. **Xcode Command Line Tools:**
   ```bash
   xcode-select --install
   ```
2. **Homebrew packages:**
   ```bash
   brew install vulkan-loader molten-vk sdl3 ninja python@3
   ```
3. **.NET SDK** (for building the NativeAOT `osx-arm64` shader translator `totk_xlate`):
   ```bash
   brew install --cask dotnet-sdk
   ```
4. **Python virtual environment** inside the repository root:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install numpy Pillow
   ```

---

## Building & Packaging from Source

Place your own Switch dumps (`<base>.nsp` and `<update-1.0.20>.nsp`) and `prod.keys` / `title.keys` in `gamefiles/` (git-ignored).

```bash
# 1. Extract ExeFS and RomFS from your own NSP dumps (~37 GB)
.venv/bin/python -I tools/romfs_dump.py \
  --keys gamefiles/prod.keys \
  --titlekeys gamefiles/title.keys \
  --extract-all "gamefiles/<base>.nsp" "gamefiles/<update>.nsp" work/romfs

# 2. Generate recompiled C code with 1.0.20 patches
.venv/bin/python -I recomp/gen.py \
  --exefs work/update/exefs \
  --out work/gen \
  --modules main,sdk \
  --patches tools/data/patches-1.0.20.txt

# 3. Fetch Vulkan headers / VMA and build the NativeAOT osx-arm64 shader translator
.venv/bin/python -I tools/fetch_deps.py
.venv/bin/python -I tools/build_xlate.py

# 4. Build the native ARM64 binary (work/build/mlb)
.venv/bin/python -I tools/build.py
# Incremental rebuilds:
ninja -f work/build/build.ninja

# 5. Package /Applications/MLB The Show 26.app (with Metal Performance HUD enabled)
.venv/bin/python tools/make_macos_app.py
```

---

## Key Porting & MoltenVK Engineering Changes

### 1. Apple Silicon ARM64 Runtime (`runtime/core/`)
- **[`runtime/core/platform/darwin.c`](../runtime/core/platform/darwin.c):** POSIX/Mach threading, virtual memory reservation, coalesced 16 KiB `mprotect` write-tracking in `plat_mem_written()`, `plat_file_read()` NUL-termination fix (prevents infinite shader re-translation loops), `SDL_RunOnMainThread` wrapper for fatal message boxes, and hardened `plat_child_start()` / `plat_child_stop()`.
- **Mach-O & ARM64 ABI:** `__DATA,__recomp_*` Mach-O section macros, `-ffixed-x15` register reservation, ARM64 SIMD inline assembly constraints (`simd.h`, `simd_fp.h`), and macOS virtual address carveout (`memory.c`, `kernel.c`).
- **Crypto:** Added macOS `CommonCrypto` (`CCCrypt`) AES-ECB backend in [`tools/swcrypto.py`](../tools/swcrypto.py).

### 2. MoltenVK / Metal Rendering Fixes (`runtime/gfx/`)
- **Metal Argument Buffers Fallback (`mvk_push_ok()` in `vk_pipeline.c`):** Layouts exceeding Metal's direct per-stage limits (`>16` samplers, `>96` textures, `>10` vertex buffers, `>20` fragment/compute buffers) automatically fall back from push descriptors to normal descriptor sets so MoltenVK uses Metal Argument Buffers.
- **`NVN 0x3e` (`A2B10G10R10_UINT_PACK32`) Emulation (`vk_pipeline.c`):** Emulated via `VK_FORMAT_R32_UINT` + `spirv_unpack_1010102_u()` SPIR-V bitfield unpacking.
- **Portability Subset & Locals:** Chained `VkPhysicalDevicePortabilitySubsetFeaturesKHR` in `vk_device.c` and defaulted `TOTK_ZERO_LOCALS=1` on `__APPLE__` in `vk_caps.c`.
- **Fragment-Only `NoContraction` Stripping (`spirv_fixup()` in `vk_pipeline.c`):** Strips `OpDecorate ... NoContraction` on Fragment Shaders only (eliminating `[[clang::optnone]]` overhead in Metal for ~8 ms GPU / 60+ FPS) while preserving exact IEEE-754 math on Vertex & Compute shaders (`MVK_CONFIG_FAST_MATH_ENABLED=0`).
- **MoltenVK 1.4.2 `0x01CDC0DE` Handle-Clobbering Workaround (`vk_device.c`):** Disabled `VkDebugUtilsMessengerEXT` by default on `__APPLE__` (`ab_want` off unless `TOTK_ADDR_REPORT=1`), avoiding an upstream MoltenVK 1.4.2 bug where `MVKDispatchableVulkanAPIObject::getVkHandle()` overwrites `VkQueue` with `ICD_LOADER_MAGIC` (`0x01CDC0DE`) during `reportMessage`.

### 3. Display & Framerate (`gfx_window_sdl.c`, `cfg.c`, `framerate.c`)
- **1x Native Display Presentation:** Disables 2x Retina backing (`SDL_WINDOW_HIGH_PIXEL_DENSITY`) by default on `__APPLE__` (opt-in via `MLB_HIDPI=1`) for crisp `Direct` presentation instead of `Composited` 3600x2000 overhead.
- **Unlocked Framerate:** Defaults `VK_PRESENT=immediate`, `SPLIT_DRAWS=0`, and `FPS_LIMIT=display` (120 Hz ProMotion unlocked, without locking to 30 FPS).

---

## Useful Environment Variables & Logs

- `MTL_HUD_ENABLED=1` — Enables Apple's Metal Performance HUD (enabled by default in `Info.plist`).
- `MLB_HIDPI=1` — Opt-in 2x Retina backing scale.
- `TOTK_PIPELINE_CACHE` — Persists Vulkan pipeline cache (`work/build/pipeline-cache.bin`).
- **Logs:** `/Applications/MLB The Show 26.app/Contents/MacOS/logs/mlb.log` and `mvk-stderr.log` (unbuffered).
