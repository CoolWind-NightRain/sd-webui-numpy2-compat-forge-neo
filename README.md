# NumPy 2.x 兼容扩展（Forge Neo）

目录：`E:\Stable Diffusion WebUI Forge Neo\extensions\sd-webui-numpy2-compat-forge-neo`

## 1. 适用范围

- 目标运行时：Forge Neo 自带的 `E:\Stable Diffusion WebUI Forge Neo\python\python.exe`
  （Python 3.13.11 + NumPy **2.3.5**）。**不降级 NumPy、不修改任何 pip 包。**
- 生效对象：所有在 Forge `scripts.load_scripts()` 阶段加载的扩展脚本（本扩展通过
  `metadata.ini` 的 `Before` 字段排在现有全部 13 个扩展之前，不依赖目录名首字母）。
  如果以后新增扩展的目录名排在 `sd-webui-numpy2-compat-forge-neo` 之前，请把它的
  目录名（小写）加入 `metadata.ini` 的 `Before` 列表，以保证 shim 先加载。
- 审计结果：扫描 `extensions` 下 13 个扩展（336 个 `.py` 文件，其中 37 个包含 NumPy
  引用）未发现 `np.int` / `np.float` / `np.bool` / 已移除 `numpy.lib.*` 子模块 /
  `copy=False` 等实际触发点；`stable-diffusion-webui-wd14-tagger/requirements.txt`
  仅是不带版本约束的 `numpy`。因此 **Forge 侧不需要直接改第三方扩展源码**，本扩展
  作为运行时安全网，防止后续新增/更新的扩展再次踩坑。
- 不适用：针对 NumPy 1.x 头文件编译的二进制扩展（`.pyd`/`.so`）的 ABI 不兼容无法
  通过 Python 层 shim 修复，需要重新编译/重装对应 wheel；核心 WebUI 自身的 NumPy 2
  兼容问题也不在本扩展范围。

## 2. 启用 / 禁用与安装

- **安装**：本目录已就位，无需执行 pip。Forge 启动时会自动识别并加载
  `scripts/numpy2_compat.py`。从 GitHub 安装时，将仓库放到
  `extensions\sd-webui-numpy2-compat-forge-neo`（例如
  `git clone https://github.com/CoolWind-NightRain/sd-webui-numpy2-compat-forge-neo.git "<Forge目录>\extensions\sd-webui-numpy2-compat-forge-neo"`）。
  启动日志应出现一行：
  ```
  [numpy2-compat] v1.0.0 active on numpy 2.3.5: aliases+41, submodules+12, copy_false_compat=on
  ```
  该行在每个 Forge 进程首次加载时打印一次（`apply()` 幂等）。
- **启用**：保持目录名不变且扩展处于启用状态（Settings → Extensions 中勾选）。
- **临时禁用（不删除文件）**：启动前设置环境变量 `NUMPY2_COMPAT_DISABLE=1`，
  例如 `set NUMPY2_COMPAT_DISABLE=1` 后再启动 `webui-user.bat`；日志会打印
  `[numpy2-compat] disabled via NUMPY2_COMPAT_DISABLE`。
- **永久禁用**：在 Settings → Extensions 取消勾选本扩展并重启；或通过启动参数
  `--disable-extra-extensions` / `--disable-all-extensions`；或把本目录移出
  `extensions\` 目录（Forge 会扫描该目录下所有子目录，仅修改目录名后缀不会自动禁用）。
- **仅关闭 `copy=False` 兼容包装**（保留别名与子模块修复）：
  `set NUMPY2_COMPAT_NO_COPY_SHIM=1`。

## 3. 运行时做了什么

核心文件 `numpy2_compat.py`（与 ComfyUI 侧副本字节一致）：

1. **恢复 NumPy 1.x 已移除别名/常量**（只补缺失属性，不覆盖 NumPy 2 已有实现）：
   - `np.int`→`int`、`np.float`→`float`、`np.complex`→`complex`、`np.object`→`object`、
     `np.str`→`str`、`np.unicode`→`np.str_`；`np.bool` 若缺失补 `np.bool_`。
   - `np.float_`→`np.float64`、`np.complex_`→`np.complex128`、`np.string_`→`np.bytes_`、
     `np.unicode_`→`np.str_`、`np.bool8`→`np.bool_`；`int0/uint0/void0/...`、
     `longfloat/singlecomplex/cfloat/longcomplex/clongfloat` 等旧标量别名。
   - `np.NaN/np.NAN/np.Inf/np.Infinity/np.PINF/np.NINF/np.PZERO/np.NZERO/np.infty`。
   - `np.product`→`np.prod`、`np.cumproduct`→`np.cumprod`、`np.row_stack`→`np.vstack`、
     `np.in1d`→`np.isin`、`np.trapz`→`np.trapezoid`、`np.alltrue`→`np.all`、
     `np.sometrue`→`np.any`、`np.round_`→`np.round`、`np.msort`、`np.mat`、
     `np.asfarray`、`np.find_common_type`、`np.issubsctype`。
2. **恢复旧 `numpy.lib.*` 子模块路径**（仅当旧路径不存在时注册别名）：
   `function_base`、`arraysetops`、`type_check`、`shape_base`、`polynomial`、
   `twodim_base`、`nanfunctions`、`index_tricks`、`histograms`、`utils`、
   `ufunclike`、`emath` → 对应 `numpy.lib._*_impl` / `scimath` 模块。
   例如 `from numpy.lib.type_check import isrealobj` 重新可用。
3. **`np.array/asarray/asanyarray(..., copy=False)` 兼容包装**：
   NumPy 2 下需要复制时会抛
   `ValueError: Unable to avoid copy while creating an array as requested`。
   包装器仅在捕获到该错误且 `copy=False` 时以 `copy=None` 重试（等价官方迁移建议
   `copy=False` → `asarray`）；原本成功的路径直接透传，不改变返回值/内存语义。
4. 不修改 NumPy 版本、不写 site-packages、不改第三方源码、不注册 UI 控件。

已知语义注意点：shim 中 `np.float = float` 只解决引用报错；若旧代码写
`np.issubdtype(np.float32, np.float)`，由于 `float` 在 NumPy 中映射为 `float64`，
`float32` 仍返回 `False`（旧版同样依赖 `np.float` 为内置 `float` 时的行为）。此类
语义问题应优先把源码改为 `np.floating`（ComfyUI 的 controlnet_aux 已按此直接修补）。

## 4. 验证用例与结果

用 Forge 自带解释器运行内置自检：

```powershell
& 'E:\Stable Diffusion WebUI Forge Neo\python\python.exe' `
  'E:\Stable Diffusion WebUI Forge Neo\extensions\sd-webui-numpy2-compat-forge-neo\verify.py'
```

已验证通过（2026-12-25，Python 3.13.11 / NumPy 2.3.5）：

| 典型报错 / 场景 | 修复前 | 修复后验证 |
|---|---|---|
| `AttributeError: module 'numpy' has no attribute 'float'`（`np.float` / `np.int` / `np.object` / `np.str`） | 缺失 | `np.float is float`、`np.int is int`、`np.object is object`、`np.str is str` |
| `np.zeros(..., dtype=np.float)` / `dtype=np.int` / `dtype=np.bool` | 报错 | 分别生成 `float64` / `int` / `bool_` 数组 |
| `np.float_`、`np.complex_`、`np.string_`、`np.unicode_`、`np.bool8`、`np.NaN`、`np.Inf` 等 | 缺失 | 全部可用且数值正确 |
| `np.product` / `cumproduct` / `row_stack` / `in1d` / `trapz` / `asfarray` 等 | 缺失 | 返回值与旧 API 一致 |
| `ModuleNotFoundError: No module named 'numpy.lib.type_check'` 等 | 缺失 | 12 个旧 `numpy.lib.*` 子模块可导入并调用（`average`、`isrealobj` 等） |
| `np.array([1,2,3], copy=False)` 抛 `Unable to avoid copy...` | `ValueError` | 成功返回数组；`np.array(existing, copy=False) is existing`；`copy=True` 仍复制 |
| 重复加载 / 重复执行 | — | 第二次 `apply()` 返回 `already_applied=True`，无重复包装 |
| 新进程加载 `scripts/numpy2_compat.py` | 无日志/无 shim | 输出 `[numpy2-compat] v... active...` 且断言通过，最终输出 `FORGE_NUMPY2_COMPAT_VERIFY_OK` |

实际一次验证输出摘要：
```
Python 3.13.11 | NumPy 2.3.5 | E:\Stable Diffusion WebUI Forge Neo\python\python.exe
Before shim: np.float=False, np.bool=True, numpy.lib.function_base_loaded=False, copy=False(list)=ValueError, old_float_access=missing
[numpy2-compat] v1.0.0 active on numpy 2.3.5: aliases+41, submodules+12, copy_false_compat=on
Shim stats: aliases=41, submodules=12, copy_wrappers=3
Fresh loader process: [numpy2-compat] v1.0.0 active on numpy 2.3.5: aliases+41, submodules+12, copy_false_compat=on | FRESH_OK
FORGE_NUMPY2_COMPAT_VERIFY_OK
```

## 5. 回滚

- **只停用**：见第 2 节，无需回滚文件；不涉及 pip。
- **彻底移除**：先删除或移走 `extensions\sd-webui-numpy2-compat-forge-neo` 整个目录，再重启 Forge。
  本扩展没有写入 `python\`、`site-packages`、`webui_settings` 或任何其他扩展目录；
  删除目录即恢复原状。
- 若曾设置 `NUMPY2_COMPAT_DISABLE` 或 `NUMPY2_COMPAT_NO_COPY_SHIM` 环境变量，清除
  对应变量后重启即可恢复默认启用。

## 6. 文件清单

- `numpy2_compat.py`：运行时 shim 核心（可单独复制/测试）。
- `scripts/numpy2_compat.py`：Forge 脚本加载入口，调用核心 `apply()`。
- `metadata.ini`：声明扩展名与 `Before` 加载顺序（排现有全部扩展之前）。
- `install.py`：空操作安装钩子（仅打印提示，不执行 pip）。
- `verify.py`：自检脚本。
- `README.md`：本文档。
