import re
import os
import json
import requests
import markdown

try:
    import winreg
except ImportError:
    winreg = None

def get_config_env(name, default=""):
    value = os.getenv(name, "").strip()
    if value:
        return value

    if winreg is not None:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Environment") as env_key:
                    registry_value, _ = winreg.QueryValueEx(env_key, name)
                    registry_value = str(registry_value).strip()
                    if registry_value:
                        return registry_value
            except FileNotFoundError:
                continue
            except OSError:
                continue

    return default

# ================= 配置区域 =================
APP_ID = get_config_env("WECHAT_APP_ID", "")
APP_SECRET = get_config_env("WECHAT_APP_SECRET", "")

# 默认路径
DEFAULT_MD_SEARCH_DIR = get_config_env("WECHAT_MD_SEARCH_DIR", ".")
DEFAULT_IMAGE_SEARCH_DIR = get_config_env("WECHAT_IMAGE_SEARCH_DIR", ".")

# 微信 API URL
UPLOAD_IMG_URL = "https://api.weixin.qq.com/cgi-bin/media/uploadimg"
ADD_MATERIAL_URL = "https://api.weixin.qq.com/cgi-bin/material/add_material"
ADD_DRAFT_URL = "https://api.weixin.qq.com/cgi-bin/draft/add"
# ============================================

def get_required_env(name):
    value = get_config_env(name, "").strip()
    if value:
        return value

    raise ValueError(f"缺少环境变量: {name}")

def build_token_url():
    app_id = get_required_env("WECHAT_APP_ID")
    app_secret = get_required_env("WECHAT_APP_SECRET")
    return f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={app_id}&secret={app_secret}"

def resolve_markdown_path(md_file_path):
    """Resolve relative markdown files from the default posts directory."""
    if os.path.isabs(md_file_path):
        return md_file_path

    return os.path.join(DEFAULT_MD_SEARCH_DIR, md_file_path)

def list_markdown_files(search_dir):
    """Return markdown files under the configured search directory."""
    if not os.path.isdir(search_dir):
        raise FileNotFoundError(f"Markdown 搜索目录不存在: {search_dir}")

    md_files = []
    for root, _, files in os.walk(search_dir):
        for file_name in files:
            if file_name.lower().endswith(".md"):
                full_path = os.path.join(root, file_name)
                md_files.append(os.path.relpath(full_path, search_dir))

    md_files.sort()
    return md_files

def prompt_markdown_path(default_md_path=""):
    """Let the user choose a markdown file from the configured search directory."""
    md_files = list_markdown_files(DEFAULT_MD_SEARCH_DIR)
    if not md_files:
        raise FileNotFoundError(f"在目录 {DEFAULT_MD_SEARCH_DIR} 下没有找到 Markdown 文件")

    print(f"可选 Markdown 文件目录: {os.path.abspath(DEFAULT_MD_SEARCH_DIR)}")
    for index, relative_path in enumerate(md_files, start=1):
        marker = " (默认)" if relative_path == default_md_path else ""
        print(f"{index}. {relative_path}{marker}")

    default_index = None
    if default_md_path and default_md_path in md_files:
        default_index = md_files.index(default_md_path) + 1

    while True:
        prompt_suffix = f"，直接回车使用 [{default_index}]" if default_index else ""
        selected = input(f"请选择要发布的 Markdown 编号{prompt_suffix}: ").strip()

        if not selected and default_index:
            return md_files[default_index - 1]

        if selected.isdigit():
            selected_index = int(selected)
            if 1 <= selected_index <= len(md_files):
                return md_files[selected_index - 1]

        print("输入无效，请输入列表中的编号。")

def prompt_article_title(default_title=""):
    """Ask the user for the article title."""
    prompt_suffix = f" [{default_title}]" if default_title else ""
    article_title = input(f"请输入文章标题{prompt_suffix}: ").strip()
    if article_title:
        return article_title

    if default_title:
        return default_title

    raise ValueError("文章标题不能为空")

def resolve_image_path(img_path, base_dir="."):
    """Resolve image paths by locating files under WECHAT_IMAGE_SEARCH_DIR."""
    if os.path.isabs(img_path):
        return img_path

    search_dir = os.path.abspath(DEFAULT_IMAGE_SEARCH_DIR)
    normalized_path = os.path.normpath(img_path.lstrip("/\\"))
    direct_candidate = os.path.abspath(os.path.join(search_dir, normalized_path))
    if os.path.exists(direct_candidate):
        return direct_candidate

    image_name = os.path.basename(normalized_path)
    for root, _, files in os.walk(search_dir):
        if image_name in files:
            return os.path.abspath(os.path.join(root, image_name))

    return direct_candidate

def get_access_token():
    """获取微信全局接口凭据 access_token"""
    res = requests.get(build_token_url()).json()
    if "access_token" in res:
        return res["access_token"]
    else:
        raise Exception(f"获取 Token 失败，错误信息: {res}")

def upload_image_to_wechat(token, img_path):
    """
    将本地图片上传到微信服务器，获取微信 CDN 链接
    注意：此接口仅用于正文图片，不计入素材库上限
    """
    if not os.path.exists(img_path):
        print(f"⚠️ 找不到本地图片: {img_path}，跳过上传。")
        return None
        
    url = f"{UPLOAD_IMG_URL}?access_token={token}"
    with open(img_path, "rb") as f:
        files = {"media": f}
        res = requests.post(url, files=files).json()
        
    if "url" in res:
        print(f"成功上传图片 {img_path} -> {res['url']}")
        return res["url"]
    else:
        print(f"❌ 图片上传失败: {res}")
        return None

def upload_cover_image_to_wechat(token, img_path):
    """将封面图上传到微信永久素材库，并返回草稿所需的 media_id"""
    if not os.path.exists(img_path):
        raise FileNotFoundError(f"找不到封面图文件: {img_path}")

    url = f"{ADD_MATERIAL_URL}?access_token={token}&type=image"
    with open(img_path, "rb") as file_obj:
        files = {"media": file_obj}
        res = requests.post(url, files=files).json()

    if "media_id" in res:
        print(f"成功上传封面图 {img_path} -> media_id: {res['media_id']}")
        return res["media_id"]

    raise Exception(f"封面图上传失败: {res}")

def process_markdown_images(token, md_content, base_dir="."):
    """
    解析 Markdown 中的本地图片语法 ![alt](path)，
    上传至微信，并替换为微信的 CDN URL
    """
    # 匹配 Markdown 图片语法: ![alt](path)
    img_regex = r"!\[.*?\]\((.*?)\)"
    img_paths = re.findall(img_regex, md_content)
    
    for path in img_paths:
        # 排除已经是网络链接的图片
        if path.startswith(("http://", "https://")):
            continue
            
        # 拼接绝对/相对路径
        full_path = resolve_image_path(path, base_dir)
        wechat_url = upload_image_to_wechat(token, full_path)
        
        if wechat_url:
            # 替换 Markdown 中的路径为微信链接
            md_content = md_content.replace(path, wechat_url)
            
    return md_content

def convert_md_to_html(md_content):
    """
    将 Markdown 文本转换为 HTML，并注入基本的微信安全行内样式
    """
    # 仅保留不依赖外部 CSS 的扩展，避免公众号丢失代码高亮 class 后破坏排版。
    extensions = ['extra', 'tables']
    html_body = markdown.markdown(md_content, extensions=extensions)

    styles = {
        "h1": "font-size: 24px; color: #111111; font-weight: bold; margin: 1.4em 0 0.8em; line-height: 1.4;",
        "p": "font-size: 16px; color: #333333; line-height: 1.75; margin-bottom: 1.5em;",
        "h2": "font-size: 20px; color: #111111; border-bottom: 2px solid #ddd; padding-bottom: 5px; margin-top: 1.5em;",
        "h3": "font-size: 18px; color: #222222; margin-top: 1.2em;",
        "ul": "margin: 1em 0 1.5em 1.4em; padding: 0; color: #333333; line-height: 1.75;",
        "ol": "margin: 1em 0 1.5em 1.4em; padding: 0; color: #333333; line-height: 1.75;",
        "li": "margin: 0.35em 0;",
        "blockquote": "margin: 1.5em 0; padding: 0.8em 1em; background-color: #f6f8fa; border-left: 4px solid #d0d7de; color: #57606a;",
        "pre": "background-color: #f6f8fa; color: #24292f; padding: 12px 16px; border-radius: 6px; overflow-x: auto; white-space: pre; line-height: 1.6; margin: 1.2em 0;",
        "table": "width: 100%; border-collapse: collapse; margin: 1.5em 0; font-size: 14px; color: #333333;",
        "th": "border: 1px solid #d0d7de; padding: 8px 10px; background-color: #f6f8fa; font-weight: bold; text-align: left;",
        "td": "border: 1px solid #d0d7de; padding: 8px 10px; text-align: left;",
    }

    inline_code_style = "font-family: Consolas, Monaco, 'Courier New', monospace; font-size: 14px; background-color: #f6f8fa; color: #24292f; padding: 0.15em 0.35em; border-radius: 4px;"
    block_code_style = "font-family: Consolas, Monaco, 'Courier New', monospace; font-size: 14px; background-color: transparent; color: inherit; padding: 0; border-radius: 0;"

    def append_style_to_attrs(attrs, style):
        if re.search(r"\sstyle=", attrs, re.IGNORECASE):
            return re.sub(
                r'style="([^"]*)"',
                lambda style_match: f' style="{style_match.group(1).rstrip('; ')}; {style}"',
                attrs,
                count=1,
                flags=re.IGNORECASE,
            )

        return f'{attrs} style="{style}"'

    def inject_inline_style(html, tag_name, style):
        pattern = re.compile(rf"<{tag_name}(\s+[^>]*)?>", re.IGNORECASE)

        def replace_tag(match):
            attrs = match.group(1) or ""
            return f"<{tag_name}{append_style_to_attrs(attrs, style)}>"

        return pattern.sub(replace_tag, html)

    for tag_name, style in styles.items():
        html_body = inject_inline_style(html_body, tag_name, style)

    html_body = re.sub(
        r'<pre([^>]*)><code([^>]*)>',
        lambda match: f'<pre{match.group(1)}><code{append_style_to_attrs(match.group(2), block_code_style)} data-wechat-block-code="1">',
        html_body,
        flags=re.IGNORECASE,
    )

    html_body = re.sub(
        r'<code(?![^>]*data-wechat-block-code)([^>]*)>',
        lambda match: f'<code{append_style_to_attrs(match.group(1), inline_code_style)}>',
        html_body,
        flags=re.IGNORECASE,
    )
    html_body = html_body.replace(' data-wechat-block-code="1"', '')
    
    return html_body

def push_to_draft_box(token, title, html_content, thumb_media_id, author=""):
    """将处理好的 HTML 内容上传至微信公众号草稿箱"""
    url = f"{ADD_DRAFT_URL}?access_token={token}"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    
    # 构造微信要求的 JSON 数据包
    data = {
        "articles": [
            {
                "title": title,
                "author": author,
                "digest": "这是通过自动脚本发布的文章摘要...",  # 也可以从MD中提取前100字
                "content": html_content,
                "content_source_url": "", # 原文链接（可选）
                "thumb_media_id": thumb_media_id,
                "need_open_comment": 0, # 是否打开评论，0不打开，1打开
                "only_fans_can_comment": 0
            }
        ]
    }
    
    # 显式使用 UTF-8 JSON，避免中文被序列化成 \uXXXX。
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    response = requests.post(url, data=payload, headers=headers)
    # 处理可能的中文乱码返回
    response.encoding = 'utf-8' 
    res = response.json()
    
    if "media_id" in res:
        print("\n🎉 成功上传到草稿箱！")
        print("现在你可以登录微信公众号后台，在「草稿箱」中查看、预览并群发此文。")
    else:
        print(f"\n❌ 上传草稿箱失败。错误码: {res}")

def main(md_file_path, article_title, author="", cover_image_path=""):
    try:
        md_file_path = resolve_markdown_path(md_file_path)

        print("1. 正在获取微信 Access Token...")
        token = get_access_token()
        
        print("2. 正在读取 Markdown 文件...")
        with open(md_file_path, "r", encoding="utf-8") as f:
            md_content = f.read()
            
        base_dir = os.path.dirname(md_file_path)
        
        print("3. 正在检查并上传本地图片到微信 CDN...")
        updated_md = process_markdown_images(token, md_content, base_dir)
        
        print("4. 正在将 Markdown 转换为带行内样式的 HTML...")
        html_content = convert_md_to_html(updated_md)

        if not cover_image_path:
            raise ValueError("请提供封面图路径")

        cover_image_path = resolve_image_path(cover_image_path, base_dir)

        print("5. 正在上传封面图并获取 media_id...")
        thumb_media_id = upload_cover_image_to_wechat(token, cover_image_path)
        
        print("6. 正在提交至微信草稿箱...")
        push_to_draft_box(token, article_title, html_content, thumb_media_id, author)
        
    except Exception as e:
        print(f"💥 程序运行出错: {e}")

if __name__ == "__main__":
    AUTHOR = get_config_env("WECHAT_AUTHOR", "")
    MD_PATH = prompt_markdown_path()
    ARTICLE_TITLE = prompt_article_title()
    COVER_IMAGE_PATH = input("请提供封面图路径: ").strip()
    
    main(MD_PATH, ARTICLE_TITLE, AUTHOR, COVER_IMAGE_PATH)