# 根治保存 OOM 崩溃：加大 Windows 页面文件

## 为什么

Trafficity 保存大存档时序列化需要 ~36GB 虚拟内存，但本机
**32GB 内存 + 系统托管页面文件 = 提交上限只有 ~33.7GB** → 崩溃
（特征：黑屏、`0xE0000008`、`KERNELBASE.dll+0xC56CA`、param[0]=0x86EBDE000）。

模组只能降低内存峰值，**上限本身必须靠页面文件解决**。

## 做法（需要管理员 + 重启一次）

1. 以管理员身份打开 PowerShell，运行：

```powershell
powershell -ExecutionPolicy Bypass -File "$env:TRAFFICITY_MOD_DIR\launcher\IncreasePagefile.ps1"
```

2. **重启电脑**（页面文件改动必须重启才生效）。
3. 验证：
```powershell
Get-Counter '\Memory\Commit Limit'
# 应显示 ~45GB 以上（32GB 内存 + 16GB 页面文件）
```

## 脚本内容（IncreasePagefile.ps1）

把 `C:\pagefile.sys` 设为 **初始 16GB / 最大 32GB**（系统托管 → 固定大小）。
脚本会先备份注册表项，失败可手动还原：

```powershell
# 还原（管理员）：
Set-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" -Name PagingFiles -Value "C:\pagefile.sys 0 0" -Type MultiString
```

> 注意：`0 0` = 系统托管。改完同样要重启。

## 不重启的临时缓解

模组已做：保存前自动备份（`resources\mod\backups\`）+ 每 30 秒内存监控。
大存档手动保存前，先关掉浏览器等大内存程序，能降低撞上限概率。
