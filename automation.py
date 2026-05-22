import re
import os
import json
import requests
import markdown

# ================= 配置区域 =================
APP_ID = os.getenv("WECHAT_APP_ID", "")
APP_SECRET = os.getenv("WECHAT_APP_SECRET", "")

# 默认路径
DEFAULT_MD_SEARCH_DIR = os.getenv("WECHAT_MD_SEARCH_DIR", ".")
DEFAULT_PUBLIC_POSTS_DIR = os.getenv("WECHAT_PUBLIC_POSTS_DIR", ".")

# 微信 API URL
UPLOAD_IMG_URL = "https://api.weixin.qq.com/cgi-bin/media/uploadimg"
ADD_MATERIAL_URL = "https://api.weixin.qq.com/cgi-bin/material/add_material"
ADD_DRAFT_URL = "https://api.weixin.qq.com/cgi-bin/draft/add"
# ============================================

def get_required_env(name):
    value = os.getenv(name, "").strip()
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

def resolve_image_path(img_path, base_dir="."):
    """Resolve markdown image paths against the Hugo public posts directory."""
    if img_path.startswith("/posts"):
        replaced_path = img_path.replace("/posts", DEFAULT_PUBLIC_POSTS_DIR, 1)
        return os.path.normpath(replaced_path)

    if os.path.isabs(img_path):
        return img_path

    return os.path.normpath(os.path.join(base_dir, img_path))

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
    # 自定义一些基础的微信行内样式，避免白屏或字号错乱
    extensions = ['extra', 'codehilite', 'tables']
    html_body = markdown.markdown(md_content, extensions=extensions)
    
    # 微信对段落和标题的排版有要求，这里做简单的行内样式注入
    # 实际应用中，可以通过 BeautifulSoup 库进行更精细的样式替换
    html_body = html_body.replace("<p>", '<p style="font-size: 16px; color: #333333; line-height: 1.75; margin-bottom: 1.5em;">')
    html_body = html_body.replace("<h2>", '<h2 style="font-size: 20px; color: #111111; border-bottom: 2px solid #ddd; padding-bottom: 5px; margin-top: 1.5em;">')
    html_body = html_body.replace("<h3>", '<h3 style="font-size: 18px; color: #222222; margin-top: 1.2em;">')
    html_body = html_body.replace("<pre>", '<pre style="background-color: #f6f8fa; padding: 10px; border-radius: 5px; overflow-x: auto;">')
    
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
        print(f"草稿 Media ID: {res['media_id']}")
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
            raise ValueError("请提供封面图路径 cover_image_path")

        cover_image_path = resolve_image_path(cover_image_path, base_dir)

        print("5. 正在上传封面图并获取 media_id...")
        thumb_media_id = upload_cover_image_to_wechat(token, cover_image_path)
        
        print("6. 正在提交至微信草稿箱...")
        push_to_draft_box(token, article_title, html_content, thumb_media_id, author)
        
    except Exception as e:
        print(f"💥 程序运行出错: {e}")

if __name__ == "__main__":
    MD_PATH = os.getenv("WECHAT_MD_PATH", "article.md")
    ARTICLE_TITLE = os.getenv("WECHAT_ARTICLE_TITLE", "Untitled Article")
    AUTHOR = os.getenv("WECHAT_AUTHOR", "")
    COVER_IMAGE_PATH = input("请输入 COVER_IMAGE_PATH: ").strip()
    
    main(MD_PATH, ARTICLE_TITLE, AUTHOR, COVER_IMAGE_PATH)