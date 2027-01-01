# 下载与校验

1. 从 [yttt50/FocusPick 的 Releases](https://github.com/yttt50/FocusPick/releases/latest) 进入所需版本，在 Assets 里下载 `FocusPick-版本号-Windows-x64.zip`。当前预编译包面向 64 位 Windows（x64）。
2. 在下载目录打开 PowerShell。以 1.0.2 为例，运行下方命令，把完整的 64 位十六进制结果和对应发布页的 ZIP 校验值逐位核对。校验不一致时不要运行。
3. 完整解压，双击 `FocusPick.exe`。可以先点击「试用 6 张模拟连拍」。随包有离线图解，程序内按 F1 也可查看帮助。

```powershell
Get-FileHash -LiteralPath '.\FocusPick-1.0.2-Windows-x64.zip' -Algorithm SHA256
```

## 关于 Windows 安全提示

当前 Windows 版未做数字签名，系统可能提示「未知发布者」。请核对下载地址、版本和压缩包的 SHA-256。校验和用于检查文件内容是否与发布记录一致，不能代替发布者身份认证。

无需安装证书或关闭安全防护。如果来源可疑、校验不一致或设备策略阻止运行，请停止运行。公开反馈时请去掉私人照片、用户名和本地文件路径。

## 从源码构建

每个发布页均提供同版本的源码归档。按 [构建指南](../README.md) 操作，不需要签名证书。自行构建的文件会因依赖和构建时间等因素具有不同的文件摘要。第三方库的源码和替换方法见 [组件说明](../THIRD_PARTY.md)。
