# DFM 7742 云端编译包

给 iQOO 15（PD2505）
`6.12.58-android16-6-gdd6fd5c98918-abogki543627742-4k` 编一个能用的 `dfm.ko`。

## 为什么需要自己编

| | 你的机器 | 上游 release |
|---|---|---|
| 内核 | 6.12.58-android16-6-gdd6fd5c98918-abogki543627742-4k | — |
| dfm.ko vermagic | — | `6.12.76-4k` |

用 `ksud insmod` 能强行加载（vermagic 被改写），但模块内部是按 6.12.76 的头文件/结构偏移编的，
在这台 6.12.58 上：`avc_denied` 探针、`file_io`、`kgsl` 这些浅层功能能跑，
到了 `game layer` 就 bridge 失败（`error=56`）。别人 6.12.76 的机器正常，就是这个原因。

## 包里有什么

```
.github/workflows/build-dfm-7742.yml  云端编译流程
enkernel-main/                        上游模块源码（dfm.c 等）
kernel.config                         你设备的真实 .config（从 /proc/config.gz 拉出）
Module.symvers                        从你设备 355 个 vendor 模块反推的 CRC 表（4110 符号，零冲突）
verify_ko.py                          编译后校验 vermagic / hook 符号
```

## 使用步骤

### 1. 准备内核源码

去 <https://opensource.vivo.com/>，按机型 `PD2505` / `V2505A`、版本 `PD2505D_A_17.1.10.2` 下载
6.12.58 内核源码，打成 `tar.gz`。

> 必须用 vivo 的源码树，不能用 GKI 通用树：`kgsl.c`、`dfm_hwb.c` 这些依赖高通 vendor 头文件。

### 2. 建仓库

```bash
git init dfm-build && cd dfm-build
# 把本包内容解压进来
git add -A && git commit -m init
git remote add origin https://github.com/<你>/dfm-build.git
git push -u origin main
```

### 3. 上传内核源码

把这个 tar.gz 上传到该仓库的 Release（或任何可直链下载的地方），拿到 URL。

### 4. 跑 workflow

GitHub → Actions → `build-dfm-7742` → Run workflow，填 `kernel_url`。

跑完在 Artifacts 里下载 `dfm-7742`，里面就是 `dfm.ko`。

### 5. 验证并加载

```bash
python verify_ko.py dfm.ko --vermagic 6.12.58-android16-6-gdd6fd5c98918-abogki543627742-4k
# 期望：vermagic exact match + 5 个 hook 符号 OK

adb push dfm.ko /data/local/tmp/dfm16.ko
adb shell su -c '/data/adb/ksu/bin/ksud insmod /data/local/tmp/dfm16.ko'
adb shell su -c 'grep "^dfm " /proc/modules; dmesg | grep -i dfm | tail -10'
```

## 可能踩的坑

| 现象 | 原因 | 处理 |
|---|---|---|
| `invalid module format` | UTS_RELEASE 被 make 覆盖 | workflow 里改完 release 后不要再跑 `olddefconfig` |
| `disagrees about version of symbol` | CRC 不匹配 | 用包里的 Module.symvers；若仍缺，从设备再抓几个 ko 补 |
| `Unknown symbol kgsl_*` | 用了 GKI 树而不是 vivo 树 | 换源码 |
| `CFI failure` | clang 版本与内核不一致 | workflow 已用 ddk 镜像；若还报，换更接近的镜像 tag |
| 模块加载成功但 game layer 仍 error=56 | 结构偏移仍不对 | 确认 `.config` 用的是 `kernel.config`，且 `CONFIG_LOCALVERSION_AUTO` 已关 |

## 更省事的选择

直接找作者要 6.12.58 的构建（他只要把 CI 的 `KERNEL_SRC` 换成这棵树的产物重跑 workflow）。
自己编适合拿不到、又不想等的情况。
