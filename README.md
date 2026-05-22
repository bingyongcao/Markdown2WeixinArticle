# 微信公众号草稿箱发布脚本

![recording](./Resources/record.gif)

这个仓库提供了一个 Python 脚本，用于把 Markdown 文章转换成适合微信公众号的 HTML，并上传到公众号草稿箱。

## 功能说明

- 自动读取微信公众号接口凭据。
- 扫描 `WECHAT_MD_SEARCH_DIR` 目录下的全部 `.md` 文件。
- 运行时列出 Markdown 文件，供用户按编号选择要发布的文章。
- 运行时提示用户输入文章标题。
- 自动上传 Markdown 正文中的本地图片到微信 CDN。
- 自动上传封面图到微信素材库，并提交为公众号草稿。

## 运行前准备

### 1. 安装依赖

建议先激活虚拟环境，再安装依赖：

```powershell
pip install requests markdown
```

### 2. 配置环境变量

必须配置：

```powershell
$env:WECHAT_APP_ID="你的公众号AppID"
$env:WECHAT_APP_SECRET="你的公众号AppSecret"
```

可选配置：

```powershell
$env:WECHAT_MD_SEARCH_DIR="Markdown 文件所在目录"
$env:WECHAT_IMAGE_SEARCH_DIR="Markdown 图片所在目录"
$env:WECHAT_AUTHOR="作者名"
```

说明：

- `WECHAT_MD_SEARCH_DIR` 默认为当前目录。
- `WECHAT_IMAGE_SEARCH_DIR` 默认为当前目录。

## 使用方法

在仓库目录执行：

```powershell
python automation.py
```

## 注意事项

- Markdown 中的本地图片路径会统一到 `WECHAT_IMAGE_SEARCH_DIR` 下查找；脚本会先按给定相对路径拼出绝对路径，找不到时再按文件名递归搜索。
- 当前脚本调用的是微信公众号草稿接口 `draft/add`，正文以 HTML 字符串形式提交，不会经过公众号网页编辑器，因此脚本无法调用公众号编辑器里的“插入代码块”等原生组件能力，需手动从Markdown复制粘贴过来。
- 如果公众号接口返回失败，请优先检查 AppID、AppSecret、图片路径和素材大小限制。
